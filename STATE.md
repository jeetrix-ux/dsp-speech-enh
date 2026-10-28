# DSP speech-enh - state (updated 2026-10-28)
Goal: real-time hybrid SS-DWT speech enhancer on the TMS320C6748 LCDK (EC1311 mini-project). Deadline: ~4 Nov 2026 (paper + demo).
Where: ~/dsp-speech-enh (private github.com/jeetrix-ux/dsp-speech-enh), plan: docs/PLAN.md, board guide: docs/BOARD_BRINGUP.md, paper: paper/main.tex
Team: Jeet Milishia 24ECB0B25, Manav Prajapati 24ECB0B34, Vamsi Krishna 24ECB0B62 (roles A/B/C not assigned yet)

## Checklist
- [x] P0 Proposal, brief, deck, Python reference, held-out evaluation (7 Oct)
- [x] P1 C model = Python (2.4e-6, 360 files); codec + LINE OUT verified on board (tone heard)
- [x] P2 Offline board run: board = PC C within 1e-7, all 5 modes; cycle table (15 Oct)
- [x] P3 Live LINE IN -> enhancer -> LINE OUT, all modes real-time (after PLL fix), latency measured (28 Oct)
- [ ] P4 Paper TBDs (latency number in, conclusion, author block) + demo rehearsal (29 Oct-4 Nov)   <- NEXT

## Key facts and numbers
- Anchor: Iqbal et al., IEEE Access 13 (2025) 39765, Sym10 L=2 (not db4/3).
- Board cycles (results/board/): hybrid 64.5k cycles/hop = 0.88 % CPU; literal equations 427k (6.6x).
- Opt tags on board: opt0 586.4k -> opt1 276.3k -> opt2 184.2k -> opt3 64.0k (9.2x). Tags predate the DWT re-tune (2e-2 diff vs current PC model, expected).
- Held-out (NOIZEUS): SS +0.33 PESQ (p=8e-51); hybrid +0.006 STOI at 0 dB (p=7e-6) but worse at 15 dB; gated (9 dB gate) keeps the 0 dB gain, within 0.005 PESQ of SS.
- Five paper findings F1-F5 = novelty claim C2 (`check_findings`). F4: W=1 complex smoothing scales odd bins by -1/3 (-9.5 dB).
- 60 s untouched live soak: no stalls, exact 8 kHz.

## Decisions
- LCDK codec framing: DSP mode, one 32-bit slot (L in 31:16), per Chassaing/Reay L138_LCDK_aic3106_init.c.
- Headset mic on MIC3 parked (no signal at 2.0/2.5 V bias, hiss at AVDD); use phone -> LINE IN instead.
- Report "is the wavelet stage worth it" (Q3) straight, whatever the numbers say.
- Repo stays private until after grading.

- 28 Oct live (LINE IN from laptop): codec level -20..-29 dBFS rms at 50-70 % volume; hybrid 64.5k cycles/hop live = offline; 30 s gated soak 62.5 hops/s, 8.00 kHz, restarts only from halts.
- **Latency (results/board/latency_1028.txt):** 554 samples = 69.25 ms analog-to-analog = codec round trip 42 (5.25 ms) + ping-pong 256 (32 ms) + SE_DELAY 256 (32 ms); same in every mode.
- Demo: `python eval/demo_live.py` defaults to 10 dB white with a clean reference first; user approved it 28 Oct. Hybrid/gated sound only slightly better than SS (+0.1 PESQ), intelligibility barely moves (STOI +0.02); say so.
- Model, demo input (white 5 dB, gaps): SS -15.2 dB, hybrid/gated -17.7 dB noise between sentences; car 0 dB: all -15.5 dB.

## How to run / gotchas
- **PLL:** without a GEL the CPU runs at 24 MHz and hybrid/gated stall (~10 restarts/s, XUNDRN+ROVRN). ccxml now names C6748_LCDK.gel; live.js then calls Core_456MHz_mDDR_150MHz(); `clock` command checks it (456.6 MHz measured).
- Live demo: start live.js (start-up exprs in <dir>/pre.txt, e.g. la_input = 0), then `python eval/demo_live.py` (SPACE starts; plays segments from the laptop and switches g_mode in each noise lead-in).
- SS noise estimate = first 6 frames after a mode switch; switching in silence leaves it ~0 and SS does nothing.
- Board scripts: `dss.bat tools/board/live.js <ccxml> <out> <dir>`; commands via cmd.txt (set/eval/stat/peak/codec/rd).
- No printf after audio starts (CIO halt jams McASP TX). Stalls happen only after debugger halts; watchdog + forced INT4 recovers in 2-4 tries.
- CCS device must be `TMS320C67XX.TMS320C6748`; heap/stack in linker options. Headless build: tools/ccs_build.sh.
- Host C: `python -m ziglang cc`; PESQ via tools/pesq/pesq.dll. Paper: `tectonic main.tex`.
- Never report cycle numbers that did not come from the TSC.

## Open questions
- Do we have an aux cable in the lab today? (blocks all of P3)
- Latency method: click in/out on scope, or loopback recording?
- Who is role A/B/C (author block)?
