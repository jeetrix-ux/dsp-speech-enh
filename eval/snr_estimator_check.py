"""Which streaming SNR estimate tracks the true input SNR? Tuning split only."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
import numpy as np
from io_util import load, noisy_path
from hybrid import Params, SpectralSubtractor, _window

p = Params(); win = _window(p.N)
rows = []
for k in range(1, 6):
    for n in ("babble", "car", "street"):
        for s in (0, 5, 10, 15):
            x, _ = load(noisy_path(n, s, k))
            xp = np.concatenate([np.zeros(p.M), x, np.zeros(p.N)])
            T = (len(xp) - p.N) // p.M + 1
            ss = SpectralSubtractor(p); E = []; En = []; vad = []
            for i in range(T):
                X = np.fft.rfft(xp[i * p.M:i * p.M + p.N] * win)
                _, sp = ss.subtract(X)
                E.append(np.sum(np.abs(X) ** 2)); En.append(np.sum(ss.noise ** 2)); vad.append(sp)
            E, En, vad = map(np.array, (E, En, vad))
            a = 10 * np.log10(np.mean(E) / np.mean(En) + 1e-12)                       # all frames
            b = 10 * np.log10(np.maximum(np.mean(E[vad] - En[vad]), 1e-12) / np.mean(En[vad])) if vad.any() else -99
            c = 10 * np.log10(np.maximum(np.mean(E - En), 1e-12) / np.mean(En))          # global power SNR
            rows.append((s, a, b, c))
r = np.array(rows)
for j, name in [(1, "mean E / mean En"), (2, "speech-frame (E-En)/En"), (3, "(mean E - mean En)/En")]:
    cc = np.corrcoef(r[:, 0], r[:, j])[0, 1]
    print(f"{name:26s} corr with true SNR {cc:.3f}   by SNR: " +
          "  ".join(f"{s}dB->{r[r[:,0]==s, j].mean():5.1f}" for s in (0, 5, 10, 15)))
