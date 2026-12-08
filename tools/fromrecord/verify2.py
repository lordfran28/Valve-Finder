import numpy as np, json
from g2 import *
from melody import M
from verify import midi
d=np.load('frames.npz'); mc=d['mc']; v=d['voiced']
flags=[]; n=0; ok=0
spans=[]
for m,notes in sorted(M.items()):
    for k,L,nn in notes:
        p=midi(nn); n+=1
        a=slot_t(m,k)-1.0*E; b=slot_t(m,k)+L*E+0.5*E
        i0,i1=int(a*100),int(b*100); x=mc[i0:i1]; vv=v[i0:i1]
        hit=np.sum(vv & (np.abs(x-p)<0.55))*0.01
        need=min(0.10, 0.35*L*E)
        spans.append((slot_t(m,k),slot_t(m,k)+L*E,p))
        if hit>=need: ok+=1
        else: flags.append((m,k,nn,round(hit,2)))
print(f"{ok}/{n} written notes are heard at that pitch near where they're written")
for f in flags: print('  not found:',f)
# converse: stable sung pitches of 0.25 s or more that no written note covers
t=np.arange(len(mc))*0.01; miss=[]
i=0
while i<len(mc):
    if not v[i]: i+=1; continue
    q=round(mc[i]); j=i
    while j<len(mc) and v[j] and abs(mc[j]-q)<0.55: j+=1
    if (j-i)*0.01>=0.25:
        mid=(i+j)/2*0.01
        cov=any(s-0.35<=mid<=e+0.35 and abs(p-q)<0.6 for s,e,p in spans)
        if not cov: miss.append((round(i*0.01,2),round((j-i)*0.01,2),int(q)))
    i=max(j,i+1)
names='C C# D Eb E F F# G Ab A Bb B'.split()
print(len(miss),'sung stretches (0.25 s+) not covered:')
for s,du,q in miss: print('  ',s,du,names[q%12]+str(q//12-1))
