"""Generate paper/tables/*.tex from the results CSVs and from cl6x's software-pipelining reports.
No number in the paper's tables is typed by hand. usage: python eval/make_paper_tables.py"""
import os
import re
import subprocess
import tempfile

import pandas as pd
from scipy.stats import wilcoxon

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RES = os.path.join(ROOT, "results")
OUT = os.path.join(ROOT, "paper", "tables")
CG = r"C:/ti/ccs1281/ccs/tools/compiler/ti-cgt-c6000_8.3.12"
os.makedirs(OUT, exist_ok=True)

NAMES = {"noisy": "Noisy input", "ss_classic": "Classical SS \\cite{boll1979,berouti1979}",
         "wt_classic": "Wavelet shrinkage \\cite{donoho1995}", "ss": "Improved SS \\cite{iqbal2025}",
         "dwt": "DWT stage \\cite{iqbal2025} alone", "hybrid": "Hybrid SS--DWT \\cite{iqbal2025}",
         "gated": "SNR-gated hybrid (ours)"}


def load_results():
    d = pd.read_csv(os.path.join(RES, "prelim_eval.csv"))
    # the wavelet configurations were re-run after tuning the DWT constants (v2_*.csv)
    v2 = [os.path.join(RES, f"v2_{m}.csv") for m in ("dwt", "hybrid", "gated")]
    if all(os.path.exists(f) for f in v2):
        d = d[~d.method.isin(["dwt", "hybrid"])]
        d = pd.concat([d] + [pd.read_csv(f) for f in v2])
    return d


def quality(d):
    order = [m for m in NAMES if m in set(d.method)]
    g = d.groupby("method")[["pesq", "stoi", "segsnr", "sdr"]].mean().loc[order]
    p0 = d[d.snr == 0].groupby("method")["stoi"].mean()
    p15 = d[d.snr == 15].groupby("method")["pesq"].mean()
    best = {c: g[c].max() for c in g.columns}
    rows = []
    for m in order:
        r = g.loc[m]
        cell = lambda c, f: ("\\textbf{%s}" % (f % r[c])) if abs(r[c] - best[c]) < 1e-9 else f % r[c]
        rows.append(f"{NAMES[m]} & {cell('pesq','%.2f')} & {cell('stoi','%.3f')} & "
                    f"{cell('segsnr','%.2f')} & {cell('sdr','%.2f')} & {p0[m]:.3f} & {p15[m]:.2f} \\\\")
    n = int((d.method == "noisy").sum())
    tex = ("\\begin{table}[t]\\centering\\caption{Held-out quality, NOIZEUS sp06--sp30, %d files per row}"
           "\\label{tab:quality}\\setlength{\\tabcolsep}{3pt}\\footnotesize"
           "\\begin{tabular}{lcccccc}\\toprule\n"
           "Method & PESQ & STOI & segSNR & SI-SDR & STOI & PESQ \\\\\n"
           " & & & dB & dB & 0\\,dB & 15\\,dB \\\\\\midrule\n" % n
           + "\n".join(rows) + "\n\\bottomrule\\end{tabular}\\end{table}\n")
    open(os.path.join(OUT, "quality.tex"), "w").write(tex)


def significance(d):
    w = d.pivot_table(index=["sent", "noise", "snr"], columns="method", values=["pesq", "stoi"])
    rows = []
    for a in ("hybrid", "gated"):
        if ("pesq", a) not in w.columns:
            continue
        for snr in (0, 5, 10, 15):
            sub = w.xs(snr, level="snr")
            cells = []
            for metric in ("pesq", "stoi"):
                diff = sub[(metric, a)] - sub[(metric, "ss")]
                pv = wilcoxon(diff).pvalue
                cells.append(f"{diff.mean():+.3f} & {pv:.1g}")
            rows.append(f"{NAMES[a].split(' \\cite')[0]} & {snr} & " + " & ".join(cells) + " \\\\")
    tex = ("\\begin{table}[t]\\centering\\caption{Paired difference against improved SS alone, "
           "Wilcoxon signed-rank $p$, 75 files per cell}\\label{tab:sig}\\footnotesize"
           "\\begin{tabular}{lccccc}\\toprule\n"
           "Variant & SNR & $\\Delta$PESQ & $p$ & $\\Delta$STOI & $p$ \\\\\\midrule\n"
           + "\n".join(rows) + "\n\\bottomrule\\end{tabular}\\end{table}\n")
    open(os.path.join(OUT, "significance.tex"), "w").write(tex)


def cost():
    rows = ["Window + FFT", "VAD, noise, subtraction", "Smoothing + IFFT", "DWT stage", "Overlap-add",
            "\\textbf{Total per 16\\,ms hop}"]
    body = "\n".join(f"{r} & \\tbd{{}} & \\tbd{{}} \\\\" for r in rows)
    tex = ("\\begin{table}[t]\\centering\\caption{Measured cycles per hop on the C6748 "
           "(median of all hops, time-stamp counter)}\\label{tab:cost}\\footnotesize"
           "\\begin{tabular}{lcc}\\toprule\nBlock & Simplified & Literal \\cite{iqbal2025} \\\\\\midrule\n"
           + body + "\n\\bottomrule\\end{tabular}\\end{table}\n")
    open(os.path.join(OUT, "cost.tex"), "w").write(tex)


