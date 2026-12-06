"""Turn a scanned read into the token bars tokpiece wants."""
import scanread

LET = 'CDEFGAB'
SHARPS = ['F', 'C', 'G', 'D', 'A', 'E', 'B']
FLATS = ['B', 'E', 'A', 'D', 'G', 'C', 'F']
NOTE = {'4.0': '1', '3.0': '2.', '2.0': '2', '1.5': '4.', '1.0': '4', '0.75': '8.',
        '0.5': '8', '0.375': '16.', '0.25': '16', '0.125': '32', '6.0': '1.'}


def keymap(fifths):
    m = {}
    if fifths > 0:
        for l in SHARPS[:fifths]:
            m[l] = 1
    else:
        for l in FLATS[:-fifths]:
            m[l] = -1
    return m


def dname(d):
    k = '%g' % d
    if k in NOTE:
        return NOTE[k]
    k = str(float(d))
    if k in NOTE:
        return NOTE[k]
    # a misread can leave a length no note has; show the nearest one so the bar
    # still prints and can be looked at, rather than stopping the whole song
    best = min(NOTE, key=lambda x: abs(float(x) - float(d)))
    return NOTE[best] + '?'


def bars_to_tokens(bars, fifths):
    km = keymap(fifths)
    out = []
    for bar in bars:
        state = {}
        toks = []
        for e in bar:
            if e['kind'] == 'r':
                toks.append('r:' + dname(e['dur']))
                continue
            l, o = e['letter'], e['oct']
            if e.get('acc') is not None:
                state[(l, o)] = e['acc']
            a = state.get((l, o), km.get(l, 0))
            s = {1: '#', -1: 'b', 0: ''}[a]
            d = dname(e['dur'] * 1.5) + 't' if e.get('trip') else dname(e['dur'])
            toks.append('%s%s%d:%s%s' % (l, s, o, d, '~' if e.get('tie') else ''))
        out.append(' '.join(toks))
    return out


def song_bars(pdf, pages, fifths, metre=4.0, dpi=300, thr=0.62):
    """pages: [(pageno, [treble staff indexes], nacc, (staves with a time signature))]"""
    allbars = []
    for pg, treble, nacc, tson in pages:
        r, res = scanread.page(pdf, pg, treble, nacc, tson, dpi, metre, thr)
        for si, x in zip(treble, res):
            for bar in x['bars']:
                allbars.append((pg, si, bar))
    return allbars
