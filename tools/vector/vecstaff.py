"""Read a born-digital score (Sibelius Opus / Finale Maestro) straight from the PDF.

Scanned pages go through scan.py; a PDF that still holds its music font and its
stems as drawn lines tells us everything exactly, so nothing has to be guessed
from pixels.  That matters most for piano staves written in two voices: the
stem direction separates the voices, and the upper voice is the tune.

What it gives back, per staff, per bar: the events of each voice with pitch step
(0 = the staff's top line space F5 in treble), duration in beats, and ties.
"""
import fitz, collections

# Opus (Sibelius).  Codes are in the 0xf000 private-use block.
OPUS = dict(
    black={0xf0cf}, half={0xf0fa}, whole={0xf077},
    dot={0xf0aa}, rest={0xf0b7, 0xf0ee}, rest8={0xf0e4},
    flag={0xf06a}, sharp={0xf023}, flat={0xf062}, nat={0xf06e},
    clefG={0xf026}, clefF={0xf03f},
)

FONTS = ('Opus', 'Maestro', 'Bravura', 'Leland', 'MScore', 'Emmentaler', 'Sonata')


def glyphs(page):
    out = []
    for bl in page.get_text('rawdict')['blocks']:
        for ln in bl.get('lines', []):
            for sp in ln['spans']:
                if not any(f in sp['font'] for f in FONTS):
                    continue
                for ch in sp['chars']:
                    out.append(dict(c=ord(ch['c']), x=ch['origin'][0],
                                    y=ch['origin'][1], size=sp['size']))
    out.sort(key=lambda g: (g['x'], g['y']))
    return out


