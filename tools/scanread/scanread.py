"""Read the melody staff of a scanned song page, bar by bar, and check the sums."""
import numpy as np, cv2, scan, scan2, scan3, scan4, scan5, chordtop


def read_staff(r, si, tmpl, nacc, timesig=False, clef='G', metre=4.0, thr=0.62, ledg=3.4, smax=4, smin=-12):
    s = r['staves'][si]
    nol, b = r['nol'], r['bin']
    x0 = scan5.music_start(nol, s, nacc, ledg, timesig, b)
    hs, _ = scan3.heads(nol, s, ledg, x0, None, thr, tmpl)
    wh = scan3.wholes(nol, s, ledg, x0, None) + scan3.hollows(nol, s, 3.0, x0, None)
    for w in wh:
        if not any(abs(w['x'] - h['x']) < 0.6 * s['sp'] and abs(w['y'] - h['y']) < 0.6 * s['sp']
                   for h in hs):
            hs.append(w)
    hs.sort(key=lambda h: h['x'])
    # a beam is a long bar of ink and the template will sometimes match on it;
    # a notehead's ink runs about a space and a half across, never seven. A tie
    # or slur through a head makes one row run wide too, so ask its whole height.
    hs = [h for h in hs if h.get('rw', 1.4) <= 2.6 or not chordtop.on_beam(nol, s, h, ledg)]
    hs = [dict(h, step=int(round(h['step']))) for h in hs]
    lm, lx, ly = scan3.ledger_mask(nol, s, ledg, x0, None)
    hs = [h for h in hs if smin <= h['step'] <= smax]
    hs = [h for h in hs if not scan3.needs_ledger(h['step'])
          or scan3.has_ledger(lm, lx, ly, s['sp'], h['x'], h['y'])]
    hs, grace = scan5.drop_graces(hs, s['sp'])
    hs = chordtop.lift(nol, s, hs, lm, lx, ly, ledg, smax, smin)
    cs = scan5.comps(nol, s, ledg)
    tie = scan5.ties(nol, s, hs, ledg)
    acc = scan5.accidentals(nol, s, hs, ledg)
    tied_from = set(i for i, j in tie)
    ev = []
    for k, h in enumerate(hs):
        st = scan2.find_stem(nol, s, h)
        nb = scan2.beams_flags(nol, s, h, st)
        dt = scan2.has_dot(nol, s, h, cs)
        sstep = h.get('topstep', h['step'])
        l, o = scan.pitch(sstep, clef)
        ev.append(dict(kind='n', x=h['x'], y=h['y'], step=sstep, letter=l, oct=o,
                       filled=h['filled'], beams=nb, dot=dt, score=h['score'], acc=acc.get(k),
                       up=(st['up'] if st else None),
                       dur=scan2.dur(h, st, nb, dt), tie=(k in tied_from), i=k))
    for rr in scan4.rests(nol, s, 1.35, x0, None, hs):
        mid = (s['top'] + s['bot']) / 2.0
        if rr['dur'] in (2.0, 4.0):
            d1 = abs(rr['y'] - (s['top'] + s['sp']))
            d2 = abs(rr['y'] - (s['top'] + 2 * s['sp']))
            if min(d1, d2) > 0.45 * s['sp']:
                continue
            rr['dur'] = 4.0 if d1 < d2 else 2.0
        ev.append(dict(kind='r', x=rr['x'], y=rr['y'], dur=rr['dur']))
    ev.sort(key=lambda d: d['x'])
    raw = scan2.barlines(b, s)
    loose = scan2.barlines(b, s, join=0.0)
    if len(loose) > len(raw):   # a vocal staff's barlines stop at the staff
        raw = sorted(set(raw) | set(loose))
    bl = scan5.clean_barlines(raw, hs, s['sp'])
    bl = [x for x in bl if x > x0]
    bars = scan4.to_bars(ev, bl, metre)
    return dict(bars=bars, bl=bl, x0=x0, staff=s, grace=grace, ties=tie, ev=ev)


