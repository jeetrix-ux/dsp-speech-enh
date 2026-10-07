# Hybrid SS-DWT speech enhancement on the TMS320C6748

EC1311 DSP Lab mini-project. This is a real-time, frame-by-frame implementation of the hybrid
spectral-subtraction + discrete-wavelet-transform enhancer from Y. Iqbal et al., *IEEE Access* 13
(2025) 39765-39781, doi:10.1109/ACCESS.2025.3546434, on the TI LCDK6748.

The plan and status are in [`docs/PLAN.md`](docs/PLAN.md). The problem-statement brief is
`docs/Hybrid_SS-DWT_Problem_Statement_Brief.pdf`.

## Layout

| Path | What |
|---|---|
| `model/hybrid.py` | Python golden reference: literal equations + streaming form, findings F1-F5 |
| `eval/` | metrics (PESQ via `tools/pesq/pesq.dll`, STOI, segSNR, SI-SDR), tuning, evaluation, C check |
| `c/se.c`, `c/se.h` | portable C model: 128 samples in, 128 out per call; same output as the Python |
| `c/host/` | PC driver (`se_host.exe <bypass|ss|dwt|hybrid> in.f32 out.f32`) |
| `ccs/se_offline/` | CCS project for the board: CIO file in/out, time-stamp-counter profiling |
| `docs/brief/` | brief source (pdf-notes pipeline) and the rendered PDF |
| `refs/` | the anchor paper (CC BY 4.0) |
| `data/noizeus/` | NOIZEUS corpus (downloaded, not committed) |

## Commands

```bash
# reference model: findings check + all methods on one sentence
python eval/quick.py
# held-out evaluation (sp06-sp30 x babble/car/street x 0/5/10/15 dB), about 25 min
python eval/run_eval.py
# build the C model on the PC (zig: pip install ziglang) and check it against Python
python -m ziglang cc -O2 -std=c99 -Wall -Wextra -target x86_64-windows-gnu \
       -o c/host/se_host.exe c/host/main_host.c c/se.c
python eval/compare_c.py          # babble 5 dB, 30 sentences;  --all for every condition
# regenerate the sym10 filter table
python tools/gen_sym10.py
# rebuild the PESQ DLL
python -m ziglang cc -shared -O2 -target x86_64-windows-gnu -Itools/pesq/pesq-0.0.4/pesq \
       -o tools/pesq/pesq.dll tools/pesq/pesq-0.0.4/pesq/{dsp,pesqdsp,pesqmod}.c tools/pesq/pesq_wrap.c
```

### On the board (offline mode)

1. In CCS 12: File > Import > Code Composer Studio > CCS Projects, then select
   `ccs/se_offline/se_offline.projectspec`. The shared C sources are linked, not copied.
2. `python eval/make_input.py babble 5 1` writes `C:/se_data/input.f32` (the folder is `INPUT_DIR` in `main.c`).
3. Build, connect the XDS100v3, load and run. The console prints cycles per hop for each mode,
   and the outputs land in `C:/se_data/out_<mode>.f32`.
4. `python eval/score_board.py` scores them and checks them against the PC C model.

## Data

NOIZEUS (Hu and Loizou, *Speech Communication* 49, 2007): fetch the clean set and the
babble/car/street sets at 0/5/10/15 dB from https://ecs.utdallas.edu/loizou/speech/noizeus/ and
unzip each into `data/noizeus/<name>/`. Sentences sp01-sp05 are the tuning split; sp06-sp30 are
held out.
