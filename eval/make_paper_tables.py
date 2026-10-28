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
           "Wilcoxon signed-rank $p$, 75 files per cell}\\label{tab:sig}\\setlength{\\tabcolsep}{4pt}\\footnotesize"
           "\\begin{tabular}{lccccc}\\toprule\n"
           "Variant & SNR & $\\Delta$PESQ & $p$ & $\\Delta$STOI & $p$ \\\\\\midrule\n"
           + "\n".join(rows) + "\n\\bottomrule\\end{tabular}\\end{table}\n")
    open(os.path.join(OUT, "significance.tex"), "w").write(tex)


BOARD = os.path.join(RES, "board")
BUDGET = 456e6 * 0.016                      # cycles per 16 ms hop at 456 MHz
BLOCKS = [("window+FFT", "Window + FFT"), ("VAD+noise+SS", "VAD, noise, subtraction"),
          ("smooth+IFFT", "Smoothing + IFFT"), ("DWT stage", "DWT stage"), ("OLA", "Overlap-add")]


def parse_board(path):
    """se_offline console -> {mode: {"total": median, "max": max, block: median, ...}}"""
    out, mode = {}, None
    for line in open(path):
        m = re.match(r"(\w+)\s+hops=\s*\d+\s+first=\s*\d+\s+median=\s*(\d+)\s+max=\s*(\d+)", line)
        if m:
            mode = m.group(1)
            out[mode] = {"total": int(m.group(2)), "max": int(m.group(3))}
            continue
        m = re.match(r"\s+(.+?)\s+median\s+(\d+) cycles", line)
        if m and mode:
            out[mode][m.group(1)] = int(m.group(2))
    return out


def memory():
    """L2 use of the live program, from the linker map of the build that ran on the board."""
    text = open(os.path.join(BOARD, "se_live.map")).read()
    used = int(re.search(r"^\s+DSPL2RAM\s+\w+\s+\w+\s+(\w+)", text, re.M).group(1), 16)
    sec = {m.group(1): int(m.group(2), 16)
           for m in re.finditer(r"^\.(\w+)\s+0\s+[0-9a-f]+\s+([0-9a-f]+)", text, re.M)}
    data = sum(sec.get(s, 0) for s in ("far", "fardata", "bss", "neardata", "const", "switch", "cinit"))
    kb = lambda b: f"{b / 1024:.1f}"
    return {"MemTotalKB": kb(used), "MemCodeKB": kb(sec["text"]), "MemDataKB": kb(data),
            "MemStackKB": kb(sec["stack"] + sec.get("sysmem", 0))}


def latency():
    """\\Lat* macros from the live click test in results/board/latency_1028.txt (8 kHz frames)."""
    text = open(os.path.join(BOARD, "latency_1028.txt")).read()
    codec = int(re.search(r"peak read from RBUF = (\d+) frames", text).group(1))
    dig = int(re.search(r"^\s+= (\d+) frames = [\d.]+ ms in bypass", text, re.M).group(1))
    ms = lambda n: f"{n / 8:.2f}".rstrip("0").rstrip(".")
    return {"LatCodecFr": str(codec), "LatCodecMs": ms(codec), "LatDigFr": str(dig), "LatDigMs": ms(dig),
            "LatTotalFr": str(codec + dig), "LatTotalMs": ms(codec + dig)}


