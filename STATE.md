# DSP speech-enh - state (updated 2026-11-03, presentation is 4 Nov)
Goal: real-time hybrid SS-DWT speech enhancer on the TMS320C6748 LCDK (EC1311 mini-project). Deadline: ~4 Nov 2026 (paper + demo).
Where: ~/dsp-speech-enh (private github.com/jeetrix-ux/dsp-speech-enh, main pushed), plan: docs/PLAN.md, board guide: docs/BOARD_BRINGUP.md, paper: paper/main.tex
Team: Jeet Milishia 24ECB0B25, Manav Prajapati 24ECB0B34, Vamsi Krishna 24ECB0B62 (roles A/B/C not assigned yet)

## Checklist
- [x] P0 Proposal, brief, deck, Python reference, held-out evaluation (7 Oct)
- [x] P1 C model = Python (2.4e-6, 360 files); codec + LINE OUT verified on board (tone heard)
- [x] P2 Offline board run: board = PC C within 1e-7, all 5 modes; cycle table (15 Oct)
- [x] P3 Live LINE IN -> enhancer -> LINE OUT, all modes real-time (after PLL fix), latency measured (28 Oct)
- [x] P4a Paper: latency subsection + conclusion written, no TBD left (28 Oct)
- [x] P4b Demo built and run 3x clean on the board (eval/demo_live.py, 28 Oct); 3 Nov: keys 1-5 pick one mode, X stop, footer = measured cycles from live_log; runbook docs/DEMO_RUNBOOK.md (CCS GUI + dashboard)
- [x] P4c Author block filled (names + rolls, ECE NIT Warangal, Jeet's email); F2 wording fixed to -1/3 (3 Nov)
- [x] P4e Final presentation deck (17 slides, speaker notes): https://claude.ai/artifact/2Mt4mNuYeepBN6AYc9qVT6 (3 Nov)
- [ ] P4d Demo rehearsal with the team + final paper read-through before ~4 Nov   <- NEXT

## Key facts and numbers
- Anchor: Iqbal et al., IEEE Access 13 (2025) 39765, Sym10 L=2 (not db4/3).
- Board cycles (results/board/): hybrid 64.5k cycles/hop = 0.88 % CPU at 456 MHz; literal equations 427k (6.6x).
- Opt tags on board: opt0 586.4k -> opt1 276.3k -> opt2 184.2k -> opt3 64.0k (9.2x). Tags predate the DWT re-tune (2e-2 diff vs current PC model, expected).
- Held-out (NOIZEUS): SS +0.33 PESQ (p=8e-51); hybrid +0.006 STOI at 0 dB (p=7e-6) but worse at 15 dB; gated (9 dB gate) keeps the 0 dB gain, within 0.005 PESQ of SS.
- Five paper findings F1-F5 = novelty claim C2 (`check_findings`). F4: W=1 complex smoothing scales odd bins by -1/3 (-9.5 dB).
- **Latency (results/board/latency_1028.txt):** 554 samples = 69.25 ms analog-to-analog = codec round trip 42 (5.25 ms) + ping-pong 256 (32 ms) + SE_DELAY 256 (= N-M 128 OLA + 128 look-ahead); same in every mode. Within ITU-T G.114's 150 ms (cited in paper).
- Memory (live build with click test): 92.7 KB of 256 KB L2.
- Live 28 Oct: codec level -20..-29 dBFS rms at 50-70 % laptop volume; 30 s gated soak 62.5 hops/s, 8.00 kHz, restarts only from debugger halts.
- Demo input, PC model (= board): 10 dB white PESQ 1.69 bypass / 2.33 SS / 2.43 hybrid / 2.36 gated; STOI 0.822-0.843. User heard: SS clearly quieter, hybrid/gated barely different, words still hard -> say quality not intelligibility (Loizou & Kim 2011).

## Decisions
- LCDK codec framing: DSP mode, one 32-bit slot (L in 31:16), per Chassaing/Reay L138_LCDK_aic3106_init.c.
- Headset mic on MIC3 parked; demo input = laptop headphone jack -> LINE IN, earphones on LINE OUT.
- Report "is the wavelet stage worth it" (Q3) straight. No algorithm re-tuning for the demo (code freeze, held-out integrity).
- Demo = clean reference first, then bypass/SS/hybrid/gated at 10 dB white (user approved 28 Oct).
- Repo stays private until after grading.

## How to run / gotchas
- **Demo: follow docs/DEMO_RUNBOOK.md.** Short form: (1) build: `sh tools/ccs_build.sh ccs/se_live/se_live.projectspec se_live Debug` -> $TEMP/se_ws_check/se_live/Debug/se_live.out; (2) results/board/live_1028/pre.txt = `la_input = 0`, `la_raw = 0`, `g_mode = 0`; (3) `dss.bat tools/board/live.js <ccxml> <out> results/board/live_1028`; (4) `python eval/demo_live.py`, SPACE.
- **PLL:** without a GEL the CPU runs at 24 MHz and hybrid/gated stall (~10 restarts/s, XUNDRN+ROVRN). ccxml names C6748_LCDK.gel (sets 300 MHz on connect); live.js then calls Core_456MHz_mDDR_150MHz(); `clock` command checks it.
- live.js reads start-up expressions from <dir>/pre.txt (dss.bat breaks on "=" in arguments). Commands via cmd.txt: set/eval/stat/peak/clock/codec/rd/rstlog/quit.
- Latency test: la_raw = 3 (LINE OUT cabled to LINE IN) -> la_lat_loop; la_raw = 4 -> la_lat_dig.
- **Quit live.js (cmd `quit`) before git checkout/merge:** it holds live_log.txt open and Windows blocks the file swap.
- If the board loses power, live.js shows "target is not connected" and `quit` can't run: kill eclipsec and relaunch.
- SS noise estimate = first 6 frames after a mode switch; switching in silence leaves it ~0 and SS does nothing.
- No printf after audio starts (CIO halt jams McASP TX). Debugger halts cause 2-4 watchdog restarts each (harmless).
- CCS device must be `TMS320C67XX.TMS320C6748`; heap/stack in linker options.
- Host C: `python -m ziglang cc`; PESQ via tools/pesq/pesq.dll. Paper: `python eval/make_paper_tables.py` then `tectonic main.tex` in paper/.
- Never report cycle numbers that did not come from the TSC.

## Open questions
- Who is role A (platform), B (C code), C (evaluation + paper)? Paper author block is still `[Member A], [Member B], [Member C]`, `[Department], [Institution]`, `[emails]` (paper/main.tex lines 19-20).
- Optional: W = 0 low-latency variant (-16 ms) - only if time allows; paper states it as "would be".
