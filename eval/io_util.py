import os

import numpy as np
import soundfile as sf

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
NZ = os.path.join(ROOT, "data", "noizeus")


def load(path):
    x, fs = sf.read(path, dtype="float64")
    return x, fs


def clean_path(k):
    return os.path.join(NZ, "clean", "clean", f"sp{k:02d}.wav")


def noisy_path(noise, snr, k):
    """NOIZEUS layout: <noise>_<snr>dB/<snr>dB/sp01_<noise>_sn<snr>.wav"""
    d = os.path.join(NZ, f"{noise}_{snr}dB", f"{snr}dB")
    return os.path.join(d, f"sp{k:02d}_{noise}_sn{snr}.wav")