def cost():
    """Table IV and the \\Cost* macros used in the text, from the board consoles in results/board/."""
    simp = parse_board(os.path.join(BOARD, "offline_opt3_debug.txt"))
    lit = parse_board(os.path.join(BOARD, "offline_literal.txt"))
    k = lambda c: f"{c / 1000:.1f}\\,k"
    rows = [f"{name} & {k(simp['hybrid'][key])} & {k(lit['hybrid'][key])} \\\\" for key, name in BLOCKS]
    rows.append("\\midrule")
    for mode, name in (("ss", "Improved SS only"), ("hybrid", "\\textbf{Hybrid}"),
                       ("gated", "SNR-gated hybrid (ours)")):
        s, l = simp[mode]["total"], lit[mode]["total"]
        rows.append(f"{name}, total & {k(s)} ({100 * s / BUDGET:.2f}\\,\\%) & "
                    f"{k(l)} ({100 * l / BUDGET:.2f}\\,\\%) \\\\")
    tex = ("\\begin{table}[t]\\centering\\caption{Measured cycles per 16\\,ms hop on the C6748 at 456\\,MHz "
           "(median over the 177 hops of one NOIZEUS sentence, time-stamp counter; blocks are for the "
           "hybrid; \\% of the 7.30\\,M-cycle budget)}\\label{tab:cost}\\footnotesize"
           "\\begin{tabular}{lcc}\\toprule\nBlock & Simplified (ours) & Literal \\cite{iqbal2025} \\\\\\midrule\n"
           + "\n".join(rows) + "\n\\bottomrule\\end{tabular}\\end{table}\n")
    open(os.path.join(OUT, "cost.tex"), "w").write(tex)

    hs, hl = simp["hybrid"], lit["hybrid"]
    macros = {
        "CostHybCyc": f"{hs['total']:,}".replace(",", "{,}"),
        "CostHybPct": f"{100 * hs['total'] / BUDGET:.2f}",
        "CostHybMaxPct": f"{100 * hs['max'] / BUDGET:.2f}",
        "CostLitCyc": f"{hl['total']:,}".replace(",", "{,}"),
        "CostLitPct": f"{100 * hl['total'] / BUDGET:.2f}",
        "CostSpeedup": f"{hl['total'] / hs['total']:.1f}",
        "CostDwtSpeedup": f"{hl['DWT stage'] / hs['DWT stage']:.0f}",
        "CostSsSpeedup": f"{hl['VAD+noise+SS'] / hs['VAD+noise+SS']:.1f}",
        "CostGatedPct": f"{100 * simp['gated']['total'] / BUDGET:.2f}",
    }
    macros.update(memory())
    macros.update(latency())
    base = os.path.join(BOARD, OPT_FILES["opt0-baseline"])
    if os.path.exists(base):
        b = parse_board(base)["hybrid"]["total"]
        last = parse_board(os.path.join(BOARD, OPT_FILES["opt3-calls"]))["hybrid"]["total"]
        macros["OptBaseCyc"] = f"{b:,}".replace(",", "{,}")
        macros["OptLastCyc"] = f"{last:,}".replace(",", "{,}")
        macros["OptSpeedup"] = f"{b / last:.1f}"
    open(os.path.join(OUT, "costmacros.tex"), "w").write(
        "% generated by eval/make_paper_tables.py from results/board/; do not edit\n"
        + "".join(f"\\newcommand{{\\{n}}}{{{v}}}\n" for n, v in macros.items()))
    return macros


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


OPT_FILES = {"opt0-baseline": "offline_opt0-baseline.txt", "opt1-dwt": "offline_opt1-dwt.txt",
             "opt2-fft": "offline_opt2-fft.txt", "opt3-calls": "offline_opt3-calls.txt"}


def measured_opt_rows():
    """Board cycles of the hybrid at each optimisation tag (results/board/offline_<tag>.txt)."""
    runs = {}
    for tag, _ in TAGS:
        f = os.path.join(BOARD, OPT_FILES[tag])
        runs[tag] = parse_board(f).get("hybrid") if os.path.exists(f) else None
    if not any(runs.values()):
        return []
    cell = lambda r, key: "?" if r is None or key not in r else f"{r[key] / 1000:.1f}"
    rows = ["\\midrule"]
    for key, name in (("window+FFT", "Window + FFT (board)"), ("VAD+noise+SS", "Subtraction (board)"),
                      ("smooth+IFFT", "Smoothing + IFFT (board)"), ("DWT stage", "DWT stage (board)"), ("total", "\\textbf{Hybrid total (board)}")):
        rows.append(f"{name} & " + " & ".join(cell(runs[t], key) for t, _ in TAGS) + " \\\\")
    return rows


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
    rows += measured_opt_rows()
    tex = ("\\begin{table}[t]\\centering\\caption{Initiation interval (cycles per iteration) of the "
           "inner loops as scheduled by cl6x 8.3.12 at -O3; -- = not software-pipelined; "
           "a/b = two compiled copies of the loop (standalone and inlined). Bottom rows: hybrid cycles "
           "per hop measured on the board at each tagged step (median, k cycles; the tags predate the "
           "re-tuned DWT constants, which do not change the cost)}"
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
