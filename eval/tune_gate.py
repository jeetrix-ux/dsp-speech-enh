"""Tune the SNR gate on the tuning split only (sp01-05, every noise and SNR)."""
import sys, os, itertools
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
from io_util import load, clean_path, noisy_path
from metrics import pesq, stoi
from hybrid import enhance, Params

files = [(k, n, s) for k in range(1, 6) for n in ("babble", "car", "street") for s in (0, 5, 10, 15)]
data = [(load(clean_path(k))[0], load(noisy_path(n, s, k))[0]) for k, n, s in files]

def score(method, **kw):
    p = Params(fast_dwt=True, **kw); P = S = 0.0; by = {}
    for (k, n, s), (c, x) in zip(files, data):
        y = enhance(x, method, p); q = pesq(c, y); P += q; S += stoi(c, y)
        by.setdefault(s, []).append(q)
    per = " ".join(f"{s}:{sum(v)/len(v):.3f}" for s, v in sorted(by.items()))
    return f"PESQ {P/len(data):.3f} STOI {S/len(data):.4f} | PESQ by SNR {per}"

print("ss     ", score("ss"), flush=True)
print("hybrid ", score("hybrid"), flush=True)
for mode, th in [("long", 3.0), ("long", 6.0), ("long", 9.0), ("long", 12.0)]:
    print(f"gated {mode:5s} {th:4.1f} dB", score("gated", gate_mode=mode, gate_db=th), flush=True)