def _points(d):
    pts = []
    for it in d['items']:
        if it[0] == 're':
            r = it[1]
            pts += [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
        elif it[0] == 'l':
            pts += [(it[1].x, it[1].y), (it[2].x, it[2].y)]
        elif it[0] == 'c':
            pts += [(p.x, p.y) for p in it[1:]]
    return pts


def lines(page):
    """Horizontal and vertical strokes, as (x0,y0,x1,y1,thick), and beam quads."""
    hs, vs, beams = [], [], []
    for d in page.get_drawings():
        r = d['rect']
        w, h = r.width, r.height
        if h <= 2.6 and w > 4:
            hs.append((r.x0, r.y0, r.x1, r.y1, h))
        elif w <= 3.0 and h > 3:
            vs.append((r.x0, r.y0, r.x1, r.y1, w))
        if d['type'] in ('f', 'fs') and w > 8 and h < 30:
            pts = _points(d)
            if 4 <= len(pts) <= 8:
                beams.append(pts)
    return hs, vs, beams


def _beam_span(pts, x):
    """(ytop, ybot) of a beam quad at this x, or None if x is off its ends."""
    xs = [p[0] for p in pts]
    if not (min(xs) - 1.2 <= x <= max(xs) + 1.2):
        return None
    lo, hi = min(xs), max(xs)
    if hi - lo < 1e-6:
        return None
    left = [p[1] for p in pts if p[0] - lo < (hi - lo) * 0.25]
    right = [p[1] for p in pts if hi - p[0] < (hi - lo) * 0.25]
    if not left or not right:
        return None
    t = (min(max(x, lo), hi) - lo) / (hi - lo)
    ytop = min(left) + (min(right) - min(left)) * t
    ybot = max(left) + (max(right) - max(left)) * t
    return ytop, ybot


def staves(hs, tol=0.8):
    """Group the thin long horizontals into five-line staves."""
    thin = [l for l in hs if l[4] <= 1.6 and (l[2] - l[0]) > 80]
    rows = collections.defaultdict(list)
    for l in thin:
        y = round((l[1] + l[3]) / 2.0, 1)
        for k in rows:
            if abs(k - y) <= tol:
                rows[k].append(l)
                break
        else:
            rows[y].append(l)
    ys = sorted(rows)
    out, i = [], 0
    while i + 4 < len(ys):
        five = ys[i:i + 5]
        gaps = [five[j + 1] - five[j] for j in range(4)]
        if max(gaps) - min(gaps) < 1.2 and 3 < sum(gaps) / 4 < 20:
            x0 = min(l[0] for y in five for l in rows[y])
            x1 = max(l[2] for y in five for l in rows[y])
            out.append(dict(ys=five, sp=sum(gaps) / 4, top=five[0], bot=five[4],
                            x0=x0, x1=x1))
            i += 5
        else:
            i += 1
    out.sort(key=lambda s: s['top'])
    return out


def step_of(s, y):
    """0 = top line (F5 in treble); +1 per staff step upward."""
    return int(round((s['top'] - y) / (s['sp'] / 2.0)))


def on_staff(s, g, ledg=4.5):
    return s['top'] - ledg * s['sp'] <= g['y'] <= s['bot'] + ledg * s['sp'] \
        and s['x0'] - 2 <= g['x'] <= s['x1'] + 6


def stem_of(vs, g, sp):
    """The stem drawn at this notehead: (direction up?, y of the free end)."""
    best = None
    for x0, y0, x1, y1, w in vs:
        if w > 1.8 or (y1 - y0) < 1.2 * sp or (y1 - y0) > 9 * sp:
            continue
        x = (x0 + x1) / 2.0
        dx = x - g['x']
        if not (-0.35 * sp <= dx <= 1.65 * sp):
            continue
        if not (y0 - 0.55 * sp <= g['y'] <= y1 + 0.55 * sp):
            continue
        up = (g['y'] - y0) > (y1 - g['y'])
        # a stem up sits on the right of the head, a stem down on the left
        side_ok = (dx > 0.4 * sp) if up else (dx < 0.6 * sp)
        cand = (0 if side_ok else 1, -(y1 - y0), up, y0 if up else y1, x)
        if best is None or cand < best:
            best = cand
    if best is None:
        return None
    return dict(up=best[2], end=best[3], x=best[4])


def beams_at(beams, st, sp):
    """How many beams cross the free end of this stem, plus any flag."""
    if st is None:
        return 0
    n = 0
    for pts in beams:
        sv = _beam_span(pts, st['x'])
        if sv is None:
            continue
        ytop, ybot = sv
        if not (0.2 * sp <= ybot - ytop <= 0.95 * sp):
            continue
        yc = (ytop + ybot) / 2.0
        if abs(yc - st['end']) <= 2.1 * sp:
            n += 1
    return n


OCT = {0xf0d3}          # the '8va' sign itself


def octave_lines(page, gl):
    """Dashed 8va / 8vb brackets, as (y, x0, x1).  The dashes only count
    where the sign is written at their left end."""
    signs = [g for g in gl if g['c'] in OCT]
    if not signs:
        return []
    short = []
    for d in page.get_drawings():
        r = d['rect']
        if r.height <= 2.6 and 2.0 < r.width < 30:
            short.append((round((r.y0 + r.y1) / 2.0, 1), r.x0, r.x1))
    rows = collections.defaultdict(list)
    for y, a, b in short:
        for k in rows:
            if abs(k - y) <= 1.2:
                rows[k].append((a, b))
                break
        else:
            rows[y].append((a, b))
    out = []
    for y, seg in rows.items():
        if len(seg) < 6:
            continue
        x0 = min(a for a, b in seg)
        x1 = max(b for a, b in seg)
        if x1 - x0 < 40:
            continue
        near = [g for g in signs if abs(g['y'] - y) < 14 and -30 < x0 - g['x'] < 30]
        if near:
            out.append((y, min(g['x'] for g in near) - 16, x1))
    return out


def curves(page):
    """Slur and tie arcs, as (x0, x1, ymid)."""
    out = []
    for d in page.get_drawings():
        if not any(it[0] == 'c' for it in d['items']):
            continue
        r = d['rect']
        if 8 < r.width < 200 and r.height < 22:
            out.append((r.x0, r.x1, (r.y0 + r.y1) / 2.0))
    return out


def _dist(s, g):
    if g['y'] < s['top']:
        return s['top'] - g['y']
    if g['y'] > s['bot']:
        return g['y'] - s['bot']
    return 0.0


def read_page(pdf, pageno, prof=OPUS, ledg=4.5):
    d = pdf if isinstance(pdf, fitz.Document) else fitz.open(pdf)
    pg = d[pageno]
    gl = glyphs(pg)
    hs, vs, beams = lines(pg)
    sts = staves(hs)
    octs = octave_lines(pg, gl)
    arcs = curves(pg)
    # every glyph belongs to its nearest staff, so a ledger note above the
    # bass staff is not also read as a low note under the treble
    own = {i: [] for i in range(len(sts))}
    for g in gl:
        cand = [(i, _dist(s, g)) for i, s in enumerate(sts)
                if on_staff(s, g, ledg)]
        if cand:
            own[min(cand, key=lambda c: c[1])[0]].append(g)
    out = []
    for si, s in enumerate(sts):
        sp = s['sp']
        mine = own[si]
        sizes = [g.get('size', 0) for g in mine]
        norm = max(sizes) if sizes else 0
        flags = [g for g in mine if g['c'] in prof['flag']]
        ev = []
        for g in mine:
            c = g['c']
            if g.get('size', 99) < 0.82 * norm:     # a grace note is drawn small
                continue
            kind = ('black' if c in prof['black'] else
                    'half' if c in prof['half'] else
                    'whole' if c in prof['whole'] else
                    'rest' if c in prof['rest'] else
                    'rest8' if c in prof['rest8'] else None)
            if kind is None:
                continue
            st = stem_of(vs, g, sp) if kind == 'black' else (
                stem_of(vs, g, sp) if kind == 'half' else None)
            if kind == 'whole':
                dur, up = 4.0, None
            elif kind == 'half':
                dur, up = 2.0, (st['up'] if st else None)
            elif kind == 'rest':
                # a whole rest hangs under the 4th line, a half rest sits on the 3rd
                dur = 4.0 if g['y'] < s['ys'][1] + 0.45 * sp else 2.0
                up = None
            elif kind == 'rest8':
                dur, up = 0.5, None
            else:
                nb = beams_at(beams, st, sp)
                if nb == 0 and st is not None and any(
                        abs(f['x'] - st['x']) < 1.2 * sp and abs(f['y'] - st['end']) < 2.2 * sp
                        for f in flags):
                    nb = 1
                dur = 1.0 if nb == 0 else 0.5 / (2 ** (nb - 1))
                up = st['up'] if st else None
            ev.append(dict(x=g['x'], y=g['y'], step=step_of(s, g['y']), dur=dur,
                           up=up, rest=kind.startswith('rest'), kind=kind,
                           stemx=(st['x'] if st else None)))
        # augmentation dots
        dots = [g for g in mine if g['c'] in prof['dot']]
        for dg in dots:
            cand = [e for e in ev if 0 < dg['x'] - e['x'] < 2.4 * sp
                    and abs(dg['y'] - e['y']) < 0.8 * sp]
            if cand:
                e = min(cand, key=lambda e: dg['x'] - e['x'])
                e['dur'] *= 1.5
        # accidentals
        for ag, k in [(g, 1) for g in mine if g['c'] in prof['sharp']] + \
                     [(g, -1) for g in mine if g['c'] in prof['flat']] + \
                     [(g, 0) for g in mine if g['c'] in prof['nat']]:
            cand = [e for e in ev if 0 < e['x'] - ag['x'] < 2.6 * sp
                    and abs(e['y'] - ag['y']) < 0.6 * sp]
            if cand:
                min(cand, key=lambda e: e['x'] - ag['x'])['acc'] = k
        # 8va / 8vb: what is written is an octave from what sounds
        for oy, ox0, ox1 in octs:
            near = min(sts, key=lambda t: min(abs(t['top'] - oy), abs(t['bot'] - oy)))
            if near is not s:
                continue
            lift = 7 if oy < s['top'] else -7
            for e in ev:
                if ox0 <= e['x'] <= ox1 and not e['rest']:
                    e['step'] += lift
        # ties: an arc from one notehead to the next of the same pitch
        notes = [e for e in ev if not e['rest']]
        for ax0, ax1, ay in arcs:
            if not (s['top'] - 5 * sp <= ay <= s['bot'] + 5 * sp):
                continue
            a = [e for e in notes if -0.3 * sp < ax0 - e['x'] < 2.6 * sp]
            b = [e for e in notes if -1.5 * sp < e['x'] - ax1 < 2.6 * sp]
            if not a or not b:
                continue
            a = min(a, key=lambda e: abs(e['y'] - ay))
            b = min(b, key=lambda e: abs(e['y'] - ay))
            if a['step'] == b['step'] and a is not b:
                a['tie'] = True
        ev.sort(key=lambda e: (e['x'], -e['step']))
        bl = [((x0 + x1) / 2.0) for x0, y0, x1, y1, w in vs
              if y0 <= s['top'] + 0.3 * sp and y1 >= s['bot'] - 0.3 * sp
              and (y1 - y0) >= 3.7 * sp]
        bl = sorted(set(round(b, 1) for b in bl))
        keep = []
        for b in bl:
            # a stem that happens to span the staff is not a barline
            if any(abs(b - e['x']) < 1.1 * sp for e in ev if not e['rest']):
                continue
            if any(e['stemx'] is not None and abs(b - e['stemx']) < 2.0
                   for e in ev):
                continue
            if keep and b - keep[-1] < 1.9 * sp:
                continue
            keep.append(b)
        out.append(dict(staff=s, ev=ev, bl=keep))
    return out


def bars_of(st, metre=4.0):
    """Split one staff's events into bars by its barlines."""
    bl = [st['staff']['x0'] - 1] + [b for b in st['bl']] + [st['staff']['x1'] + 9]
    bl = sorted(set(round(b, 1) for b in bl))
    out = []
    for a, b in zip(bl, bl[1:]):
        ev = [e for e in st['ev'] if a < e['x'] <= b]
        if ev:
            out.append(dict(lo=a, hi=b, ev=ev))
    return out


def clusters(ev, sp):
    """Events grouped by the x they are written at (a chord is one group)."""
    out = []
    for e in sorted(ev, key=lambda e: e['x']):
        if out and e['x'] - out[-1][0]['x'] < 0.75 * sp:
            out[-1].append(e)
        else:
            out.append([e])
    for g in out:
        g.sort(key=lambda e: -e['step'])
    return out


def upper(ev, metre=4.0, sp=6.4, tol=1e-6):
    """The melody line of a bar written in two voices.

    The stems tell it first: in a piano staff the upper voice points up.
    Where that does not add up - a high passage with every stem down, say -
    walk the bar left to right taking the top note of each chord, leaving out
    the places the other voice owns, and keep the reading that fills the bar
    and sits highest.
    """
    up = [e for e in ev if e['up'] is True]
    if up and abs(sum(e['dur'] for e in up) - metre) < tol:
        return up, [e for e in ev if e not in up]
    if abs(sum(e['dur'] for e in ev) - metre) < tol:
        return list(ev), []
    gs = clusters(ev, sp)
    tops = [g[0] for g in gs]
    best = []

    def walk(i, got, tot):
        if tot > metre + tol or len(best) > 400:
            return
        if abs(tot - metre) < tol:
            best.append(list(got))
            return
        if i >= len(tops):
            return
        got.append(tops[i])
        walk(i + 1, got, tot + tops[i]['dur'])
        got.pop()
        walk(i + 1, got, tot)

    walk(0, [], 0.0)
    if not best:
        return list(ev), []

    def score(v):
        return (v[0] is tops[0], sum(e['step'] for e in v) / len(v), len(v))
    pick = max(best, key=score)
    return pick, [e for e in ev if e not in pick]
