import numpy as np, soundfile as sf, librosa
m,sr=sf.read('mix22.wav'); v,_=sf.read('voc22.wav'); n=min(len(m),len(v)); m=m[:n]; v=v[:n]
g=np.dot(m,v)/np.dot(v,v); print('gain',g)
# check lag
c=np.correlate(m[sr*30:sr*30+sr//2], v[sr*30:sr*30+sr//2],'full'); print('lag', np.argmax(c)-(sr//2-1))
a=m-g*v; print('residual energy ratio', np.sum(a**2)/np.sum(m**2))
sf.write('acc22.wav',a,sr)
oe=librosa.onset.onset_strength(y=a,sr=sr,hop_length=256)
tg=librosa.feature.tempogram(onset_envelope=oe,sr=sr,hop_length=256,win_length=1024)
bpms=librosa.tempo_frequencies(tg.shape[0],sr=sr,hop_length=256)
# global tempo candidates
ac=tg.mean(axis=1); idx=np.argsort(-ac)[:12]; print([(round(bpms[i],1),round(ac[i],3)) for i in idx if 30<bpms[i]<300])
# local tempo per 20 s
for s in range(0,200,20):
    fr=slice(int(s*sr/256),int((s+20)*sr/256)); a2=tg[:,fr].mean(axis=1)
    cand=[(round(bpms[i],1)) for i in np.argsort(-a2)[:6] if 50<bpms[i]<250]
    print(s, cand)
np.save('oe_acc.npy',oe)
