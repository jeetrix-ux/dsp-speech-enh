"""Assemble notes.html from the numbered parts and fill {{TOKENS}} from results/prelim_eval.csv.
Numbers in the brief come from the CSV at build time, never typed by hand."""
import pathlib

import pandas as pd

HERE = pathlib.Path(__file__).parent
CSV = HERE / ".." / ".." / ".." / "results" / "prelim_eval.csv"
parts = ["00-style.html", "01-cover.html", "05-mathjax.html", "10-problem.html",
         "20-findings.html", "30-system.html", "40-results.html", "50-plan.html",
         "60-refs.html", "99-tail.html"]

d = pd.read_csv(CSV)
ORDER = ["noisy", "ss_classic", "wt_classic", "ss", "dwt", "hybrid"]
NAMES = {"noisy": "Noisy input (no processing)", "ss_classic": "Classical SS (Boll/Berouti) [2, 3]",
         "wt_classic": "Classical wavelet shrinkage [5]", "ss": "Improved SS of [1], streaming",
         "dwt": "DWT-AT of [1] alone, streaming", "hybrid": "Hybrid SS-DWT<sub>AT</sub> of [1], streaming"}
mean = d.groupby("method")[["pesq", "stoi", "segsnr", "sdr"]].mean()
by_snr = d.pivot_table(index="method", columns="snr", values="pesq")
stoi_snr = d.pivot_table(index="method", columns="snr", values="stoi")
tok = {}

# ---- main table -------------------------------------------------------------------------
rows = []
for m in ORDER:
    r = mean.loc[m]
    strong = m in ("ss", "hybrid")
    nm = f"<strong>{NAMES[m]}</strong>" if strong else NAMES[m]
    rows.append(f"<tr><td>{nm}</td><td class='m'>{r.pesq:.2f}</td><td class='m'>{r.stoi:.3f}</td>"
                f"<td class='m'>{r.segsnr:.2f}</td><td class='m'>{r.sdr:.2f}</td></tr>")
tok["TABLE_MAIN"] = (
    "<div class='tw'><table><caption>Held-out NOIZEUS: 25 sentences &times; 3 noises &times; 4 SNRs "
    f"= {d[d.method=='noisy'].shape[0]} files per row, mean of each metric</caption>"
    "<thead><tr><th>Method</th><th class='m'>PESQ</th><th class='m'>STOI</th>"
    "<th class='m'>segSNR dB</th><th class='m'>SI-SDR dB</th></tr></thead><tbody>"
    + "".join(rows) + "</tbody></table></div>")

rows = []
for m in ("noisy", "ss", "hybrid"):
    cells = "".join(f"<td class='m'>{by_snr.loc[m, s]:.2f} / {stoi_snr.loc[m, s]:.3f}</td>" for s in (0, 5, 10, 15))
    rows.append(f"<tr><td>{NAMES[m]}</td>{cells}</tr>")
tok["TABLE_SNR"] = (
    "<div class='tw'><table><caption>PESQ / STOI by input SNR (same files)</caption>"
    "<thead><tr><th>Method</th><th class='m'>0 dB</th><th class='m'>5 dB</th><th class='m'>10 dB</th>"
    "<th class='m'>15 dB</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")

g = lambda m, q: mean.loc[m, q]
tok["SS_PESQ"] = f"{g('ss','pesq'):.2f}"
tok["NOISY_PESQ"] = f"{g('noisy','pesq'):.2f}"
tok["HYB_PESQ"] = f"{g('hybrid','pesq'):.2f}"
tok["SS_GAIN"] = f"{g('ss','pesq') - g('noisy','pesq'):+.2f}"
tok["HYB_MINUS_SS"] = f"{g('hybrid','pesq') - g('ss','pesq'):+.2f}"
tok["HYB_STOI0"] = f"{stoi_snr.loc['hybrid', 0]:.3f}"
tok["SS_STOI0"] = f"{stoi_snr.loc['ss', 0]:.3f}"
tok["NFILES"] = str(len(d))

# ---- PESQ-by-SNR grouped bar chart (inline SVG) -------------------------------------------
W, H = 720, 300
x0, x1, y0, y1 = 64, 700, 250, 30        # plot box (y0 = baseline)
lo, hi = 1.0, 3.0
Y = lambda v: y0 - (v - lo) / (hi - lo) * (y0 - y1)
svg = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Mean PESQ by input SNR for noisy input, '
       'improved spectral subtraction and the hybrid">']
for v in (1.0, 1.5, 2.0, 2.5, 3.0):
    svg.append(f'<path class="gl" d="M{x0} {Y(v):.1f} H{x1}"/>')
    svg.append(f'<text class="lblm" x="{x0-10}" y="{Y(v)+4:.1f}" text-anchor="end">{v:.1f}</text>')
svg.append(f'<path class="ax" d="M{x0} {y0} H{x1}"/>')
svg.append(f'<text class="lblm" x="{x0-10}" y="{y1-14}" text-anchor="end">PESQ</text>')
gw = (x1 - x0) / 4
bw, gap = 34, 2
series = [("noisy", 'fill="none" stroke="var(--muted)" stroke-width="1.4"'),
          ("ss", 'fill="#00899B"'), ("hybrid", 'fill="#C2581C"')]
for gi, snr in enumerate((0, 5, 10, 15)):
    cx = x0 + gw * (gi + 0.5)
    start = cx - (3 * bw + 2 * gap) / 2
    for si, (m, style) in enumerate(series):
        v = by_snr.loc[m, snr]
        bx = start + si * (bw + gap)
        svg.append(f'<rect x="{bx:.1f}" y="{Y(v):.1f}" width="{bw}" height="{y0 - Y(v):.1f}" rx="2" {style}/>')
        svg.append(f'<text class="lblm" x="{bx + bw/2:.1f}" y="{Y(v)-5:.1f}" text-anchor="middle">{v:.2f}</text>')
    svg.append(f'<text class="lbl" x="{cx:.1f}" y="{y0+20}" text-anchor="middle">{snr} dB input</text>')
lx = x0 + 6
for m, style, label in [("noisy", 'fill="none" stroke="var(--muted)" stroke-width="1.4"', "noisy input"),
                        ("ss", 'fill="#00899B"', "improved SS [1]"),
                        ("hybrid", 'fill="#C2581C"', "hybrid SS-DWT [1]")]:
    svg.append(f'<rect x="{lx}" y="{y1-22}" width="12" height="12" rx="2" {style}/>')
    svg.append(f'<text class="lbl" x="{lx+18}" y="{y1-12}">{label}</text>')
    lx += 30 + 8 * len(label)
svg.append("</svg>")
tok["FIG_PESQ"] = "\n".join(svg)

out = "\n".join((HERE / p).read_text(encoding="utf8") for p in parts)
for k, v in tok.items():
    out = out.replace("{{" + k + "}}", v)
left = [s for s in out.split("{{")[1:] if "}}" in s[:30]]
assert not left, f"unfilled tokens: {[s[:20] for s in left]}"
(HERE / "notes.html").write_text(out, encoding="utf8")
print("notes.html", len(out), "bytes")
