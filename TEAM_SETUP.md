# Running this project on your own PC

For Manav and Vamsi. Everything is in this folder: code, the NOIZEUS data, results, the paper, the
demo audio, and the git history (with the `opt*` tags). Windows only, because the PESQ library
(`tools/pesq/pesq.dll`) and CCS paths are Windows builds.

Presentation notes are in `docs/presentation/`:
- the 6-page study guide
- the 2-page simple explainer
- the 4-page Q&A

Final deck (slides): https://claude.ai/artifact/2Mt4mNuYeepBN6AYc9qVT6

## 1. Unzip

Unzip anywhere **without spaces in the path**, for example `C:\dsp-speech-enh`. Below, `<repo>`
means that folder.

## 2. Install

1. **Python 3.11 or newer** (tick "Add to PATH"). In a terminal, in `<repo>`:
   `pip install -r requirements.txt`
2. **Code Composer Studio 12.8.1**, installed at the default `C:\ti\ccs1281`. Include C6000 support
   during setup. The board's target config and the build scripts expect this exact path.
3. **Git for Windows** (gives Git Bash, used by `tools/ccs_build.sh`). Optional if you build from
   the CCS GUI.

## 3. Check the PC side works (no board needed)

```
python eval/quick.py
```
It runs the findings check and every method on one sentence, and prints PESQ/STOI.
`python eval/run_eval.py` repeats the full held-out evaluation (about 25 min).

## 4. Run on the board

Follow `docs/DEMO_RUNBOOK.md`. It uses Jeet's paths; replace them like this:

| In the runbook | On your PC |
|---|---|
| `C:\Users\jeetm\dsp-speech-enh` | `<repo>` |
| `C:\Users\jeetm\workspace_v12` | any CCS workspace folder |
| `$env:TEMP\se_ws_check\se_live\Debug\se_live.out` | the same (made by `tools/ccs_build.sh`), or `<workspace>\se_live\Debug\se_live.out` if you built in the CCS GUI |

Short form:
1. Board power + USB. Laptop headphone jack -> aux cable -> **LINE IN**; earphones on **LINE OUT**.
2. CCS: File > Import > CCS Projects > `<repo>\ccs\se_live`. Build Debug. Debug (F11).
3. Scripts > Frequency Settings > **Core_456MHz_mDDR_150MHz**. Without this the CPU runs slow and
   hybrid/gated stutter.
4. In Expressions set `la_input = 0`, `la_raw = 0`, `g_mode = 0`, then Resume (F8).
5. Play `demo\present_noisy_white10dB.wav` (noise all the way through, good for looping) or
   `results\demo\demo_seg_white10_noisy.wav`. Change `g_mode` (0 bypass, 1 SS, 2 DWT, 3 hybrid,
   4 gated) by Suspend, edit, Resume, **while noise is playing**.
6. Dashboard instead of CCS: Terminate CCS first, then runbook section B (`live.js` + `python
   eval/demo_live.py`).

## 5. Please don't

- Don't make the repo public or upload it anywhere until after grading.
- If you commit, use your own git name and email (`git config user.name/user.email`).
