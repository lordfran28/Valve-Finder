"""Rests, and a whole-staff read that checks every bar against the metre."""
import numpy as np, cv2, scan, scan2, scan3


def rests(nol, s, ledg=1.2, xlo=None, xhi=None, heads=()):
    """Rest glyphs on this staff: [(x, dur)]."""
    sp = s['sp']
    mid = (s['top'] + s['bot']) / 2.0
    y0 = int(max(0, s['top'] - ledg * sp))
    y1 = int(min(nol.shape[0] - 1, s['bot'] + ledg * sp))
    x0 = int(xlo if xlo is not None else 0)
    x1 = int(xhi if xhi is not None else nol.shape[1] - 1)
    import scan3
    band = scan3.seal(nol[y0:y1 + 1, x0:x1 + 1], sp, s['th'])
    n, lab, st, ce = cv2.connectedComponentsWithStats((band > 0).astype(np.uint8), 8)
    hx = [h['x'] for h in heads]
    out = []
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        cx, cy = ce[i][0] + x0, ce[i][1] + y0
        if any(abs(cx - a) < 0.9 * sp for a in hx):
            continue
        d = None
        if 0.75 * sp <= w <= 1.7 * sp and 0.22 * sp <= h <= 0.78 * sp and ar > 0.25 * sp * sp:
            d = 2.0 if cy < mid - 0.05 * sp else 4.0
        elif 0.95 * sp <= w <= 1.6 * sp and 1.70 * sp <= h <= 2.55 * sp and ar > 0.55 * sp * sp:
            d = 0.5
        elif 0.75 * sp <= w <= 1.35 * sp and 2.55 * sp <= h <= 3.70 * sp and ar > 0.85 * sp * sp:
            d = 1.0
        elif 1.25 * sp <= w <= 1.9 * sp and 2.55 * sp < h <= 3.30 * sp and ar > 0.95 * sp * sp:
            d = 0.25
        if d:
            out.append(dict(x=cx, y=cy, dur=d, w=w, h=h))
    out.sort(key=lambda d: d['x'])
    return out


def staff_events(r, si, tmpl, clef='G', thr=0.62, ledg=3.4, xlo=None, xhi=None):
    s = r['staves'][si]
    nol, b = r['nol'], r['bin']
    hs, _ = scan3.heads(nol, s, ledg, xlo, xhi, thr, tmpl)
    # drop grace notes: a head much smaller in match context is hard to see, so use
    # a crude rule - a head within 0.55sp horizontally of another, lower in pitch
    ev = []
    for h in hs:
        st = scan2.find_stem(nol, s, h)
        nb = scan2.beams_flags(nol, s, h, st)
        dt = scan2.has_dot(nol, s, h)
        l, o = scan.pitch(h['step'], clef)
        ev.append(dict(kind='n', x=h['x'], y=h['y'], step=int(round(h['step'])),
                       letter=l, oct=o, filled=h['filled'], stem=bool(st),
                       beams=nb, dot=dt, dur=scan2.dur(h, st, nb, dt), score=h['score']))
    for rr in rests(nol, s, 1.3, xlo, xhi, hs):
        ev.append(dict(kind='r', x=rr['x'], y=rr['y'], dur=rr['dur'], w=rr['w'], h=rr['h']))
    ev.sort(key=lambda d: d['x'])
    bl = scan2.barlines(b, s)
    return ev, bl, s


def to_bars(ev, bl, metre=4.0):
    bars, cur = [], []
    bi = 0
    for e in ev:
        while bi < len(bl) and e['x'] > bl[bi]:
            if cur or bars:
                bars.append(cur)
                cur = []
            bi += 1
        cur.append(e)
    if cur:
        bars.append(cur)
    return [b for b in bars if b]


def chordish(e):
    return e['kind'] == 'n'


def report(bars, metre=4.0):
    out = []
    for i, bar in enumerate(bars):
        tot = sum(e['dur'] for e in bar)
        out.append((i, tot, tot == metre, bar))
    return out
