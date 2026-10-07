"""Score the files the board wrote (out_<mode>.f32) against the clean sentence, and check them
against the plain-C model. usage: python eval/score_board.py [dir=C:/se_data]"""
import os, subprocess, sys, tempfile
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from io_util import load, clean_path, noisy_path, ROOT
from metrics import all_metrics

d = sys.argv[1] if len(sys.argv) > 1 else "C:/se_data"
noise, snr, k = open(os.path.join(d, "input.txt")).read().split()
snr, k = int(snr), int(k)
c, fs = load(clean_path(k)); x, _ = load(noisy_path(noise, snr, k))
DELAY = 256                                   # SE_DELAY in c/se.h
exe = os.path.join(ROOT, "c", "host", "se_host.exe")
print(f"sp{k:02d} {noise} {snr} dB")
for m in ("bypass", "ss", "dwt", "hybrid", "gated"):
    f = os.path.join(d, f"out_{m}.f32")
    if not os.path.exists(f):
        print(f"{m:7s} missing"); continue
    y = np.fromfile(f, dtype=np.float32)[DELAY:DELAY + len(x)].astype(np.float64)
    with tempfile.TemporaryDirectory() as td:
        fi, fo = os.path.join(td, "i.f32"), os.path.join(td, "o.f32")
        x.astype(np.float32).tofile(fi); subprocess.run([exe, m, fi, fo], check=True)
        yc = np.fromfile(fo, dtype=np.float32)
    n = min(len(y), len(yc)) - 512
    r = all_metrics(c, y, fs)
    print(f"{m:7s} PESQ {r['pesq']:.3f}  STOI {r['stoi']:.3f}  segSNR {r['segsnr']:6.2f}  "
          f"max|board-PC C| {np.max(np.abs(y[:n] - yc[:n])):.1e}")
