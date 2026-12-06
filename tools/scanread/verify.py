"""Re-read a published song from its scan and diff it against what went up."""
import json, scan, scanread, scantok


def read_pages(pdf, pages, fifths, metre=4.0, dpi=300, thr=0.62, treble=None, ts_first=True):
    out = []
    for k, pg in enumerate(pages):
        r = scan.read_page(pdf, pg, dpi)
        tr = treble[k] if treble else list(range(0, len(r['staves']), 2))
        ton = (tr[0],) if (k == 0 and ts_first) else ()
        _, res = scanread.page(pdf, pg, tr, 0, ton, dpi, metre, thr)
        for si, x in zip(tr, res):
            for bar in x['bars']:
                tot = sum(e['dur'] for e in bar)
                out.append(dict(page=pg, staff=si, tot=tot,
                                tok=scantok.bars_to_tokens([bar], fifths)[0]))
    return out


def pitches(tok):
    return [t.split(':')[0] for t in tok.split() if not t.startswith('r:')]


def diff(published, scanned, metre=4.0):
    """Line up bar for bar and report where the pitches differ."""
    rows = []
    n = max(len(published), len(scanned))
    for i in range(n):
        p = published[i] if i < len(published) else None
        s = scanned[i] if i < len(scanned) else None
        pp = pitches(p) if p else None
        sp_ = pitches(s['tok']) if s else None
        bad = (s is not None and abs(s['tot'] - metre) > 1e-6)
        same = (pp == sp_)
        rows.append(dict(i=i, pub=p, scan=(s['tok'] if s else None), same=same,
                         flagged=bad, pubp=pp, scanp=sp_))
    return rows


def report(name, rows, limit=400):
    bad = [r for r in rows if not r['same']]
    print('%-30s %3d bars, %3d differ' % (name, len(rows), len(bad)))
    for r in bad[:limit]:
        print('   bar %-3d %s' % (r['i'] + 1, 'SCAN-FLAGGED' if r['flagged'] else 'differs'))
        print('      up : %s' % (r['pub'] or '-'))
        print('      scan: %s' % (r['scan'] or '-'))
    return bad
