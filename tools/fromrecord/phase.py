import numpy as np, librosa, soundfile as sf
T,t0=np.load('grid.npy')
a,sr=sf.read('acc22.wav')
C=librosa.feature.chroma_cqt(y=a,sr=sr,hop_length=512,bins_per_octave=36); cf=sr/512
B=librosa.feature.chroma_cqt(y=a,sr=sr,hop_length=512,fmin=librosa.note_to_hz('C1'),n_octaves=3,bins_per_octave=36)
nbt=int((200-t0)/T)
k0=-3
beats=[t0+k*T for k in range(k0,nbt)]
def bc(s,e,M): x=M[:,int(s*cf):int(e*cf)].mean(axis=1); return x/(np.linalg.norm(x)+1e-9)
F=[np.concatenate([bc(s,s+T,C),1.5*bc(s,s+T,B)]) for s in beats]
nov=[0]+[1-np.dot(F[i],F[i-1])/ (np.linalg.norm(F[i])*np.linalg.norm(F[i-1])) for i in range(1,len(F))]
nov=np.array(nov)
# print novelty per beat as rows of 4 (aligned to current grid: beat index k, grid bar = k//4)
for i in range(0,len(beats),4):
    k=i+k0
    print(f"grid bar {k//4:3d} t={beats[i]:6.1f}  "+'  '.join(f"{nov[j]:.2f}" for j in range(i,min(i+4,len(beats)))))
