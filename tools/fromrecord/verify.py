import numpy as np, json
from g2 import *
from melody import M
d=np.load('frames.npz'); mc=d['mc']; v=d['voiced']
PC={'C':0,'D':2,'E':4,'F':5,'G':7,'A':9,'B':11}
def midi(n):
    s=PC[n[0]]; i=1
    while i<len(n) and n[i] in '#b': s+=1 if n[i]=='#' else -1; i+=1
    return s+12*(int(n[i:])+1)
ov=[]; rows=[]
for m,notes in sorted(M.items()):
    for k,L,n in notes:
        p=midi(n); ov.append(dict(m=m,k=k,d=L,p=p))
        # pitch actually sung across the written note (skip its first quarter: the scoop)
        t0_=slot_t(m,k); t1_=t0_+L*E
        a=int((t0_+0.25*(t1_-t0_))*100); b=int(t1_*100)
        vv=v[a:b]
        if vv.sum()<5: rows.append((m,k,n,None,vv.mean())); continue
        sung=np.median(mc[a:b][vv]); rows.append((m,k,n,sung-p,vv.mean()))
json.dump(ov,open('mine.json','w'))
ok=sum(1 for r in rows if r[3] is not None and abs(r[3])<0.6); n=len(rows)
print(f"{ok}/{n} written notes sit within 0.6 semitone of the sung pitch")
for r in rows:
    if r[3] is None or abs(r[3])>=0.6: print('check', r)
