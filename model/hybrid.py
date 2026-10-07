"""Frame-based (streaming) reference model of the hybrid SS-DWT enhancer of Iqbal et al.,
IEEE Access 13 (2025) 39765-39781, doi:10.1109/ACCESS.2025.3546434  -- "[1]" below.

Everything runs frame by frame, in the order and with the state the C6748 implementation
will have, so this file is the golden reference for the plain-C model in ../c/.

Equation numbers refer to [1]. Where [1] leaves a parameter unspecified or describes an
offline (whole-signal) operation, the streaming choice made here is marked DEVIATION.
Where an equation of [1], implemented literally, turns out to be algebraically redundant,
the literal form is kept behind a flag and the redundancy is marked FINDING; check_findings()
verifies each one numerically.
"""
from dataclasses import dataclass

import numpy as np
import pywt


@dataclass
class Params:
    fs: int = 8000
    N: int = 256                 # frame length (32 ms at 8 kHz)
    M: int = 128                 # hop, 50 % overlap
    # --- improved spectral subtraction, Sec. III-B of [1] ---
    vad_kappa: float = 3.0       # DEVIATION: Eth = kappa * noise energy (eq. 21 uses a fixed Eth)
    noise_lambda: float = 0.9    # DEVIATION: recursive form of the non-speech average, eq. (22)
    init_frames: int = 6         # frames assumed noise-only at start (NOIZEUS has ~150 ms lead-in)
    minwin_sub: int = 12         # DEVIATION: eq. (23) as a sliding-window minimum,
    minwin_n: int = 4            #   4 sub-windows x 12 frames = 0.77 s (Martin 2001)
    alpha: float = 2.0           # subtraction factor, eq. (24)  (value not given in [1])
    eps_rel: float = 0.05        # floor eps of eq. (24) as a fraction of the noise estimate
    iters: int = 2               # iterations of eqs. (26)-(29)
    gamma: float = 1.2           # alpha growth per iteration, eq. (26)
    smooth_W: int = 1            # eq. (30) half-width, in frames (adds W*M samples of latency)
    smooth_mode: str = "mag"     # "complex" = eq. (30) literally; "mag" = smooth |X|, keep phase
    literal_iter: bool = True    # False = closed form of eqs. (26)-(29), see FINDING 1
    # --- DWT stage, Sec. III-A of [1] ---
    wavelet: str = "sym10"       # best wavelet in [1], Tables 1-2
    level: int = 2               # L = 2 in [1]
    l1_alpha: float = 0.10       # alpha of eq. (4)   (not given in [1]; eval/tune_dwt.py)
    l2_beta: float = 0.3         # beta of eq. (4)    (not given in [1]; eval/tune_dwt.py)
    var_adjust: bool = True      # eq. (7)
    bilateral: bool = True       # eq. (12) on the approximation band
    bil_radius: int = 2
    bil_sigma_s: float = 1.0
    bil_sigma_r: float = 2.0     # range sigma, in units of the level-1 noise sigma
    residual_fusion: bool = True  # eqs. (14)-(17)
    fast_dwt: bool = False       # True = coefficient-domain closed form, see FINDING 3
    # --- SNR-gated hybrid (our extension, not in [1]) ---
    gate_mode: str = "long"      # "frame": per-frame a-posteriori SNR; "long": smoothed SNR
    gate_db: float = 9.0         # DWT stage only below this estimated SNR (tuned on sp01-05)
    gate_lambda: float = 0.99    # smoothing of the long-term powers (time constant ~1.6 s)


def _window(N):
    # sqrt of a periodic Hann: analysis * synthesis = Hann, which sums to 1 at 50 % overlap
    return np.sqrt(0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N))


