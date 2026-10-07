"""Held-out evaluation: sp06-sp30 x {babble, car, street} x {0,5,10,15} dB x every method.
Writes results/prelim_eval.csv (one row per file and method)."""
import sys, os, csv
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
from io_util import load, clean_path, noisy_path, ROOT
from metrics import all_metrics
from hybrid import enhance

METHODS = ["noisy", "ss_classic", "wt_classic", "ss", "dwt", "hybrid"]
os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
out = os.path.join(ROOT, "results", "prelim_eval.csv")
with open(out, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["sent", "noise", "snr", "method", "pesq", "stoi", "segsnr", "sdr"])
    for noise in ("babble", "car", "street"):
        for snr in (0, 5, 10, 15):
            for k in range(6, 31):
                c, fs = load(clean_path(k)); x, _ = load(noisy_path(noise, snr, k))
                for m in METHODS:
                    r = all_metrics(c, enhance(x, m), fs)
                    w.writerow([k, noise, snr, m] + [f"{r[q]:.4f}" for q in ("pesq", "stoi", "segsnr", "sdr")])
            f.flush(); print(noise, snr, "done", flush=True)
