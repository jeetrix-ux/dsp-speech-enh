# Phase plan and status

Hybrid SS-DWT speech enhancement on the TMS320C6748 (EC1311 mini-project).
Anchor: Iqbal et al., IEEE Access 13 (2025) 39765-39781, doi:10.1109/ACCESS.2025.3546434.
Deadline: about 4 Nov 2026. Team of three: A platform, B algorithm in C, C evaluation + paper.

## Status checklist

| | Phase | Dates | Exit test | Status |
|---|---|---|---|---|
| P0 | Proposal | 7 Oct | problem statement approved | done, approval pending |
| P1 | Plain-C model + board bring-up | 8-14 Oct | **M1**: C = Python within 1e-4; LINE IN -> LINE OUT pass-through | C model done; bring-up left |
| P2 | CCS offline + cycle profiling | 15-21 Oct | **M2**: board = PC C model; per-block cycle table | project builds; board run left |
| P3 | Live codec + all measurements | 22-28 Oct | **M3**: results table full, code frozen | not started |
| P4 | Paper + demo | 29 Oct-4 Nov | **M4**: paper submitted, demo ready | not started |

## Done on 7 Oct (P0, part of P1/P2)

- [x] Anchor paper read in full: `refs/Iqbal2025_IEEEAccess_HybridDWT_SS.pdf`
- [x] Reference model, literal + streaming: `model/hybrid.py`
- [x] Five findings, three verified numerically (`check_findings`, `eval/quick.py`)
- [x] PESQ (ITU P.862 C code built with zig, `tools/pesq/pesq.dll`) + STOI harness: `eval/metrics.py`
- [x] Tuning on sp01-05 only (`eval/tune.py`); held-out evaluation, 1,800 files: `results/prelim_eval.csv`
- [x] Brief PDF (`docs/brief/`) and slide deck (claude.ai artifact)
- [x] Plain-C model `c/se.c`: matches Python to <= 2.6e-6 in all four modes, all 360 files of the 12 conditions (`eval/compare_c.py --all`)
- [x] Compiles with TI cl6x 8.3.12 for C6748; software-pipelining report read
- [x] CCS project `ccs/se_offline` (projectspec): imports and builds headless with 0 errors
- [x] Board input/scoring scripts: `eval/make_input.py`, `eval/score_board.py`

## Next steps, in order

### P1 (8-14 Oct)
1. **A:** import `ccs/se_offline/se_offline.projectspec` in CCS (File > Import > CCS Projects),
   connect the XDS100v3, load, run. Expected console: four lines of cycle counts.
   First try with no input file (synthetic tone) to prove the board, CIO and TSC work.
2. **A:** `python eval/make_input.py babble 5 1` -> `C:/se_data/input.f32`; run again;
   `python eval/score_board.py` must report `max|board-PC C|` below 1e-4 for all four modes.
3. **A:** LED blink, then AIC3106 + McASP pass-through project (`ccs/se_live`, to write).
4. **B:** per-block profiling hooks in `se.c` (`SE_PROFILE`), then the optimisation pass:
   remove `%` from the DWT inner loop (pre-extended buffer), restructure the FFT butterfly
   (ii = 50 today), DSPLIB `DSPF_sp_fftSPxSP` option, quickselect instead of qsort.
   Each change re-checked with `eval/compare_c.py`.
5. **C:** close the SS gap to the classical baseline on segSNR/SI-SDR (tuning split only);
   SNR-gated hybrid prototype in `model/hybrid.py`; start paper introduction + related work.

### P2 (15-21 Oct)
6. Literal-vs-simplified cycle comparison (port the literal iteration, bilateral and second
   DWT pair behind `#ifdef SE_LITERAL`), per-block cycle table, map-file memory numbers.

### P3 (22-28 Oct)
7. Live mode: McASP interrupt, ping-pong buffers, mode switch (DIP switch or a variable),
   latency measured with a click. Board outputs for every configuration scored on the PC.
8. SNR-gated hybrid on the board. Q15 only if ahead.

### P4 (29 Oct-4 Nov)
9. Six-page IEEE paper; every figure from a script under `eval/`. Demo rehearsal.
