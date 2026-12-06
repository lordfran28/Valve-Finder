"""Read a whole song from a run of scanned pages and show every bar with its check."""
import sys, scan, scanread, scantok


def run(pdf, pages, fifths, metre=4.0, ts_first=True, dpi=300, thr=0.62, treble=None):
    out = []
    i = 0
    for k, pg in enumerate(pages):
        r = scan.read_page(pdf, pg, dpi)
        tr = treble[k] if treble else list(range(0, len(r['staves']), 2))
        ton = (tr[0],) if (k == 0 and ts_first) else ()
        _, res = scanread.page(pdf, pg, tr, 0, ton, dpi, metre, thr)
        for si, x in zip(tr, res):
            edges = [x['x0']] + list(x['bl']) + [2470]
            for j, bar in enumerate(x['bars']):
                fx, lx = bar[0]['x'], bar[-1]['x']
                lo = max([e for e in edges if e <= fx] or [x['x0']])
                hi = min([e for e in edges if e >= lx] or [2470])
                fix = scanread.try_voices(bar, metre) or scanread.try_triplets(bar, metre)
                if fix:
                    bar = fix
                tot = sum(e['dur'] for e in bar)
                tk = scantok.bars_to_tokens([bar], fifths)[0]
                flag = 'OK' if abs(tot - metre) < 1e-6 else '**'
                print('%3d p%-3d s%-2d %5.2f %s  %s' % (i, pg, si, tot, flag, tk))
                out.append(dict(i=i, page=pg, staff=si, tot=tot, tok=tk, bar=bar, lo=lo, hi=hi))
                i += 1
    bad = [b['i'] for b in out if abs(b['tot'] - metre) > 1e-6]
    print('--- %d bars, %d need a look: %s' % (len(out), len(bad), bad))
    return out
