# Board bring-up checklist (Member A)

Everything below has been built with CCS 12.8.1 / cl6x 8.3.12 headless, but **nothing has run
on an LCDK yet**. Work through it in order and note each result; each step isolates one thing
that can go wrong.

Hardware: TMDSLCDK6748, XDS100v3 (the lab target config `TMS320C6748.ccxml`), 5 V supply,
a phone or laptop on a 3.5 mm cable into **LINE IN**, headphones on **HP OUT** (or speakers
on LINE OUT).

## 1. Offline mode: proves the board, the emulator, CIO and the cycle counter

1. CCS: File > Import > Code Composer Studio > CCS Projects, then browse to
   `ccs/se_offline/se_offline.projectspec`.
2. Build **Debug**. Then Run > Debug (F11). Run (F8) with **no input file** first.
   - Expected console: a header line, then one `bypass/ss/dwt/hybrid/gated ... cycles` line per
     mode, each followed by five per-block lines, then `done`.
   - **If the load fails** with an L2 error, your GEL configures L2 as cache: edit
     `C6748_se.cmd` and change every `> DSPL2RAM` to `> SHRAM`. Note it next to any number.
3. `python eval/make_input.py babble 5 1` writes `C:/se_data/input.f32` and `input.txt`.
   Run again. Five files `C:/se_data/out_<mode>.f32` appear (CIO is slow: allow ~1 minute).
4. `python eval/score_board.py` must print `max|board-PC C|` **below 1e-4** for every mode.
   That is milestone M2's correctness half. Paste the console text into `results/board/`.
5. Build **Literal** and run again. This gives the literal-equations cycle counts for Table IV.
6. Optional, for the optimisation table: check out each tag (`git checkout opt0-baseline`,
   `opt1-dwt`, `opt2-fft`, `opt3-calls`), rebuild, run, save the console. Return with
   `git checkout main`.

## 2. Live mode: proves the codec path

> **15 Oct board results.** Codec and LINE OUT verified (500 Hz tone with `la_raw = 2`). Default
> input is now the MIC jack (`la_input = 1`); for the demo set **`la_input = 0` (LINE IN) before
> running**. A PC headset mic on the MIC jack gave no usable signal; use phone -> LINE IN.
> `la_init()` no longer prints on success (a CIO printf while audio runs jams the transmitter);
> it prints only `la_init() = -n` on failure. Watch `la_frames` (should rise by 8000/s) and
> `la_restarts` (stall watchdog). `tools/board/live.js` drives all of this headless from DSS.

1. Import `ccs/se_live/se_live.projectspec`, build, load.
2. Before running, in the Expressions window set **`la_raw = 1`**. Run.
   - Console: `se_live: la_init() = 0 ...`. A negative value `-n` means codec register write
     number `n` failed over I2C: check that the board is the LCDK (codec at 0x18 on I2C0).
   - Play speech on the phone: you should hear it in the headphones. **This is the P1 exit test.**
3. Set `la_raw = 0`, `g_mode = 0` (bypass): same sound through the full hop path.
4. `g_mode = 1` (SS), `3` (hybrid), `4` (gated). Play a NOIZEUS noisy file from the laptop
   (`data/noizeus/babble_5dB/5dB/sp01_babble_sn5.wav`) and listen to the musical noise change.
5. Watch `g_cyc_max` (must stay far below 7,296,000), `g_late` (must stay 0) and
   `la_overruns` (must stay 0 after the first second).

## If something fails

| Symptom | Most likely cause | First thing to try |
|---|---|---|
| `la_init() = -1` or `-2` | codec not answering on I2C | check the board, power-cycle; I2C0 pinmux is in `lcdk_audio.c` |
| silence with `la_raw = 1` | McASP serializer or pin direction | confirm AXR13 = TX, AXR14 = RX (StarterWare LCDK example) |
| left/right swapped or half-rate | slot phase | `phase` in `mcasp_isr`: start it at 1 instead of 0 |
| clicks every 16 ms | processing late | read `g_late`, `g_cyc_max`; should not happen at <1 % load |
| noise only, very loud | sign extension or rotation | RFMT/XFMT values in `mcasp_init` |
