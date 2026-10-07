# Phase plan and status

Hybrid SS-DWT speech enhancement on the TMS320C6748 (EC1311 mini-project).
Anchor: Iqbal et al., IEEE Access 13 (2025) 39765-39781, doi:10.1109/ACCESS.2025.3546434.
Deadline: about 4 Nov 2026. Team of three: A platform, B algorithm in C, C evaluation + paper.

## Status checklist (updated 7 Oct)

| | Phase | Dates | Exit test | Status |
|---|---|---|---|---|
| P0 | Proposal | 7 Oct | problem statement approved | done; approval pending |
| P1 | C model + board bring-up | 8-14 Oct | **M1**: C = Python within 1e-4; LINE IN -> LINE OUT works | C side done; **board left** |
| P2 | Offline board run + cycles | 15-21 Oct | **M2**: board = PC C model; per-block cycle table | code ready; **board left** |
| P3 | Live codec + all measurements | 22-28 Oct | **M3**: results table full, code frozen | live code written, untested; gated variant done |
| P4 | Paper + demo | 29 Oct-4 Nov | **M4**: paper submitted, demo ready | draft: intro, related work, method, implementation |

**The critical path is now the board.** Every remaining number in the paper is a board measurement.
Follow `docs/BOARD_BRINGUP.md`.

## Done

### P0 (7 Oct)
- [x] Anchor paper read in full; five findings, three verified to machine precision
- [x] Python reference (literal + streaming), PESQ (ITU C code) + STOI harness
- [x] Held-out evaluation on NOIZEUS; brief PDF; slide deck

### P1 / P2 code (7 Oct)
- [x] Plain-C model, five modes (bypass, ss, dwt, hybrid, gated): within 2.4e-6 of Python on all
      360 files (`eval/compare_c.py --all`)
- [x] `SE_LITERAL` build of the published equations: within 3e-7 of the literal Python path
- [x] Per-block TSC profiling (`SE_PROFILE`): window+FFT / SS / smooth+IFFT / DWT / OLA
- [x] Optimisation pass, one tag per step so the board can measure each:
      `opt0-baseline` -> `opt1-dwt` (polyphase DWT, no modulo) -> `opt2-fft` (restrict butterflies)
      -> `opt3-calls` (RSQRSP square roots, quickselect, no divides). Every per-frame loop now
      software-pipelines (`paper/tables/swp.tex`).
- [x] `ccs/se_offline`: CIO file in/out, per-mode and per-block cycles; Debug + Literal configs
- [x] `ccs/se_live`: bare-metal AIC3106 (I2C) + McASP0 interrupt driver, ping-pong hops, live mode switch
- [x] Both projects import and build headless in CCS 12.8.1 (`tools/ccs_build.sh`)

### Evaluation (7 Oct)
- [x] DWT constants re-tuned on sp01-05 (`eval/tune_dwt.py`, pre-declared rule)
- [x] SNR-gated hybrid (`model/hybrid.py` method `gated`, C mode `SE_GATED`)
- [x] Paired Wilcoxon tests (`eval/significance.py`). Held-out result: SS +0.33 PESQ (p = 8e-51);
      hybrid +0.006 STOI at 0 dB (p = 7e-6) but worse at 15 dB; gated keeps the 0 dB gain and stays
      within 0.005 PESQ of SS elsewhere
- [x] Paper draft `paper/main.tex` (builds with `tectonic main.tex`); tables from
      `eval/make_paper_tables.py`

## Next steps, in order

1. **A (now):** `docs/BOARD_BRINGUP.md` sections 1 and 2. Save every console output in `results/board/`.
2. **A:** run the four `opt*` tags and the Literal config on the board -> cycle table.
3. **C:** feed board cycles into `paper/tables/cost.tex` (extend `make_paper_tables.py` to read
   `results/board/*.txt`), write Results/Cost and the Conclusion; add a spectrogram figure
   (`eval/` script, vector PDF).
4. **B:** latency measurement in `se_live` (click in, click out, scope or loopback recording);
   optional W = 0 / N = 128 low-latency variant; Q15 only if ahead.
5. **All:** demo rehearsal: phone -> LINE IN, headphones, switch `g_mode` live.
