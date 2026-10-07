"""Objective speech-quality metrics used throughout the project.

PESQ comes from the ITU-T P.862 C code built into tools/pesq/pesq.dll (see tools/pesq/README.md);
STOI from pystoi; segSNR and SDR are computed here so their definitions are explicit.
"""
import ctypes
import os

import numpy as np
from pystoi import stoi as _stoi

_DLL = ctypes.CDLL(os.path.join(os.path.dirname(__file__), "..", "tools", "pesq", "pesq.dll"))
_DLL.pesq_score.restype = ctypes.c_double
_DLL.pesq_score.argtypes = [ctypes.c_long, ctypes.POINTER(ctypes.c_float), ctypes.c_long,
                            ctypes.POINTER(ctypes.c_float), ctypes.c_long, ctypes.c_int]


def _align(ref, deg):
    n = min(len(ref), len(deg))
    return np.asarray(ref[:n], dtype=np.float64), np.asarray(deg[:n], dtype=np.float64)


def pesq(ref, deg, fs=8000):
    """Narrow-band P.862 MOS-LQO. Inputs are float arrays in [-1, 1]."""
    ref, deg = _align(ref, deg)
    peak = max(np.max(np.abs(ref)), np.max(np.abs(deg)), 1e-9)
    r = np.ascontiguousarray(ref / peak, dtype=np.float32)
    d = np.ascontiguousarray(deg / peak, dtype=np.float32)
    fp = ctypes.POINTER(ctypes.c_float)
    v = _DLL.pesq_score(fs, r.ctypes.data_as(fp), len(r), d.ctypes.data_as(fp), len(d), 0)
    if v < 0:
        raise RuntimeError(f"PESQ failed with code {v}")
    return v


def stoi(ref, deg, fs=8000):
    ref, deg = _align(ref, deg)
    return float(_stoi(ref, deg, fs, extended=False))


def seg_snr(ref, deg, fs=8000, frame_ms=32, lo=-10.0, hi=35.0):
    """Segmental SNR in dB, frames clamped to [lo, hi] as in Hu & Loizou (2008)."""
    ref, deg = _align(ref, deg)
    n = int(fs * frame_ms / 1000)
    vals = []
    for i in range(0, len(ref) - n + 1, n // 2):
        s = ref[i:i + n]
        e = s - deg[i:i + n]
        v = 10 * np.log10((np.sum(s ** 2) + 1e-12) / (np.sum(e ** 2) + 1e-12))
        vals.append(min(max(v, lo), hi))
    return float(np.mean(vals))


def sdr(ref, deg):
    """Signal-to-distortion ratio in dB after least-squares gain matching (scale-invariant SDR)."""
    ref, deg = _align(ref, deg)
    a = np.dot(deg, ref) / (np.dot(ref, ref) + 1e-12)
    t = a * ref
    return float(10 * np.log10(np.sum(t ** 2) / (np.sum((deg - t) ** 2) + 1e-12)))


def all_metrics(ref, deg, fs=8000):
    return {"pesq": pesq(ref, deg, fs), "stoi": stoi(ref, deg, fs),
            "segsnr": seg_snr(ref, deg, fs), "sdr": sdr(ref, deg)}
