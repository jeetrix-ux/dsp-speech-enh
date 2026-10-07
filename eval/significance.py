"""Paired Wilcoxon signed-rank tests on per-file metric differences (held-out sentences)."""
import pandas as pd
from scipy.stats import wilcoxon

d = pd.concat([pd.read_csv("results/prelim_eval.csv"), pd.read_csv("results/gated_eval.csv")])
key = ["sent", "noise", "snr"]
w = d.pivot_table(index=key, columns="method", values=["pesq", "stoi"])
for metric in ("pesq", "stoi"):
    for a, b in (("hybrid", "ss"), ("gated", "ss"), ("ss", "noisy")):
        for snr in (0, 5, 10, 15, "all"):
            sub = w if snr == "all" else w.xs(snr, level="snr")
            diff = sub[(metric, a)] - sub[(metric, b)]
            stat, pv = wilcoxon(diff)
            print(f"{metric:4s} {a:6s}-{b:5s} {str(snr):>3s} dB: mean diff {diff.mean():+.4f}  "
                  f"wins {int((diff > 0).sum()):3d}/{len(diff)}  p = {pv:.2g}")
