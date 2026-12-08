import numpy as np
T,t0=np.load('grid.npy'); E=T/3   # t0 = 2.783 (first sung downbeat)
NB=58
def start(m):
    if m==1: return t0-3*T
    if m<=25: return t0+(m-2)*4*T
    if m==26: return t0+24*4*T
    return t0+24*4*T+3*T+(m-27)*4*T
def length(m): return 9 if m in (1,26) else 12   # in eighths
def slot_t(m,k): return start(m)+k*E
