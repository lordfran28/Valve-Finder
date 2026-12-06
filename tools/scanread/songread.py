"""Read a whole song from a run of scanned pages and show every bar with its check."""
import sys, scan, scanread, scantok


def run(pdf, pages, fifths, metre=4.0, ts_first=True, dpi=300, thr=0.62, treble=None, ledg=3.4, smax=4, smin=-12, autoink=False):
    out = []
    i = 0
    for k, pg in enumerate(pages):
        r = scan.read_page(pdf, pg, dpi)
        tr = treble[k] if treble else list(range(0, len(r['staves']), 2))
        ink = scanread.best_ink(pdf, pg, tr, dpi, thr, ledg) if autoink else None
        ton = (tr[0],) if (k == 0 and ts_first) else ()
        _, res = scanread.page(pdf, pg, tr, 0, ton, dpi, metre, thr, ledg, smax, smin, ink)
        for si, x in zip(tr, res):
            edges = [x['x0']] + list(x['bl']) + [2470]
            for j, bar in enumerate(x['bars']):
                fx, lx = bar[0]['x'], bar[-1]['x']
                lo = max([e for e in edges if e <= fx] or [x['x0']])
                hi = min([e for e in edges if e >= lx] or [2470])
                fix = scanread.try_voices(bar, metre) or scanread.try_triplets(bar, metre)
                mended = False
                if fix:
                    bar, mended = fix, True
                tot = sum(e['dur'] for e in bar)
                tk = scantok.bars_to_tokens([bar], fifths)[0]
                good = abs(tot - metre) < 1e-6
                # a bar that only adds up after a repair is a guess: look at it
                flag = ('~~' if mended else 'OK') if good else '**'
                print('%3d p%-3d s%-2d %5.2f %s  %s' % (i, pg, si, tot, flag, tk))
                out.append(dict(i=i, page=pg, staff=si, tot=tot, tok=tk, bar=bar, lo=lo, hi=hi,
                                mended=mended))
                i += 1
    bad = [b['i'] for b in out if abs(b['tot'] - metre) > 1e-6]
    mend = [b['i'] for b in out if b.get('mended') and abs(b['tot'] - metre) < 1e-6]
    print('--- %d bars, %d need a look: %s' % (len(out), len(bad), bad))
    if mend:
        print('    %d mended by a guess, check them too: %s' % (len(mend), mend))
    return out
