"""Fig. 1 of the paper: spectrograms of one held-out sentence -- clean, noisy, improved SS and the
SNR-gated hybrid. The sentence and condition are fixed in advance (first test sentence, sp06, babble
at 5 dB), not picked for looks. Writes paper/fig_spec.pdf.
usage: python eval/make_spectrogram.py [sentence] [noise] [snr]"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.signal import stft

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
from io_util import load, clean_path, noisy_path, ROOT   # noqa: E402
from hybrid import enhance                                # noqa: E402
from metrics import all_metrics                           # noqa: E402

K = int(sys.argv[1]) if len(sys.argv) > 1 else 6
NOISE = sys.argv[2] if len(sys.argv) > 2 else "babble"
SNR = int(sys.argv[3]) if len(sys.argv) > 3 else 5
FLOOR = 70                      # dB shown below each panel's own peak

c, fs = load(clean_path(K))
x, _ = load(noisy_path(NOISE, SNR, K))
panels = [("Clean", c, None), (f"Noisy ({NOISE}, {SNR} dB)", x, "noisy"),
          ("Improved SS", enhance(x, "ss"), "ss"), ("SNR-gated hybrid (ours)", enhance(x, "gated"), "gated")]

plt.rcParams.update({"font.family": "serif", "font.size": 7, "axes.linewidth": 0.5,
                     "xtick.major.width": 0.5, "ytick.major.width": 0.5,
                     "xtick.major.size": 2, "ytick.major.size": 2})
fig, axes = plt.subplots(len(panels), 1, figsize=(3.45, 4.1), sharex=True,
                         gridspec_kw={"hspace": 0.32})
ref = None
for ax, (name, y, method) in zip(axes, panels):
    n = min(len(y), len(c))
    f, t, Z = stft(y[:n], fs=fs, window="hann", nperseg=256, noverlap=192)
    S = 20 * np.log10(np.abs(Z) + 1e-10)
    ref = S.max() if ref is None else ref           # one colour scale for all panels: the clean peak
    im = ax.pcolormesh(t, f / 1000, S, cmap="Greys", vmin=ref - FLOOR, vmax=ref,
                       shading="auto", rasterized=True)
    label = name
    if method:
        m = all_metrics(c[:n], y[:n], fs)
        label += f"   PESQ {m['pesq']:.2f}, STOI {m['stoi']:.3f}"
    ax.set_title(label, fontsize=7, loc="left", pad=2)
    ax.set_ylabel("kHz")
    ax.set_yticks([0, 2, 4])
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
axes[-1].set_xlabel("Time (s)")
cb = fig.colorbar(im, ax=axes, fraction=0.04, pad=0.02, aspect=40)
cb.set_label("dB re clean peak", fontsize=7)
cb.outline.set_linewidth(0.5)
cb.set_ticks([ref - 60, ref - 40, ref - 20, ref])
cb.set_ticklabels(["-60", "-40", "-20", "0"])

out = os.path.join(ROOT, "paper", "fig_spec.pdf")
fig.savefig(out, bbox_inches="tight", dpi=300)

print("wrote", out)
