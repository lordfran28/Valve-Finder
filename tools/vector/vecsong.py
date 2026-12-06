"""Read a whole born-digital score's melody line and show every bar with its check."""
import vecstaff, fitz, warnings
warnings.filterwarnings('ignore')

SH = ['F', 'C', 'G', 'D', 'A', 'E', 'B']
FL = ['B', 'E', 'A', 'D', 'G', 'C', 'F']
LET = 'CDEFGAB'
VAL = [(4.0, '1'), (3.0, '2.'), (2.0, '2'), (1.5, '4.'), (1.0, '4'),
       (0.75, '8.'), (0.5, '8'), (0.375, '16.'), (0.25, '16'), (0.125, '32')]


def keymap(fifths):
    m = {}
    if fifths > 0:
        for l in SH[:fifths]:
            m[l] = 1
    else:
        for l in FL[:-fifths]:
            m[l] = -1
    return m


def name(step, acc, fifths, clef='G'):
    """step 0 = F5 on a treble staff."""
    base = 5 * 7 + 3 if clef == 'G' else 3 * 7 + 5   # F5 / A3 as a diatonic index
    idx = base + step
    letter = LET[idx % 7]
    octv = idx // 7
    km = keymap(fifths)
    a = km.get(letter, 0) if acc is None else acc
    return '%s%s%d' % (letter, {1: '#', -1: 'b', 0: ''}[a], octv)


def dname(d):
    for v, n in VAL:
        if abs(d - v) < 1e-6:
            return n
    best = min(VAL, key=lambda v: abs(v[0] - d))
    return best[1] + '?'


def tok(ev, fifths, clef='G'):
    out = []
    for e in ev:
        if e['rest']:
            out.append('r:' + dname(e['dur']))
        else:
            out.append('%s:%s%s' % (name(e['step'], e.get('acc'), fifths, clef),
                                    dname(e['dur']), '~' if e.get('tie') else ''))
    return ' '.join(out)


def run(pdf, fifths, metre=4.0, trebles=None, pages=None, clef='G'):
    d = fitz.open(pdf)
    pages = pages if pages is not None else range(len(d))
    out, i = [], 0
    for pg in pages:
        r = vecstaff.read_page(d, pg)
        tr = trebles[pg] if trebles else range(0, len(r), 2)
        for si in tr:
            s = r[si]
            sp = s['staff']['sp']
            for b in vecstaff.bars_of(s, metre):
                top, low = vecstaff.upper(b['ev'], metre, sp)
                t = sum(e['dur'] for e in top)
                ok = abs(t - metre) < 1e-6
                print('%3d p%-2d s%-2d %5.2f %s  %s' % (i, pg, si, t,
                                                        'OK' if ok else '**',
                                                        tok(top, fifths, clef)))
                out.append(dict(i=i, page=pg, staff=si, tot=t,
                                tok=tok(top, fifths, clef), bar=top, low=low,
                                lo=b['lo'], hi=b['hi']))
                i += 1
    bad = [b['i'] for b in out if abs(b['tot'] - metre) > 1e-6]
    print('--- %d bars, %d need a look: %s' % (len(out), len(bad), bad))
    return out
