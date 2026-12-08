import torch, torchcrepe, soundfile as sf, numpy as np, time
torch.set_num_threads(2)
x, sr = sf.read('voc16.wav'); x = torch.tensor(x, dtype=torch.float32)[None]
t=time.time()
pitch, per = torchcrepe.predict(x, sr, hop_length=160, fmin=60, fmax=1100, model='full', decoder=torchcrepe.decode.viterbi, return_periodicity=True, batch_size=512, device='cpu')
print('secs', time.time()-t)
np.savez('crepe.npz', f0=pitch[0].numpy(), per=per[0].numpy())
