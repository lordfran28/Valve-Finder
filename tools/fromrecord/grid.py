import numpy as np, librosa
sr=22050; hop=256; oe=np.load('oe_acc.npy'); fr=sr/hop
oe=oe/np.percentile(oe,99)
def score(t0,T,a,b):
    # eighth grid weights: beat 1.0, other eighths 0.4
    s=0; k0=int(np.ceil((a-t0)/(T/3))); k1=int((b-t0)/(T/3))
    for k in range(k0,k1+1):
        t=t0+k*T/3; i=int(round(t*fr))
        if 0<=i<len(oe): s+= oe[max(0,i-2):i+3].max()*(1.0 if k%3==0 else 0.35)
    return s/(k1-k0+1)
best=None
for T in np.arange(0.820,0.855,0.0005):
    for t0 in np.arange(0,T,0.005):
        s=score(t0,T,2,195)
        if best is None or s>best[0]: best=(s,T,t0)
print('global',best, 'bpm',60/best[1])
# local refine per 24 s window, phase drift
s,T,t0=best
for a in range(0,192,24):
    loc=max(((score(t0+dt,T,a,a+24),dt) for dt in np.arange(-0.08,0.081,0.01)))
    print(a, 'phase shift', round(loc[1],3), round(loc[0],3))
np.save('grid.npy',np.array([T,t0]))
