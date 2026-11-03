# Demo runbook (presentation, 4 Nov 2026)

Two ways to run the live board. **Only one can own the XDS100 at a time**: before switching from A
to B, click Terminate (red square) in CCS, or close CCS.

- **A. CCS GUI**: you set `g_mode` by hand in the Expressions window. Use it to show the code,
  the build and the variables.
- **B. Dashboard**: `live.js` (DSS, no GUI) owns the board and `eval/demo_live.py` drives it from
  the keyboard, showing spectrograms and the measured cycles. Use it for the listening test.

## 0. Hardware (both ways)

1. Plug in the LCDK 5 V supply and the USB cable (XDS100v3) to the laptop.
2. Laptop headphone jack -> male-male aux -> board **LINE IN**. Earphones -> board **LINE OUT**.
3. Laptop volume 50-70 % (that gave -20..-29 dBFS at the codec on 28 Oct).

## A. CCS GUI, step by step

1. Open CCS 12.8.1 with any workspace (e.g. `C:\Users\jeetm\workspace_v12`).
2. If `se_live` is not already in Project Explorer: File > Import > Code Composer Studio >
   CCS Projects > Browse > `C:\Users\jeetm\dsp-speech-enh\ccs\se_live` > tick `se_live` > Finish.
3. Right-click `se_live` > Build Configurations > Set Active > **Debug**. Then Project > Build
   Project. The console must end with `Finished building target: "se_live.out"`.
4. Check the target config: `se_live/targetConfigs/TMS320C6748.ccxml` must be **Active/Default**
   (right-click > Set as Active Target Configuration). It names `C6748_LCDK.gel`, which sets up
   the PLL when it connects.
5. Run > **Debug** (F11). CCS connects, runs the GEL (300 MHz) and loads `se_live.out`. It stops
   at `main`.
6. **Set 456 MHz:** Scripts menu > Frequency Settings > **Core_456MHz_mDDR_150MHz**. Skip this
   and the CPU stays slow: at 24 MHz hybrid/gated stall, and the budget figures assume 456 MHz.
7. View > Expressions. Add these expressions and set the first three **before you press Run**:

   | Expression | Set to | Why |
   |---|---|---|
   | `la_input` | **0** | LINE IN (the default 1 is the MIC jack, which gives silence) |
   | `la_raw` | **0** | full enhancer path (1 = raw copy, skips processing) |
   | `g_mode` | **0** | start in bypass |
   | `la_frames` | watch | must rise by about 8000 per second |
   | `la_restarts` | watch | stall watchdog; +2-4 per debugger halt is normal |
   | `g_cyc_avg` | watch | cycles per hop; /7,296,000 = CPU load (hybrid ~64.5k = 0.88 %) |
   | `g_late` | watch | must stay 0 |

8. Run > Resume (F8). Play `results\demo\demo_seg_white10_noisy.wav` on the laptop (loop it).
   You should hear it in the earphones.
9. **To switch modes:** Run > Suspend (Alt+F8), double-click the value of `g_mode`, type the new
   value, Enter, Resume (F8). The values are 0 bypass, 1 SS, 2 DWT only, 3 hybrid, 4 SNR-gated.
   The halt causes a short click (watchdog restart), which is harmless.
   **Switch while noise is playing.** SS estimates the noise from the first 6 frames after a
   switch; if those frames are silence, SS does nothing.
10. Done: Run > Terminate (Ctrl+F2). The board keeps the last program until power-off.

## B. Dashboard (you at the keyboard)

1. If CCS is connected, Terminate it first (or close CCS).
2. Build once, headless (Git Bash, in the repo), or reuse the `.out` from step A3:
   `sh tools/ccs_build.sh ccs/se_live/se_live.projectspec se_live Debug`
   -> `%TEMP%\se_ws_check\se_live\Debug\se_live.out`
3. Check `results\board\live_1028\pre.txt` holds `la_input = 0`, `la_raw = 0`, `g_mode = 0`.
   Delete any leftover `results\board\live_1028\cmd.txt` (live.js would replay its old commands).
4. Terminal 1 (PowerShell, in the repo):
   ```
   & C:\ti\ccs1281\ccs\ccs_base\scripting\bin\dss.bat C:\Users\jeetm\dsp-speech-enh\tools\board\live.js C:\Users\jeetm\dsp-speech-enh\ccs\se_live\targetConfigs\TMS320C6748.ccxml $env:TEMP\se_ws_check\se_live\Debug\se_live.out C:\Users\jeetm\dsp-speech-enh\results\board\live_1028
   ```
   Wait until it prints `connected`, `PLL set by GEL: 456 MHz core`, `loaded ... running` and a
   counter line with `la_frames` rising. Leave this window open.
5. Terminal 2: `python eval/demo_live.py`. The window opens after a few seconds (it runs the PC
   model first).
6. Keys: **SPACE** plays the whole sequence (clean, bypass, SS, hybrid, gated). **1-5** plays one
   segment: 1 clean, 2 bypass, 3 SS, 4 hybrid, 5 gated. **X** stops, **Esc** quits.
   Each segment sets the board mode 0.25 s into the noise-only lead-in, so the noise estimate
   is always learned from noise. Watch the shaded (noise-only) bands.
   The green footer line is read back from the DSP after each segment: mode, cycles per hop and
   % CPU. Those are measured numbers, not the PC model.
   Other options: `--noise car`, `--snr 5`.
7. Finish: Esc, then in PowerShell `Set-Content results\board\live_1028\cmd.txt quit`
   (not `echo quit >`, which in PowerShell 5.1 writes UTF-16 that live.js can't read).
   live.js disconnects and leaves the board running.

## If it goes wrong

| Symptom | Fix |
|---|---|
| live.js: "target is not connected" | board lost power or CCS still owns the probe: Terminate CCS / kill `eclipsec`, power-cycle, rerun |
| silence | `la_input` not 0, laptop output not the headphone jack, or volume at 0 |
| hybrid/gated stutter, `la_restarts` climbing every second | PLL not at 456 MHz (step A6), or type `clock` into cmd.txt to check |
| SS sounds the same as bypass | you switched modes in silence: switch again while noise plays |
| git checkout fails "file in use" | live.js still running: `quit` it first |
| Footer says "no reading" | live.js is not running, or `--dir` points elsewhere |

## What to say while it plays

- SS: noise between sentences drops clearly; the faint twinkle left is musical noise.
- Hybrid / gated: barely different from SS by ear. That is the honest Q3 result (+0.006 STOI
  at 0 dB, worse at 15 dB). The gate keeps the low-SNR gain and switches the wavelet stage off
  when it would hurt.
- The words are still hard to follow: this is **quality** (PESQ 1.69 -> 2.33/2.43), not
  intelligibility (Loizou & Kim 2011).
- Cost: hybrid 64.5k cycles/hop = 0.88 % CPU. Latency 69.25 ms analog to analog, under the
  150 ms in ITU-T G.114.
