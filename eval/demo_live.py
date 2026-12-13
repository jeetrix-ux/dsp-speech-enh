"""Synced live demo: the laptop plays a test sequence into LINE IN and switches the board's mode.

A clean reference first (board in bypass), then one segment per mode (bypass, SS, hybrid, gated),
each the same sentences in the same noise:
  1.5 s silence | 2 s noise only | sp01-sp03 with 0.7 s of noise between sentences
The board's g_mode is set 0.25 s into the noise-only lead-in, so each mode learns its noise
estimate from noise (se_init takes the first 6 frames as noise; learned in silence, SS does nothing).

The window shows the mode now playing and two spectrograms on one colour scale: the input, and
the same input through the PC reference model of that mode (= board to 1e-7), with a playhead.
Shaded bands are the noise-only stretches: that is where the modes differ most.

Keys: SPACE = whole sequence, 1-5 = one segment (1 clean, 2 bypass, 3 SS, 4 hybrid, 5 gated),
X = stop, Esc = quit. After each segment the board is asked for its counters ("stat") and the
footer shows the measured cycles/hop and CPU load read back from the DSP (live_log.txt).

Needs tools/board/live.js already running (it reads <dir>/cmd.txt).
usage: python eval/demo_live.py [--noise white|car] [--snr 10] [--dir results/board/live_1028]
"""
import re
import argparse
import os
import sys
import threading
import time
import tkinter as tk
import winsound

import numpy as np
import soundfile as sf
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from scipy.signal import butter, lfilter, stft

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "model"))
from io_util import ROOT                       # noqa: E402
from make_demo_wav import speech_track, at_snr  # noqa: E402
from hybrid import enhance                     # noqa: E402

FS = 8000
PRE_S, LEAD_S, GAP_S = 1.5, 2.0, 0.7
SWITCH_AT = 0.25                               # s into the segment's noise-only lead
MODES = [(0, "clean", "CLEAN REFERENCE", "The same sentences with no noise (board in bypass): learn the words"),
         (0, "noisy", "BYPASS", "Unprocessed: exactly what goes into the board"),
         (1, "ss", "SPECTRAL SUBTRACTION", "Noise between sentences drops; faint 'musical' twinkle left"),
         (3, "hybrid", "HYBRID  SS + DWT", "SS, then wavelet denoising of what SS leaves"),
         (4, "gated", "SNR-GATED HYBRID  (ours)", "Wavelet stage runs only while the input SNR is low")]
HOP_BUDGET = 456e6 * 128 / FS                  # cycles per 16 ms hop at 456 MHz = 7,296,000
MODE_NAME = {0: "bypass", 1: "SS", 2: "DWT", 3: "hybrid", 4: "gated"}


def build(noise, snr):
    s = speech_track(range(1, 4), gap_s=GAP_S, lead_s=LEAD_S)
    rng = np.random.default_rng(7)
    n = rng.standard_normal(len(s))
    if noise == "car":
        b, a = butter(2, 400 / (FS / 2))
        n = lfilter(b, a, n)
    x = at_snr(s, n, snr)
    g = 10 ** (-1 / 20) / np.max(np.abs(x))
    x *= g
    quiet = np.abs(s) < 1e-4                    # noise-only samples
    return x, quiet, s * g                      # clean at the same gain as in the noisy mix


def spans(mask):
    """[(t0, t1)] of the True runs longer than 0.3 s."""
    d = np.diff(np.concatenate([[0], mask.astype(int), [0]]))
    on, off = np.where(d == 1)[0], np.where(d == -1)[0]
    return [(a / FS, b / FS) for a, b in zip(on, off) if b - a > 0.3 * FS]


def gap_level_db(x, y, quiet):
    m = quiet.copy()
    m[:int(0.5 * FS)] = False                   # skip the noise-estimate start-up
    return 10 * np.log10(np.mean(y[m] ** 2) / np.mean(x[m] ** 2) + 1e-12)


