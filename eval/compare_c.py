"""M1 check: the plain-C model must reproduce model/hybrid.py (fast_dwt=True) sample by sample.
usage: python eval/compare_c.py [--all] [--literal]
  default: babble 5 dB; --all: every noise/SNR; --literal: the SE_LITERAL build against the
  literal Python path (iteration loop, bilateral filter, two DWT pairs)."""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
import numpy as np
from io_util import load, noisy_path, ROOT
from hybrid import enhance, Params

LIT = "--literal" in sys.argv
EXE = os.path.join(ROOT, "c", "host", "se_host_literal.exe" if LIT else "se_host.exe")
TAIL = 512          # the last frames see different zero-padding in the two models
TOL = 1e-4
conds = [(n, s) for n in ("babble", "car", "street") for s in (0, 5, 10, 15)] if "--all" in sys.argv else [("babble", 5)]
p = Params(fast_dwt=False, literal_iter=True) if LIT else Params(fast_dwt=True)
worst = {m: 0.0 for m in ("bypass", "ss", "dwt", "hybrid") + (() if LIT else ("gated",))}
with tempfile.TemporaryDirectory() as td:
    fin, fout = os.path.join(td, "in.f32"), os.path.join(td, "out.f32")
    for noise, snr in conds:
        for k in range(1, 31):
            x, _ = load(noisy_path(noise, snr, k))
            x.astype(np.float32).tofile(fin)
            for m in worst:
                subprocess.run([EXE, m, fin, fout], check=True)
                yc = np.fromfile(fout, dtype=np.float32)
                yp = enhance(x, "noisy" if m == "bypass" else m, p)
                e = float(np.max(np.abs(yc[:-TAIL] - yp[:-TAIL])))
                worst[m] = max(worst[m], e)
for m, e in worst.items():
    print(f"{m:7s} max |C - Python| = {e:.2e}  {'PASS' if e < TOL else 'FAIL'}  (tol {TOL:g})")
