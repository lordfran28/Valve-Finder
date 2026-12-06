"""Where the music starts, which verticals are barlines, which curves are ties."""
import numpy as np, cv2, scan, scan2, scan3


def comps(nol, s, ledg=3.4, xlo=None, xhi=None):
    band, x0, y0 = scan3.band_of(nol, s, ledg, xlo, xhi)
    n, lab, st, ce = cv2.connectedComponentsWithStats((band > 0).astype(np.uint8), 8)
    out = []
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        out.append(dict(x0=x + x0, y0=y + y0, w=w, h=h, area=ar,
                        cx=ce[i][0] + x0, cy=ce[i][1] + y0, x1=x + x0 + w, y1=y + y0 + h))
    out.sort(key=lambda d: d['x0'])
    return out


def music_start(nol, s, nacc=0, ledg=3.4, timesig=False, b=None):
    """x past the clef, the key signature and (when present) the time signature."""
    sp = s['sp']
    cs = [c for c in comps(nol, s, 1.5) if c['area'] > 0.08 * sp * sp]
    if not cs:
        return 0
    left = staff_left(b if b is not None else nol, s)
    cs = [c for c in cs if c['x1'] > left]
    if not cs:
        return left
    left = max(left, min(c['x0'] for c in cs))
    e = None
    for c in cs:                      # the clef: the tall pieces at the very start
        if c['x0'] > left + 4.5 * sp:
            break
        if c['h'] > 3.4 * sp and 0.5 * sp < c['w'] <= 3.6 * sp:
            e = c['x1'] if e is None else max(e, c['x1'])
    if e is None:                     # the clef merged with a slur or the brace
        e = left + 3.0 * sp
    e0 = e
    moved = True                      # the key signature: what follows with no real gap
    while moved:
        moved = False
        for c in cs:
            # seven flats take about nine spaces; past that it is the music, and a
            # beamed run would otherwise drag this to the end of the staff
            if c['x1'] > e0 + 9.5 * sp:
                continue
            # a sharp, flat or natural is narrow; anything wider is already the music
            if (e - 0.2 * sp < c['x0'] < e + 1.5 * sp and c['h'] <= 3.4 * sp
                    and c['w'] <= 1.4 * sp and c['x1'] > e):
                e, moved = c['x1'], True
    def tsish(c):
        return (c['h'] > 3.0 * sp and 0.9 * sp <= c['w'] <= 2.6 * sp
                and c['y0'] <= s['top'] + 0.8 * sp and c['y1'] >= s['bot'] - 0.8 * sp)
    if timesig and not any(tsish(c) for c in cs if left < c['x0'] < e):
        hit = None
        for c in cs:
            if e < c['x0'] <= e + 5.0 * sp and tsish(c):
                hit = c['x1'] if hit is None else max(hit, c['x1'])
        if hit is None:               # the two digits came apart
            inb = [c for c in cs if e < c['x0'] <= e + 5.0 * sp
                   and c['y0'] >= s['top'] - 0.8 * sp and c['y1'] <= s['bot'] + 0.8 * sp]
            for a in range(len(inb)):
                for b in range(a + 1, len(inb)):
                    p, q = inb[a], inb[b]
                    if abs(p['cx'] - q['cx']) < 0.8 * sp and abs(p['cy'] - q['cy']) > 1.0 * sp:
                        hit = max(p['x1'], q['x1']) if hit is None else max(hit, p['x1'], q['x1'])
        if hit is not None:
            e = max(e, hit)
    return e + 0.45 * sp


def clean_barlines(bl, heads, sp):
    out = []
    for x in bl:
        if any(abs(x - h['x']) < 0.85 * sp for h in heads):
            continue
        if out and x - out[-1] < 1.6 * sp:
            out[-1] = (out[-1] + x) / 2.0
            continue
        out.append(x)
    return out


def drop_graces(hs, sp):
    """Grace noteheads are smaller; notes stacked at one x are a chord, melody on top."""
    hs = sorted(hs, key=lambda h: h['x'])
    out, grace = [], []
    for h in hs:
        (grace if h.get('rw', 9) < 1.02 else out).append(h)
    # of a chord, keep the highest note
    keep, i = [], 0
    out.sort(key=lambda h: h['x'])
    while i < len(out):
        grp = [out[i]]
        j = i + 1
        while j < len(out) and out[j]['x'] - out[i]['x'] < 0.55 * sp:
            grp.append(out[j])
            j += 1
        grp.sort(key=lambda h: h['step'])
        top = grp[-1]
        top['under'] = [g['step'] for g in grp[:-1]]
        keep.append(top)
        i = j
    return keep, grace


