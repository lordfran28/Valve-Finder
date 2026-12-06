"""Find every notehead stacked at one x, including hollow ones whose holes
have filled in on a poor scan.

The reader's template match finds a notehead by its shape. On a low-resolution
scan a half or whole note can lose its hole, or two of them can merge into one
blob, and then only one of a chord's notes is found - usually the bottom one,
which is the wrong note when the tune is on top.

This looks instead at a narrow upright strip of the staff at the note's x and
counts ink across it row by row. A notehead fills nearly the whole strip; a
stem fills almost none. So the rows where the strip is mostly black are the
noteheads, however their middles came out.
"""
import numpy as np
import cv2
import scan, scan3

_BC = {}


def _fill_holes(band):
    """Close the hole in a hollow notehead, so a half or whole note reads as one
    solid head in the upright strip the way a quarter note does."""
    inv = (band == 0).astype('uint8')
    n, lab = cv2.connectedComponents(inv)
    if n <= 1:
        return band
    border = set(lab[0, :].tolist()) | set(lab[-1, :].tolist()) | \
             set(lab[:, 0].tolist()) | set(lab[:, -1].tolist())
    out = band.copy()
    for i in range(1, n):
        if i in border:
            continue
        m = (lab == i)
        if m.sum() > 4 * band.shape[0]:   # not a notehead's hole
            continue
        out[m] = 255
    return out


def _band(nol, s, ledg):
    k = (id(nol), s['top'], s['bot'], ledg)
    got = _BC.get(k)
    if got is None:
        band, _bx0, y0 = scan3.band_of(nol, s, ledg)
        band = scan3.wipe_ledgers(band, s['sp'])
        band = scan3.seal(band, s['sp'], f=0.0)
        got = (_fill_holes(band), band, y0)
        _BC[k] = got
    return got


def _runw(band, x, yy):
    if not (0 <= yy < band.shape[0]):
        return None
    row = band[yy] > 0
    xx = int(round(x))
    if not (0 <= xx < len(row)) or not row[xx]:
        return None
    a = xx
    while a - 1 >= 0 and row[a - 1]:
        a -= 1
    c = xx
    while c + 1 < len(row) and row[c + 1]:
        c += 1
    return c - a + 1


def _wide(band, x, y, sp, lim=2.6):
    """True where the ink at this spot runs on far wider than a notehead: a beam.

    A tie or slur passing through a notehead is wide too, but only across a row
    or two, so ask three rows of the head and call it a beam only if all of them
    run wide."""
    got = []
    for dy in (-0.35 * sp, 0.0, 0.35 * sp):
        w = _runw(band, x, int(round(y + dy)))
        if w is not None:
            got.append(w > lim * sp)
    return bool(got) and all(got)


def strip_heads(nol, s, x, ledg=3.4, wfrac=0.62, minh=0.55, maxh=1.9):
    """Steps of every notehead sitting at x. Topmost first."""
    sp = s['sp']
    band, raw, y0 = _band(nol, s, ledg)
    half = max(2, int(round(0.80 * sp)))
    c0, c1 = max(0, int(x) - half), min(band.shape[1], int(x) + half + 1)
    if c1 - c0 < 3:
        return []
    strip = band[:, c0:c1] > 0
    w = strip.shape[1]
    dens = strip.sum(axis=1) / float(w)
    on = dens >= wfrac
    out, i = [], 0
    while i < len(on):
        if not on[i]:
            i += 1
            continue
        j = i
        while j < len(on) and on[j]:
            j += 1
        h = (j - i) / sp
        if minh <= h <= maxh:
            cy = y0 + (i + j - 1) / 2.0
            if _wide(raw, x, (i + j - 1) / 2.0, sp):
                i = j
                continue
            out.append(dict(x=x, y=cy, step=(s['top'] - cy) / (sp / 2.0), h=h))
        elif h > maxh:
            # two heads merged upright: split into as many as fit
            n = int(round(h / 1.0))
            n = max(2, min(n, 4))
            for k in range(n):
                cy = y0 + i + (j - i) * (k + 0.5) / n
                out.append(dict(x=x, y=cy, step=(s['top'] - cy) / (sp / 2.0), h=h / n))
        i = j
    out.sort(key=lambda d: d['y'])
    return out


def top_step(nol, s, x, ledg=3.4, lo=-12.0, hi=4.0):
    hs = [h for h in strip_heads(nol, s, x, ledg) if lo <= h['step'] <= hi]
    return hs[0]['step'] if hs else None


def lift(nol, s, hs, lm, lx, ly, ledg=3.4, smax=4, smin=-12):
    """Raise a chord's note to the top of its stack.

    Where the tune sits on top of a chord and the upper notehead came out as a
    blob, the note found is the one underneath - the wrong note. The upright
    strip sees the whole stack, so take its top when it stands above the note
    already found and the staff backs it up.
    """
    import scan2
    sp = s['sp']
    out = []
    for h in hs:
        best = h
        stm = scan2.find_stem(nol, s, h)
        for c in strip_heads(nol, s, h['x'], ledg):
            if stm is not None:
                # never past the stem's far end: that is the beam, not a note
                if stm['up'] and c['y'] < stm['y0'] + 1.2 * sp:
                    continue
                if not stm['up'] and c['y'] > stm['y1'] - 1.2 * sp:
                    continue
            st = int(round(c['step']))
            if st <= h['step'] or st > smax or st < smin:
                continue
            if st - h['step'] > 12:           # too far: another voice, not a chord
                continue
            if scan3.needs_ledger(st) and not scan3.has_ledger(lm, lx, ly, sp, h['x'], c['y']):
                continue
            if not (0.6 <= c['h'] <= 1.7):
                continue
            best = dict(h, topstep=st, lifted=True)
            break
        out.append(best)
    return out


def on_beam(nol, s, h, ledg=3.4, lim=2.6):
    """True where the ink at a candidate notehead runs wide across its whole
    height: a beam the template matched on, not a head with a tie through it."""
    band, raw, y0 = _band(nol, s, ledg)
    return _wide(raw, h['x'], h['y'] - y0, s['sp'], lim)
