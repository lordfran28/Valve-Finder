import numpy as np, soundfile as sf, scipy.signal as ss
d=np.load('crepe.npz'); f0=d['f0']; per=d['per']; hop=0.01
y,sr=sf.read('voc16.wav'); n=len(f0)
rms=np.array([np.sqrt(np.mean(y[i*160:i*160+400]**2)) for i in range(n)])
db=20*np.log10(rms+1e-9); 
voiced=(per>0.45)&(db>db.max()-40)
m=12*np.log2(np.maximum(f0,1)/440)+69
# tuning offset
frac=((m[voiced]+0.5)%1)-0.5
hist,edges=np.histogram(frac,bins=50,range=(-0.5,0.5)); tun=edges[np.argmax(hist)]+0.01
print('tuning offset (semitones):',round(float(tun),3), 'voiced frames', voiced.sum())
mc=m-tun
pc=np.zeros(12)
for v in mc[voiced]: pc[int(round(v))%12]+=1
names='C C# D D# E F F# G G# A A# B'.split()
print('vocal pitch classes:',{names[i]:int(pc[i]) for i in np.argsort(-pc)})
np.savez('frames.npz', mc=mc, voiced=voiced, db=db)
