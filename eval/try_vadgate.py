import sys, os
sys.path.insert(0,'eval'); sys.path.insert(0,'model')
import numpy as np, pywt
from io_util import load, clean_path, noisy_path
from metrics import pesq, stoi
import hybrid as H

def enhance_gated(x, p, k_tau=1.0, mode="gated"):
    N,M=p.N,p.M; win=H._window(N)
    xp=np.concatenate([np.zeros(M),x,np.zeros(N)]); T=(len(xp)-N)//M+1
    spec=np.fft.rfft(np.stack([xp[i*M:i*M+N]*win for i in range(T)]),axis=1)
    ss=H.SpectralSubtractor(p); out=[];vad=[]
    for i in range(T):
        X,s=ss.subtract(spec[i]); out.append(X); vad.append(s)
    spec=H.smooth_frames(np.stack(out),p.smooth_W,p.smooth_mode)
    tf=np.fft.irfft(spec,n=N,axis=1)
    sig=None; res=[]
    for i in range(T):
        c=pywt.wavedec(tf[i],p.wavelet,level=p.level,mode="periodization")
        cur=np.array([np.median(np.abs(D))/0.6745 for D in c[1:]])
        if sig is None: sig=cur
        elif not vad[i]: sig=0.9*sig+0.1*cur      # noise-only frames update sigma
        o=[c[0]]
        for D,sg in zip(c[1:],sig):
            tau=k_tau*sg*np.sqrt(2*np.log(N))
            o.append(H._soft(D,tau))
        res.append(pywt.waverec(o,p.wavelet,mode="periodization"))
    y=np.zeros(len(xp))
    for i in range(T): y[i*M:i*M+N]+=res[i]*win
    return y[M:M+len(x)]

files=[(k,n,s) for k in range(1,6) for n in ("babble","car","street") for s in (0,5,10,15)]
data=[(load(clean_path(k))[0],load(noisy_path(n,s,k))[0]) for k,n,s in files]
p=H.Params()
def sc(f):
    P=S=0
    for c,x in data: y=f(x); P+=pesq(c,y); S+=stoi(c,y)
    return round(P/len(data),3), round(S/len(data),3)
print("ss    ", sc(lambda x:H.enhance(x,"ss",p)))
print("hybrid", sc(lambda x:H.enhance(x,"hybrid",p)))
for k in (0.25,0.5,1.0):
    print("gated k",k, sc(lambda x:enhance_gated(x,p,k)))