def show(res, metre=4.0, label=''):
    ok = True
    for i, bar in enumerate(res['bars']):
        tot = sum(e['dur'] for e in bar)
        good = abs(tot - metre) < 1e-6
        ok = ok and good
        txt = ' '.join(
            (('%s%s%d' % (e['letter'], {None: '', -1: 'b', 1: '#', 0: 'n'}[e.get('acc')], e['oct']))
             + (':%g' % e['dur']) + ('~' if e.get('tie') else ''))
            if e['kind'] == 'n' else ('r:%g' % e['dur'])
            for e in bar)
        print('  %s bar%-2d %5.2f %s %s' % (label, i, tot, 'OK' if good else '**', txt))
    return ok


def best_ink(pdf, pageno, treble, dpi=300, thr=0.62, ledg=3.4):
    """Pick how dark to call ink on this page. A pale scan loses half its
    noteheads under the usual automatic threshold, so try a few and keep the one
    that finds the most heads on the staves we are reading."""
    best, bink = None, None
    for ink in (None, 190, 200, 210, 220):
        try:
            r = scan.read_page(pdf, pageno, dpi, ink)
        except Exception:
            continue
        if len(r['staves']) <= max(treble):
            continue
        t = scan3.page_template(r, treble)
        n = 0
        for si in treble:
            hs, _ = scan3.heads(r['nol'], r['staves'][si], ledg, 100, None, thr, t)
            n += len(hs)
        if best is None or n > best:
            best, bink = n, ink
    return bink


def page(pdf, pageno, treble, nacc, timesig_on=(), dpi=300, metre=4.0, thr=0.62, ledg=3.4, smax=4, smin=-12, ink=None):
    r = scan.read_page(pdf, pageno, dpi, ink)
    t = scan3.page_template(r, treble)
    out = []
    for si in treble:
        res = read_staff(r, si, t, nacc, si in timesig_on, metre=metre, thr=thr, ledg=ledg, smax=smax, smin=smin)
        out.append(res)
    return r, out


def try_triplets(bar, metre=4.0):
    """A bar that overshoots often holds a triplet the reader cannot see: look for a
    run of three equal notes that makes the sum come right when taken as one."""
    tot = sum(e['dur'] for e in bar)
    if abs(tot - metre) < 1e-6 or tot < metre:
        return None
    n = len(bar)
    for i in range(n - 2):
        a, b, c = bar[i], bar[i + 1], bar[i + 2]
        if a['kind'] != 'n' or b['kind'] != 'n' or c['kind'] != 'n':
            continue
        if not (abs(a['dur'] - b['dur']) < 1e-9 and abs(b['dur'] - c['dur']) < 1e-9):
            continue
        if abs(tot - a['dur'] + 2.0 * a['dur'] / 3.0 * 3 - a['dur'] * 3 + a['dur'] * 3
               - metre) > 1e-9:
            pass
        new = tot - 3 * a['dur'] + 2 * a['dur']
        if abs(new - metre) < 1e-6:
            out = [dict(e) for e in bar]
            for k in (i, i + 1, i + 2):
                out[k]['trip'] = True
                out[k]['dur'] = a['dur'] * 2.0 / 3.0
            return out
    return None


def try_voices(bar, metre=4.0):
    """Two voices in one staff: the tune is the up-stem one. If dropping the
    down-stem notes makes the bar count right, that is what the staff holds."""
    tot = sum(e['dur'] for e in bar)
    if abs(tot - metre) < 1e-6 or tot < metre:
        return None
    for want in (True, False):
        keep = [e for e in bar if e['kind'] == 'r' or e.get('up') is None or e['up'] is want]
        if len(keep) == len(bar) or not keep:
            continue
        if abs(sum(e['dur'] for e in keep) - metre) < 1e-6:
            return keep
    return None
