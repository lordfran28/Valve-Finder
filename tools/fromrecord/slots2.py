import numpy as np, librosa, soundfile as sf
from g2 import *
d=np.load('frames.npz'); mc=d['mc']; v=d['voiced']
names='C C# D Eb E F F# G Ab A Bb B'.split()
def nm(p): p=int(p); return names[p%12]+str(p//12-1)
y,sr=sf.read('voc22.wav'); oe=librosa.onset.onset_strength(y=y,sr=sr,hop_length=256)
ons=librosa.onset.onset_detect(onset_envelope=oe,sr=sr,hop_length=256,units='time',delta=0.08)
rows=[]
for m in range(1,NB+1):
    cells=[]
    for k in range(length(m)):
        a_=slot_t(m,k); b_=a_+E; i0,i1=int(a_*100),int(b_*100); vv=v[i0:i1]
        on=any((o>=a_-0.05)&(o<b_-0.05) for o in ons)
        if vv.mean()<0.4: cells.append(('|' if on else ' ')+'  .   '); continue
        p=np.median(mc[i0:i1][vv]); q=int(round(p))
        cells.append(('|' if on else ' ')+f"{nm(q):4s}{'+' if p-q>0.25 else ('-' if p-q<-0.25 else ' ')} ")
    rows.append(f"m{m:2d} {start(m):6.2f} | "+' :'.join(''.join(cells[i:i+3]) for i in range(0,len(cells),3)))
open('slots2.txt','w').write('\n'.join(rows)); print('\n'.join(rows))
