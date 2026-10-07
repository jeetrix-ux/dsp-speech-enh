"""Wider grid over the DWT stage's unstated constants, tuning split only (sp01-05, all
noises/SNRs), so the wavelet stage gets a fair chance before any claim about its value.
Writes results/tune_dwt.csv."""
import sys, os, itertools, csv
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))

GRID = list(itertools.product(["sym10", "sym5"], [0.0, 0.1, 0.25, 0.5], [0.0, 0.1, 0.3], [True, False]))

def run(cfg):
    from io_util import load, clean_path, noisy_path
    from metrics import pesq, stoi
    from hybrid import enhance, Params
    wav, la, lb, va = cfg
    p = Params(fast_dwt=True, wavelet=wav, l1_alpha=la, l2_beta=lb, var_adjust=va)
    P = S = 0.0; n = 0
    for k in range(1, 6):
        for nz in ("babble", "car", "street"):
            for s in (0, 5, 10, 15):
                c = load(clean_path(k))[0]; x = load(noisy_path(nz, s, k))[0]
                y = enhance(x, "hybrid", p); P += pesq(c, y); S += stoi(c, y); n += 1
    return cfg + (P / n, S / n)

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(__file__), "..", "results", "tune_dwt.csv")
    with Pool(6) as pool, open(out, "w", newline="") as f:
        w = csv.writer(f); w.writerow(["wavelet", "l1_alpha", "l2_beta", "var_adjust", "pesq", "stoi"])
        for r in pool.imap_unordered(run, GRID):
            w.writerow(r); f.flush(); print(r, flush=True)
