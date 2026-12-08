import numpy as np, matplotlib, json, sys; matplotlib.use('Agg'); import matplotlib.pyplot as plt
from g2 import *
d=np.load('frames.npz'); mc=d['mc']; v=d['voiced']
names='C C# D Eb E F F# G Ab A Bb B'.split()
t=np.arange(len(mc))*0.01
m0,m1=int(sys.argv[1]),int(sys.argv[2]); out=sys.argv[3]
ov=json.load(open(sys.argv[4])) if len(sys.argv)>4 else []
a=start(m0)-0.15; b=start(m1)+0.15 if m1<=NB else start(NB)+length(NB)*E
sel=(t>=a)&(t<b)&v
lo,hi=43,67
fig,ax=plt.subplots(figsize=(24,7.5),dpi=70)
for p in range(lo,hi+1):
    ink=p%12 in (5,7,9,10,0,2,4); ax.axhline(p,color='#aaa' if ink else '#e6e6e6',lw=0.8,zorder=0)
for m in range(m0,m1):
    for k in range(length(m)+1):
        x=slot_t(m,k); ax.axvline(x,color='k' if k in (0,length(m)) else ('#f99' if k%3==0 else '#eee'),lw=2 if k in (0,length(m)) else 0.8,zorder=1)
        if k<length(m): ax.text(x+0.02,lo-0.45,str(k),fontsize=8,color='#888')
    ax.text(start(m)+0.03,hi+0.1,f"m{m}",fontsize=14)
for o in ov:
    x0=slot_t(o['m'],o['k']); w=o['d']*E
    if x0+w<a or x0>b or o.get('p') is None: continue
    ax.add_patch(plt.Rectangle((x0,o['p']-0.4),w,0.8,color='orange',alpha=0.35,zorder=1.5))
ax.scatter(t[sel],mc[sel],s=6,c='#1a5',zorder=2)
ax.set_xlim(a,b); ax.set_ylim(lo-0.6,hi+0.8)
ax.set_yticks(range(lo,hi+1)); ax.set_yticklabels([names[p%12]+str(p//12-1) for p in range(lo,hi+1)],fontsize=10)
plt.tight_layout(); plt.savefig(out)
