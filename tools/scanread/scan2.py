"""Stems, flags, beams, dots, barlines and durations for scanned staves."""
import numpy as np, cv2, scan


def col_runs(nol, x, y0, y1):
    """Vertical ink runs in column x between y0 and y1: [(a,b)]."""
    col = nol[y0:y1 + 1, x] > 0
    out, i, n = [], 0, len(col)
    while i < n:
        if col[i]:
            j = i
            while j + 1 < n and col[j + 1]:
                j += 1
            out.append((i + y0, j + y0))
            i = j + 1
        else:
            i += 1
    return out


def find_stem(nol, s, h):
    """(x, ytop, ybot, up) of the stem touching this notehead, or None."""
    sp, H = s['sp'], nol.shape[0]
    hw = h['w'] / 2.0
    best = None
    for side, xo in (('r', hw - 2), ('l', -hw + 2)):
        for d in range(-3, 4):
            x = int(round(h['x'] + xo + d))
            if x < 0 or x >= nol.shape[1]:
                continue
            y0 = int(max(0, h['y'] - 5 * sp))
            y1 = int(min(H - 1, h['y'] + 5 * sp))
            for a, b in col_runs(nol, x, y0, y1):
                if a - 1 <= h['y'] <= b + 1 and (b - a) >= 1.6 * sp:
                    up = (h['y'] - a) > (b - h['y'])
                    cand = (x, a, b, up, b - a)
                    if best is None or cand[4] > best[4]:
                        best = cand
    if best is None:
        return None
    return dict(x=best[0], y0=best[1], y1=best[2], up=best[3])


def beams_flags(nol, s, h, st):
    """How many beams or flags hang off the stem end."""
    sp = s['sp']
    if st is None:
        return 0
    end = st['y0'] if st['up'] else st['y1']
    best = 0
    for f in (0.25, 0.38, 0.52, 0.68):
        for sgn in (1, -1):
            x = int(round(st['x'] + sgn * f * sp))
            if x < 0 or x >= nol.shape[1]:
                continue
            lo = int(end) if st['up'] else int(end - 2.3 * sp)
            hi = int(end + 2.3 * sp) if st['up'] else int(end)
            lo, hi = max(0, lo), min(nol.shape[0] - 1, hi)
            rs = [(a, b) for a, b in col_runs(nol, x, lo, hi) if (b - a + 1) >= 0.17 * sp]
            rs = [r for r in rs if abs((r[0] if st['up'] else r[1]) - end) < 2.2 * sp]
            best = max(best, len(rs))
    return best


def has_dot(nol, s, h, cs=None):
    """A dot is a small blob of its own, just right of the notehead."""
    sp = s['sp']
    import scan5
    if cs is None:
        cs = scan5.comps(nol, s, 3.4)
    for c in cs:
        if not (0.12 * sp <= c['w'] <= 0.5 * sp and 0.12 * sp <= c['h'] <= 0.5 * sp):
            continue
        if abs(c['cy'] - h['y']) > 0.78 * sp:
            continue
        if 0.55 * sp <= c['cx'] - h['x'] <= 1.7 * sp:
            return True
    return False


def dur(h, st, nb, dot):
    if not h['filled']:
        d = 2.0 if st else 4.0
    else:
        d = 1.0 / (2 ** nb) if nb else 1.0
    if dot:
        d *= 1.5
    return d


def barlines(b, s, minfrac=0.92, join=2.0):
    """x of every vertical that runs the staff AND reaches the staff below (or above):
    that is what tells a barline from a stem."""
    top, bot = int(s['top']), int(s['bot'])
    need = (bot - top) * minfrac
    xs = []
    for x in range(b.shape[1]):
        for a, c in col_runs(b, x, max(0, top - int(3 * s['sp'])),
                             min(b.shape[0] - 1, bot + int(3 * s['sp']))):
            # the top end can sit a line low where the print is thin, so allow that;
            # what tells a barline from a stem is how far it runs past the staff
            if (c - a) >= need and a <= top + 1.3 * s['sp'] and c >= bot - 0.4 * s['sp']:
                if (c - bot) >= join * s['sp'] or (top - a) >= join * s['sp']:
                    xs.append(x)
                break
    out = []
    for x in xs:
        if out and x - out[-1][-1] <= 6:
            out[-1].append(x)
        else:
            out.append([x])
    return [sum(g) / len(g) for g in out]


def read_staff(r, si, xlo=None, xhi=None, ledg=3.4, clef='G'):
    s = r['staves'][si]
    nol, b = r['nol'], r['bin']
    hs = scan.heads(nol, b, s, xlo, xhi, ledg)
    bl = barlines(b, s)
    out = []
    for h in hs:
        st = find_stem(nol, s, h)
        nb = beams_flags(nol, s, h, st)
        dt = has_dot(nol, s, h)
        l, o = scan.pitch(h['step'], clef)
        out.append(dict(x=h['x'], y=h['y'], step=int(round(h['step'])), letter=l, oct=o,
                        filled=h['filled'], stem=bool(st), beams=nb, dot=dt,
                        dur=dur(h, st, nb, dt), w=h['w'], hgt=h['h']))
    return out, bl, s