# ---------------------------------------------------------------------------------------
# Spectral subtraction, one frame at a time
# ---------------------------------------------------------------------------------------
class SpectralSubtractor:
    def __init__(self, p: Params):
        self.p = p
        K = p.N // 2 + 1
        self.noise = np.zeros(K)          # N-hat(f), eq. (22)
        self.sub_min = np.full(K, np.inf)  # minimum within the current sub-window
        self.store = []                    # minima of the completed sub-windows
        self.count = 0
        self.frame_no = 0

    def noise_floor(self):
        """N-hat_min(f), eq. (23) over a sliding window."""
        m = self.sub_min.copy()
        for s in self.store:
            m = np.minimum(m, s)
        return np.where(np.isfinite(m), m, self.noise)

    def update_noise(self, mag):
        p = self.p
        E = np.sum(mag ** 2)                                   # eq. (20)
        self.last_E = E
        self.last_En = np.sum(self.noise ** 2)
        self.last_snr_db = 10 * np.log10((E + 1e-20) / (self.last_En + 1e-20))
        if self.frame_no < p.init_frames:
            w = 1.0 / (self.frame_no + 1)                      # plain average to start
            self.noise = (1 - w) * self.noise + w * mag
            speech = False
        else:
            Eth = p.vad_kappa * np.sum(self.noise ** 2)
            speech = E > Eth                                   # eq. (21)
            if not speech:                                     # eq. (22), recursive form
                self.noise = p.noise_lambda * self.noise + (1 - p.noise_lambda) * mag
        self.frame_no += 1
        # sliding-window minimum of N-hat, eq. (23)
        self.sub_min = np.minimum(self.sub_min, self.noise)
        self.count += 1
        if self.count == p.minwin_sub:
            self.store.append(self.sub_min)
            if len(self.store) > p.minwin_n - 1:
                self.store.pop(0)
            self.sub_min = np.full_like(self.noise, np.inf)
            self.count = 0
        return speech

    def subtract(self, X):
        """Eqs. (24)-(29) for one frame. Returns the complex spectrum X_final."""
        p = self.p
        mag, ph = np.abs(X), np.angle(X)
        speech = self.update_noise(mag)
        Nmin = self.noise_floor()
        eps = p.eps_rel * Nmin
        pre = np.maximum(mag - p.alpha * Nmin, eps)            # eq. (24)
        Xr = pre * np.exp(1j * ph)                             # eq. (25)
        if p.literal_iter:
            a = p.alpha
            for _ in range(p.iters):
                a *= p.gamma                                   # eq. (26)
                R = X - Xr                                     # eq. (27)
                Rref = np.maximum(np.abs(R) - a * Nmin, eps)   # eq. (28)
                Xr = Xr + Rref * np.exp(1j * ph)               # eq. (29), refined residual
        else:                                                  # takes the noisy phase
            # FINDING 1: |R| = |X| - |pre| <= alpha*Nmin < alpha_t*Nmin, so eq. (28) always
            # returns eps and every iteration just adds eps. Closed form:
            Xr = (pre + p.iters * eps) * np.exp(1j * ph)
        return Xr, speech


def smooth_frames(F, W, mode):
    """Eq. (30) across frames. F is (frames, bins), complex."""
    if W == 0:
        return F
    out = np.empty_like(F)
    T = F.shape[0]
    for i in range(T):
        lo, hi = max(0, i - W), min(T, i + W + 1)
        if mode == "complex":                       # literal eq. (30)
            out[i] = F[lo:hi].mean(axis=0)
        else:                                       # magnitude only, phase of frame i
            out[i] = np.abs(F[lo:hi]).mean(axis=0) * np.exp(1j * np.angle(F[i]))
    return out


# ---------------------------------------------------------------------------------------
# DWT stage, one frame at a time
# ---------------------------------------------------------------------------------------
def _soft(x, t):
    # FINDING 2: for real DWT coefficients the "phase" of eqs. (8)-(11) is 0 or pi, so
    # m-hat * exp(i*phase) is exactly sign(x) * max(|x| - t, 0): ordinary soft thresholding.
    return np.sign(x) * np.maximum(np.abs(x) - t, 0.0)


def _bilateral(a, radius, sig_s, sig_r):
    """Eq. (12): 1-D bilateral filter on the approximation coefficients (periodic edges)."""
    n = len(a)
    out = np.empty(n)
    offs = np.arange(-radius, radius + 1)
    ws = np.exp(-offs ** 2 / (2 * sig_s ** 2))
    for i in range(n):
        nb = a[(i + offs) % n]
        w = ws * np.exp(-(nb - a[i]) ** 2 / (2 * sig_r ** 2 + 1e-30))
        out[i] = np.sum(w * nb) / np.sum(w)
    return out


def dwt_denoise_frame(y, p: Params):
    """DWT-AT of [1] (eqs. 1, 4-7, 10-17) on one time-domain frame."""
    N = len(y)
    c = pywt.wavedec(y, p.wavelet, level=p.level, mode="periodization")
    A, Ds = c[0], c[1:]                         # Ds[0] = D_L ... Ds[-1] = D_1
    if p.fast_dwt and p.residual_fusion:
        # FINDING 3, closed form: the DWT is linear and (periodized) orthogonal, so the
        # residual branch lives in the coefficient domain: A passes unchanged, and each
        # detail band becomes D-hat + soft(D - D-hat, tau). One DWT/IDWT pair, no bilateral.
        out = [A]
        for D in Ds:
            tau = np.median(np.abs(D)) / 0.6745 * np.sqrt(2 * np.log(N))
            Db = np.sign(D) * np.maximum(np.abs(D) - p.l1_alpha * tau, 0) / (1 + p.l2_beta)
            Dh = _soft(Db, tau * np.sqrt(np.var(D)) if p.var_adjust else tau)
            out.append(Dh + _soft(D - Dh, tau))
        return pywt.waverec(out, p.wavelet, mode="periodization")
    sig1 = np.median(np.abs(Ds[-1])) / 0.6745   # level-1 noise sigma
    newD, Tlev = [], []
    for D in Ds:
        sig = np.median(np.abs(D)) / 0.6745                       # eq. (6)
        tau = sig * np.sqrt(2 * np.log(N))                        # eq. (5)
        Db = np.sign(D) * np.maximum(np.abs(D) - p.l1_alpha * tau, 0) / (1 + p.l2_beta)  # eq. (4)
        T = tau * np.sqrt(np.var(D)) if p.var_adjust else tau     # eq. (7)
        newD.append(_soft(Db, T))                                 # eqs. (8)-(11)
        Tlev.append(tau)
    Ah = _bilateral(A, p.bil_radius, p.bil_sigma_s, p.bil_sigma_r * sig1) if p.bilateral else A
    xd = pywt.waverec([Ah] + newD, p.wavelet, mode="periodization")   # eq. (13)
    if not p.residual_fusion:
        return xd
    R = y - xd                                                         # eq. (14)
    cr = pywt.wavedec(R, p.wavelet, level=p.level, mode="periodization")
    cr = [cr[0]] + [_soft(D, t) for D, t in zip(cr[1:], Tlev)]         # eqs. (15)-(16)
    # FINDING 3: eq. (16) keeps the residual's approximation band as is, so the A-band of
    # s = xd + Rref equals A exactly and the bilateral filter of eq. (12) cancels out.
    return xd + pywt.waverec(cr, p.wavelet, mode="periodization")      # eq. (17)