def ties(nol, s, heads, ledg=3.4):
    """Pairs (i, j) of head indices joined by a tie."""
    sp = s['sp']
    cs = comps(nol, s, ledg)
    out = []
    for c in cs:
        if c['w'] < 1.3 * sp or c['h'] > 1.0 * sp:
            continue
        if c['w'] / max(1, c['h']) < 2.2:
            continue
        if c['area'] > 0.55 * c['w'] * c['h']:      # a beam is solid
            continue
        a = [k for k, h in enumerate(heads) if abs(h['x'] - c['x0']) < 1.4 * sp]
        b = [k for k, h in enumerate(heads) if abs(h['x'] - c['x1']) < 1.4 * sp]
        for i in a:
            for j in b:
                if i < j and heads[i]['step'] == heads[j]['step']:
                    out.append((i, j))
    return sorted(set(out))


def accidentals(nol, s, heads, ledg=3.4):
    """-1 flat, +1 sharp, 0 natural, per head index."""
    import cv2, numpy as np, scan3
    sp = s['sp']
    band, x0, y0 = scan3.band_of(nol, s, ledg)
    f = scan3.seal(band, sp, s['th'], f=0.0)
    n, lab, st, ce = cv2.connectedComponentsWithStats((f > 0).astype(np.uint8), 8)
    cand = []
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        if not (1.85 * sp <= h <= 3.3 * sp and 0.42 * sp <= w <= 1.35 * sp):
            continue
        if ar < 0.28 * sp * sp:
            continue
        cand.append(dict(x0=x + x0, x1=x + w + x0, y0=y + y0, y1=y + h + y0, w=w, h=h,
                         cx=ce[i][0] + x0, cy=ce[i][1] + y0,
                         mass=(ce[i][1] - (y + h / 2.0)) / h))
    # a flat often comes apart into its upright and its bowl; pair them back up
    raw = []
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        raw.append(dict(x0=x + x0, x1=x + w + x0, y0=y + y0, y1=y + h + y0, w=w, h=h,
                        cx=ce[i][0] + x0, cy=ce[i][1] + y0))
    ups = [c for c in raw if c['w'] <= 0.36 * sp and 1.55 * sp <= c['h'] <= 3.3 * sp]
    bowls = [c for c in raw if 0.33 * sp <= c['w'] <= 1.05 * sp and 0.65 * sp <= c['h'] <= 1.85 * sp]
    for u in ups:
        for b in bowls:
            if not (u['x1'] - 0.25 * sp <= b['x0'] <= u['x1'] + 0.55 * sp):
                continue
            if abs(b['y1'] - u['y1']) > 0.5 * sp:
                continue
            cand.append(dict(x0=u['x0'], x1=b['x1'], y0=u['y0'], y1=u['y1'],
                             w=(b['x1'] - u['x0']), h=u['h'],
                             cx=(u['x0'] + b['x1']) / 2.0, cy=b['cy'], mass=0.2, flat=True))

    out = {}
    for k, hd in enumerate(heads):
        best = None
        for c in cand:
            dx = hd['x'] - c['cx']
            if not (0.6 * sp <= dx <= 2.6 * sp):
                continue
            if c.get('flat'):
                if abs(c['cy'] - hd['y']) > 0.6 * sp:
                    continue
                kind = -1
            elif c['mass'] > 0.045 and abs((c['y0'] + 0.72 * c['h']) - hd['y']) < 0.65 * sp:
                kind = -1
            elif abs(c['mass']) <= 0.05 and abs(c['cy'] - hd['y']) < 0.65 * sp:
                kind = 1 if c['w'] > 0.78 * sp else 0
            else:
                continue
            if best is None or dx < best[0]:
                best = (dx, kind)
        if best:
            out[k] = best[1]
    return out


def staff_left(nol, s, need=4):
    """Where the staff's own lines begin: part labels sit to the left of it."""
    import numpy as np
    ys = [int(round(y)) for y in s['ys']]
    th = max(1, int(s['th']))
    h, w = nol.shape
    rows = []
    for y in ys:
        a, b = max(0, y - th - 1), min(h - 1, y + th + 1)
        rows.append((nol[a:b + 1] > 0).any(axis=0))
    cnt = np.sum(rows, axis=0)
    run = 0
    for x in range(w):
        if cnt[x] >= need:
            run += 1
            if run >= int(2 * s['sp']):
                return x - run + 1
        else:
            run = 0
    return 0
