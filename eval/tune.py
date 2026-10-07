"""Small grid search on the TUNING split (sp01-sp05) only; sp06-sp30 stay held out."""
import sys, os, itertools, json
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
import numpy as np
from io_util import load, clean_path, noisy_path
from metrics import pesq, stoi
from hybrid import enhance, Params

files = [(k, n, s) for k in range(1, 6) for n in ("babble", "car") for s in (0, 10)]
data = [(load(clean_path(k))[0], load(noisy_path(n, s, k))[0]) for k, n, s in files]

def score(method, **kw):
    p = Params(**kw); P = S = 0
    for c, x in data:
        y = enhance(x, method, p); P += pesq(c, y); S += stoi(c, y)
    return P / len(data), S / len(data)

res = {}
for a, e in []:
    res[f"ss a={a} eps={e}"] = score("ss", alpha=a, eps_rel=e); print("ss", a, e, res[f"ss a={a} eps={e}"], flush=True)
best = None


for la, va in itertools.product([0.25, 0.5, 1.0], [True, False]):
    r = score("hybrid", l1_alpha=la, var_adjust=va); print("hyb l1a", la, "var", va, r, flush=True)
for sm in ["complex", "mag"]:
    print("ss smooth", sm, score("ss", smooth_mode=sm), flush=True)