class Demo:
    def __init__(self, args):
        self.cmd = os.path.join(ROOT, args.dir, "cmd.txt")
        self.log = os.path.join(ROOT, args.dir, "live_log.txt")
        self.busy = False
        self.stop = threading.Event()
        self.x, self.quiet, self.clean = build(args.noise, args.snr)
        self.T = len(self.x) / FS
        self.wav = {}
        for tag, y in (("noisy", self.x), ("clean", self.clean)):
            p = os.path.join(ROOT, "results", "demo", f"demo_seg_{args.noise}{args.snr:g}_{tag}.wav")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            sf.write(p, np.concatenate([np.zeros(int(PRE_S * FS)), y]).astype(np.float32), FS, subtype="PCM_16")
            self.wav[tag] = p
        self.out = {"clean": self.clean}
        for _, meth, _, _ in MODES:
            if meth == "clean":
                continue
            y = enhance(self.x, meth)[:len(self.x)]
            self.out[meth] = np.pad(y, (0, len(self.x) - len(y)))
        self.title = f"{'White' if args.noise == 'white' else 'Car-like'} noise, {args.snr} dB SNR"

        self.root = tk.Tk()
        self.root.title("Hybrid SS-DWT on the C6748: live demo")
        self.root.configure(bg="#111")
        bar = tk.Frame(self.root, bg="#111")
        bar.pack(fill="x", padx=16, pady=(12, 0))
        self.chips = []
        for _, _, name, _ in MODES:
            c = tk.Label(bar, text=name, font=("Segoe UI", 11, "bold"), fg="#777", bg="#222",
                         padx=10, pady=4)
            c.pack(side="left", padx=4)
            self.chips.append(c)
        self.big = tk.Label(self.root, text="", font=("Segoe UI", 34, "bold"), fg="white", bg="#111")
        self.big.pack(anchor="w", padx=16, pady=(10, 0))
        self.sub = tk.Label(self.root, text="", font=("Segoe UI", 14), fg="#bbb", bg="#111")
        self.sub.pack(anchor="w", padx=16)

        self.fig = Figure(figsize=(12, 6.2), dpi=90, facecolor="#111")
        self.ax_in, self.ax_out = self.fig.subplots(2, 1, sharex=True)
        self.fig.subplots_adjust(left=0.06, right=0.99, top=0.94, bottom=0.08, hspace=0.25)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.root)
        self.board = tk.Label(self.root, text="Board: waiting for the first reading",
                              font=("Consolas", 13), fg="#9ccc65", bg="#111")
        self.board.pack(side="bottom", anchor="w", padx=16, pady=(0, 4))
        tk.Label(self.root, text="SPACE all   1 clean   2 bypass   3 SS   4 hybrid   5 gated   X stop   Esc quit",
                 font=("Segoe UI", 11), fg="#777", bg="#111").pack(side="bottom", anchor="w", padx=16)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)
        _, _, Z = stft(self.x, fs=FS, window="hann", nperseg=256, noverlap=192)
        self.ref = 20 * np.log10(np.abs(Z).max())
        self._spec(self.ax_in, self.x, "Input to LINE IN (" + self.title + ")")
        self.heads = [ax.axvline(-1, color="#4fc3f7", lw=2) for ax in (self.ax_in, self.ax_out)]
        self.t0 = None
        self.root.bind("<space>", lambda e: self.start(range(len(MODES))))
        for k in range(len(MODES)):
            self.root.bind(str(k + 1), lambda e, k=k: self.start([k]))
        self.root.bind("x", lambda e: self.stop.set())
        self.root.bind("<Escape>", lambda e: self.root.destroy())
        self.big.config(text="SPACE for the full run, or 1-5 for one mode")
        self.sub.config(text=f"{len(MODES)} segments of {self.T:.0f} s, same input each time. "
                             "Shaded = noise only: watch there.")

    def _spec(self, ax, y, label):
        ax.clear()
        ax.set_facecolor("#111")
        f, t, Z = stft(y, fs=FS, window="hann", nperseg=256, noverlap=192)
        S = 20 * np.log10(np.abs(Z) + 1e-10)
        ax.pcolormesh(t, f / 1000, S, cmap="magma", vmin=self.ref - 70, vmax=self.ref, shading="auto")
        for a, b in spans(self.quiet):
            ax.axvspan(a, b, ymin=0.93, ymax=1.0, color="#4fc3f7", alpha=0.8)
        ax.set_xlim(0, self.T)
        ax.set_ylabel("kHz", color="#bbb")
        ax.tick_params(colors="#bbb")
        ax.set_title(label, color="white", loc="left", fontsize=13)
        if ax is self.ax_out:
            ax.set_xlabel("Time in segment (s)", color="#bbb")

    def start(self, segs):
        if self.busy:
            return
        self.busy = True
        self.stop.clear()
        threading.Thread(target=self.run, args=(list(segs),), daemon=True).start()

    def send(self, line):
        with open(self.cmd, "a") as f:
            f.write(line + "\n")

    def wait_until(self, t):
        """sleep until perf_counter() reaches t; False if X was pressed"""
        return not self.stop.wait(max(0.0, t - time.perf_counter()))

    def run(self, segs):
        for i in segs:
            gm, meth, name, desc = MODES[i]
            if meth in ("clean", "noisy"):
                note = desc
            else:
                note = f"{desc}.   Noise between sentences: {gap_level_db(self.x, self.out[meth], self.quiet):+.1f} dB"
            self.root.after(0, self.show, i, name, note, meth)
            src = "clean" if meth == "clean" else "noisy"
            winsound.PlaySound(self.wav[src], winsound.SND_FILENAME | winsound.SND_ASYNC)
            t_play = time.perf_counter()
            self.t0 = t_play + PRE_S
            if not self.wait_until(t_play + PRE_S + SWITCH_AT):
                break
            self.send(f"set g_mode = {gm}")
            if not self.wait_until(t_play + PRE_S + self.T + 0.2):
                break
            self.t0 = None
            self.send("stat")                      # halts the DSP briefly: only in the silence between segments
            time.sleep(1.0)
            self.root.after(0, self.read_board)
        winsound.PlaySound(None, 0)
        self.t0 = None
        self.busy = False
        self.root.after(0, self.done)
        self.root.after(1200, self.read_board)

    def read_board(self):
        """footer: the last counter line live.js wrote, i.e. numbers measured on the DSP"""
        try:
            with open(self.log, encoding="utf-8", errors="replace") as f:
                line = [l for l in f if "g_cyc_avg=" in l][-1]
        except (OSError, IndexError):
            self.board.config(text="Board: no reading (is live.js running?)")
            return
        v = dict(re.findall(r"(\w+)=(-?[\d.]+)", line))
        cyc, mode = float(v.get("g_cyc_avg", 0)), int(v.get("g_mode", -1))
        self.board.config(text=f"Board (measured, {line[11:19]}): mode {mode} {MODE_NAME.get(mode, '?')}   "
                               f"{cyc / 1e3:.1f}k cycles/hop = {100 * cyc / HOP_BUDGET:.2f} % CPU at 456 MHz   "
                               f"late hops {v.get('g_late', '?')}   hops {v.get('la_hops', '?')}")

    def show(self, i, name, note, meth):
        for k, c in enumerate(self.chips):
            c.config(fg="#111" if k == i else "#777", bg="#4fc3f7" if k == i else "#222")
        self.big.config(text=name)
        self.sub.config(text=note)
        if meth == "clean":
            self._spec(self.ax_in, self.clean, "Input to LINE IN (clean, no noise)")
        else:
            self._spec(self.ax_in, self.x, "Input to LINE IN (" + self.title + ")")
        self.heads[0] = self.ax_in.axvline(-1, color="#4fc3f7", lw=2)
        self._spec(self.ax_out, self.out[meth], "Board output in this mode (PC reference model, = board to 1e-7)")
        self.heads[1] = self.ax_out.axvline(-1, color="#4fc3f7", lw=2)
        self.canvas.draw_idle()
        self.tick()

    def tick(self):
        if self.t0 is None:
            return
        t = time.perf_counter() - self.t0
        for h in self.heads:
            h.set_xdata([t, t])
        self.canvas.draw_idle()
        self.root.after(50, self.tick)

    def done(self):
        for c in self.chips:
            c.config(fg="#777", bg="#222")
        self.big.config(text="Done. SPACE or 1-5 to play again, Esc to quit")
        self.sub.config(text="Board left in the last mode.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--noise", choices=["white", "car"], default="white")
    ap.add_argument("--snr", type=float, default=10)
    ap.add_argument("--dir", default=os.path.join("results", "board", "live_1028"))
    ap.add_argument("--autoplay", action="store_true", help="start the full sequence without a key press")
    args = ap.parse_args()
    d = Demo(args)
    if args.autoplay:
        d.root.after(2000, lambda: d.start(range(len(MODES))))
    d.root.mainloop()


if __name__ == "__main__":
    main()