# --- compiler software-pipelining table ----------------------------------------------------
LOOPS = [("FFT butterfly", r"xr = .*(re\[i \+ k \+ half\]|br\[)"),
         ("IFFT scaling", r"\*= sc"),
         ("Noise update", r"noise_lambda \* s->noise|lam \* nz"),
         ("Spectral magnitude", r"mag\[k\] = (sqrtf|se_sqrt)"),
         ("DWT analysis", r"wav_lo\[j\] \* x\[idx\]|lor\[i\] \* v\[i\]"),
         ("DWT synthesis", r"x\[idx\] \+= wav_lo|lo_ph\[0\]\[t\] \* ae"),
         ("Threshold / shrink", r"soft\(D\[i\]")]
TAGS = [("opt0-baseline", "baseline"), ("opt1-dwt", "+DWT"), ("opt2-fft", "+FFT"), ("opt3-calls", "+calls")]


LOOP_KW = re.compile(r"\b(for|while)\s*\(")


def _extent(lines, i):
    """(source text, last line index) of the for/while loop whose header starts on line i."""
    text = "\n".join(lines[i:i + 40])
    j = LOOP_KW.search(text).start()
    k = text.index("(", j); depth = 0
    for k in range(k, len(text)):                      # skip the (...) header
        depth += text[k] == "("; depth -= text[k] == ")"
        if depth == 0:
            break
    rest = text[k + 1:]
    lead = len(rest) - len(rest.lstrip())
    rest = rest.lstrip()
    if rest.startswith("{"):
        depth = 0
        for e, ch in enumerate(rest):
            depth += ch == "{"; depth -= ch == "}"
            if depth == 0:
                body = text[:k + 1 + lead + e + 1]
                return body, i + body.count("\n")
    body = text[:k + 1 + lead] + rest.split(";")[0] + ";"
    return body, i + body.count("\n")


def loop_body(lines, line):
    """Innermost for/while loop that contains 1-based `line`: (header line, source text), or
    (0, "") when `line` is inside no loop (e.g. an inlined helper)."""
    i = line - 1
    while i >= 0:
        if LOOP_KW.search(lines[i]):
            body, last = _extent(lines, i)
            if last >= line - 1:
                return i + 1, body
        i -= 1
    return 0, ""


def swp_for(src, workdir):
    open(os.path.join(workdir, "se.c"), "w", newline="\n").write(src)
    subprocess.run([os.path.join(CG, "bin", "cl6x"), "-mv6740", "--abi=eabi", "-O3", "--c99", "-k",
                    f"--obj_directory={workdir}", f"--asm_directory={workdir}",
                    f"-I{CG}/include", f"-I{os.path.join(ROOT, 'c')}", "-c", os.path.join(workdir, "se.c")],
                   check=True, capture_output=True)
    asm = open(os.path.join(workdir, "se.asm")).read()
    lines = src.splitlines()
    blocks = []
    for m in re.finditer(r"SOFTWARE PIPELINE INFORMATION(.*?)\n;\*-{10,}", asm, re.S):
        blk = m.group(1)
        ln = re.search(r"Loop source line\s*:\s*(\d+)", blk)
        if ln:
            start, body = loop_body(lines, int(ln.group(1)))
        else:
            # disqualified loops carry no source line: use the first line marker after the block
            # that lies inside a loop (earlier markers can point into an inlined helper)
            start, body = 0, ""
            for nxt in re.findall(r'\.dwpsn\s+file "[^"]+",line (\d+)', asm[m.end():m.end() + 4000])[:8]:
                start, body = loop_body(lines, int(nxt))
                if body:
                    break
        ii = re.findall(r"ii = (\d+)\s+Schedule found", blk)   # last attempt = the schedule used
        blocks.append((start, body, int(ii[-1]) if ii else None))
    found = {}
    for name, pat in LOOPS:
        hits = [(len(b), s, r) for s, b, r in blocks if b and re.search(pat, b)]
        if hits:
            inner = min(h[0] for h in hits)            # innermost matching loop ...
            iis = [r for n, _, r in hits if n == inner]   # ... and every compiled copy of it
            found[name] = sorted(set(iis), key=lambda v: (v is None, -(v or 0)))
    return found


def swp_table():
    cols = {}
    with tempfile.TemporaryDirectory() as td:
        for tag, label in TAGS:
            src = subprocess.run(["git", "-C", ROOT, "show", f"{tag}:c/se.c"], check=True,
                                 capture_output=True, text=True).stdout
            cols[label] = swp_for(src, td)
    rows = []
    for name, _ in LOOPS:
        cells = []
        for _, label in TAGS:
            v = cols[label].get(name)
            cells.append("?" if v is None else "/".join("--" if x is None else str(x) for x in v))
        rows.append(f"{name} & " + " & ".join(cells) + " \\\\")
    tex = ("\\begin{table}[t]\\centering\\caption{Initiation interval (cycles per iteration) of the "
           "inner loops as scheduled by cl6x 8.3.12 at -O3; -- = not software-pipelined; "
           "a/b = two compiled copies of the loop (standalone and inlined)}"
           "\\label{tab:swp}\\footnotesize\\begin{tabular}{lcccc}\\toprule\n"
           "Loop & " + " & ".join(l for _, l in TAGS) + " \\\\\\midrule\n"
           + "\n".join(rows) + "\n\\bottomrule\\end{tabular}\\end{table}\n")
    open(os.path.join(OUT, "swp.tex"), "w").write(tex)
    return cols


if __name__ == "__main__":
    d = load_results()
    quality(d)
    significance(d)
    cost()
    print(swp_table())
    print("wrote", sorted(os.listdir(OUT)))
