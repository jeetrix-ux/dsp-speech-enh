import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
import numpy as np
from io_util import load, clean_path, noisy_path
from metrics import all_metrics
from hybrid import enhance, check_findings, Params

c, fs = load(clean_path(1)); x, _ = load(noisy_path("babble", 5, 1))
print("findings:", check_findings(x))
for m in ["noisy", "ss_classic", "wt_classic", "ss", "dwt", "hybrid"]:
    t = time.time(); y = enhance(x, m); dt = time.time() - t
    r = all_metrics(c, y, fs)
    print(f"{m:11s} " + " ".join(f"{k}={v:6.3f}" for k, v in r.items()) + f"  ({dt:.2f}s)")
