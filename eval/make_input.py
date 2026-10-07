"""Write a NOIZEUS sentence as raw float32 for the board's offline mode.
usage: python eval/make_input.py <noise> <snr> <sentence> [outdir=C:/se_data]"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from io_util import load, noisy_path

noise, snr, k = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
out = sys.argv[4] if len(sys.argv) > 4 else "C:/se_data"
os.makedirs(out, exist_ok=True)
x, fs = load(noisy_path(noise, snr, k))
x.astype(np.float32).tofile(os.path.join(out, "input.f32"))
with open(os.path.join(out, "input.txt"), "w") as f:
    f.write(f"{noise} {snr} {k}\n")
print(f"wrote {out}/input.f32: sp{k:02d} {noise} {snr} dB, {len(x)} samples")
