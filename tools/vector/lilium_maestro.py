import sys; sys.path.insert(0, "/tmp/omr")
import msx, msdrive, msong, importlib, json
_orig = msx.page_data
def page_data(p):
    hs,vs,beams,gl,curves,dash = _orig(p)
    for dr in p.get_drawings():
        it = dr['items']
        if dr['type'] != 's' or len(it) < 6 or not all(i[0]=='l' for i in it): continue
        xs=[];ys=[]
        for i in it:
            for pt in i[1:]: xs.append(pt.x); ys.append(pt.y)
        if max(xs)-min(xs) > 8 and max(ys)-min(ys) < 14:
            curves.append((min(xs), max(xs), sum(ys)/len(ys)))
    return hs,vs,beams,gl,curves,dash
msx.page_data = page_data
importlib.reload(msdrive); msdrive.msx = msx
msx.set_profile(fonts={'Maestro'}, yoff=4.40/5.12,
    nh={0x77:4.0,0xcc:2.0,0xa1:1.0},
    rest={0xce:4.0,0xcf:2.0,0xe4:1.0,0xe5:0.5,0xe6:0.25},
    flag={}, acc={0x23:1,0x62:-1,0x6e:0}, clef={0x26:'G',0x3f:'F'}, dot=0x2e)

P='/mnt/user-data/uploads/d939d498-Elfenlied_Liliumviolin.pdf'
S = msdrive.read(P)
key = {}
bars = []
for si, s in enumerate(S):
    r = s['rows'][0]
    if r['key']: key = r['key']
    ev = msdrive.topvoice(r)
    sp = r['sp']
    # ties: a slur between two notes of the same pitch
    for i in range(len(ev)-1):
        a, b2 = ev[i], ev[i+1]
        if a['kind'] != 'n' or b2['kind'] != 'n': continue
        if a['p'] != b2['p'] or a['o'] != b2['o']: continue
        for cx0, cx1, cy in s['curves']:
            if (a['x']-0.2*sp <= cx0 <= a['x']+2.2*sp and b2['x']-2.6*sp <= cx1 <= b2['x']+0.6*sp
                    and abs(cy-a['y']) < 2.4*sp):
                a['tie'] = True; break
    edges = list(r['bars'])
    # on some pages the barline that closes the system is drawn too thin to
    # be found: if the staff runs on well past the last one, close it there
    if r['x1'] - edges[-1] > 20: edges.append(r['x1'] + 2)
    spans = [(None, edges[0])] + [(edges[k], edges[k+1]) for k in range(len(edges)-1)]
    for a, b in spans:
        grp = [e for e in ev if (a is None or a-0.5 < e['x']) and e['x'] < b-0.5]
        if not grp: continue
        cur = dict(key)
        for n in grp:
            if n['kind'] == 'n':
                if n['alt'] is not None: cur[n['p']] = n['alt']
                n['kalt'] = cur.get(n['p'], 0)
        bars.append((grp, sum(n['dur'] for n in grp)))
# drop a tie that does not land on the same pitch next
flat = [n for b, t in bars for n in b]
for i, n in enumerate(flat):
    if n.get('tie'):
        nx = flat[i+1] if i+1 < len(flat) else None
        if (not nx or nx['kind'] != 'n' or nx['p'] != n['p'] or nx['o'] != n['o']
                or nx.get('kalt', 0) != n.get('kalt', 0)):
            n['tie'] = False
toks = [' '.join(msong.tok(n) for n in b) for b, t in bars]
tot = [t for b, t in bars]
bad = [(i, tot[i], toks[i]) for i in range(len(bars)) if abs(tot[i]-4.0) > 1e-6]
print('key', key, 'bars', len(bars), 'ties', sum(s.count('~') for s in toks))
print('not 4.0:', bad)
json.dump(toks, open('/tmp/lilium_toks.json', 'w'))
for i, s in enumerate(toks): print('%2d %5.2f  %s' % (i, tot[i], s))