def wavelet_universal_frame(y, p: Params):
    """Baseline: classical VisuShrink soft thresholding (Donoho 1995), same wavelet/level."""
    c = pywt.wavedec(y, p.wavelet, level=p.level, mode="periodization")
    sig = np.median(np.abs(c[-1])) / 0.6745
    t = sig * np.sqrt(2 * np.log(len(y)))
    return pywt.waverec([c[0]] + [_soft(D, t) for D in c[1:]], p.wavelet, mode="periodization")


# ---------------------------------------------------------------------------------------
# Whole pipeline
# ---------------------------------------------------------------------------------------
def enhance(x, method="hybrid", p: Params = None):
    """method: noisy | ss_classic | wt_classic | ss | dwt | hybrid | gated"""
    p = p or Params()
    if method == "noisy":
        return x.copy()
    N, M = p.N, p.M
    win = _window(N)
    xp = np.concatenate([np.zeros(M), x, np.zeros(N)])
    T = (len(xp) - N) // M + 1
    frames = np.stack([xp[i * M:i * M + N] * win for i in range(T)])
    spec = np.fft.rfft(frames, axis=1)

    use_dwt = None
    if method in ("ss", "hybrid", "gated"):
        ss = SpectralSubtractor(p)
        out, g = [], []
        lE = lN = None
        for i in range(T):
            out.append(ss.subtract(spec[i])[0])
            if method == "gated":
                # The DWT stage helps at low input SNR and hurts at high SNR (brief, Section 7),
                # so run it only while the estimated input SNR is low. "long": running global
                # power SNR (mean E - mean En) / mean En, which tracks the true SNR with
                # correlation 0.97 on the tuning split (eval/snr_estimator_check.py).
                if p.gate_mode == "frame":
                    g.append(ss.last_snr_db < p.gate_db)
                else:
                    a = p.gate_lambda
                    lE = ss.last_E if lE is None else a * lE + (1 - a) * ss.last_E
                    lN = ss.last_En if lN is None else a * lN + (1 - a) * ss.last_En
                    est = 10 * np.log10(max(lE - lN, 1e-20) / (lN + 1e-20))
                    g.append(est < p.gate_db)
        spec = smooth_frames(np.stack(out), p.smooth_W, p.smooth_mode)
        if method == "gated":
            use_dwt = np.array(g)
    elif method == "ss_classic":
        # Boll/Berouti power subtraction, fixed noise from the first frames
        P = np.abs(spec) ** 2
        Pn = P[:p.init_frames].mean(axis=0)
        G = np.sqrt(np.maximum(1 - 4.0 * Pn / (P + 1e-20), 0.01))
        spec = spec * G

    tframes = np.fft.irfft(spec, n=N, axis=1)
    if method in ("dwt", "hybrid"):
        tframes = np.stack([dwt_denoise_frame(f, p) for f in tframes])
    elif method == "gated":
        tframes = np.stack([dwt_denoise_frame(f, p) if u else f for f, u in zip(tframes, use_dwt)])
    elif method == "wt_classic":
        tframes = np.stack([wavelet_universal_frame(f, p) for f in tframes])

    y = np.zeros(len(xp))
    for i in range(T):
        y[i * M:i * M + N] += tframes[i] * win
    return y[M:M + len(x)]


def check_findings(x, p: Params = None):
    """Numerically confirm FINDINGS 1 and 3 on a real signal. Returns max abs differences."""
    p = p or Params()
    lit = enhance(x, "ss", Params(**{**p.__dict__, "literal_iter": True}))
    cf = enhance(x, "ss", Params(**{**p.__dict__, "literal_iter": False}))
    with_bil = enhance(x, "dwt", Params(**{**p.__dict__, "bilateral": True}))
    no_bil = enhance(x, "dwt", Params(**{**p.__dict__, "bilateral": False}))
    return {"finding1_iter_closed_form": float(np.max(np.abs(lit - cf))),
            "finding3_bilateral_cancels": float(np.max(np.abs(with_bil - no_bil)))}
