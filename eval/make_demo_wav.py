"""Long live-demo input for the board: NOIZEUS sentences in steady noise, with noise-only lead-ins.

The NOIZEUS noisy files are ~3 s with almost no noise-only lead, too short to hear the enhancer
settle after a mode switch. This writes one ~50 s, 8 kHz file in two sections:
  1. sp01-sp08 in white noise at 5 dB SNR
  2. the same sentences in low-passed ("car-like") noise at 0 dB SNR
Each section opens with 2 s of noise only and leaves 0.7 s of noise between sentences.

usage: python eval/make_demo_wav.py [out.wav]
"""
import sys
import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter

from io_util import load, clean_path

FS = 8000
rng = np.random.default_rng(1028)


def speech_track(ids, gap_s=0.7, lead_s=2.0):
    parts = [np.zeros(int(lead_s * FS))]
    for k in ids:
        x, fs = load(clean_path(k))
        assert fs == FS
        parts += [x, np.zeros(int(gap_s * FS))]
    return np.concatenate(parts)


def at_snr(s, n, snr_db):
    active = s[np.abs(s) > 1e-4]                       # speech power over active samples only
    g = np.sqrt(np.mean(active ** 2) / (np.mean(n ** 2) * 10 ** (snr_db / 10)))
    return s + g * n


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "results/demo/demo_live_input.wav"
    s = speech_track(range(1, 9))
    white = rng.standard_normal(len(s))
    b, a = butter(2, 400 / (FS / 2))
    car = lfilter(b, a, rng.standard_normal(len(s)))
    y = np.concatenate([at_snr(s, white, 5.0), at_snr(s, car, 0.0)])
    y *= 10 ** (-1 / 20) / np.max(np.abs(y))           # peak -1 dBFS
    import os
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    sf.write(out, y.astype(np.float32), FS, subtype="PCM_16")
    print(f"{out}: {len(y) / FS:.1f} s; white 5 dB 0-{len(s) / FS:.1f} s, car 0 dB after")


if __name__ == "__main__":
    main()
