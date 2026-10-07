/* se.c -- streaming hybrid SS-DWT speech enhancer. See se.h. */
#include <float.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

#include "se.h"
#include "sym10.h"

#define PI_F 3.14159265358979f

/* Per-block cycle counts of the last se_process() call (SE_PROFILE builds on the C6748 only). */
#if defined(SE_PROFILE) && defined(_TMS320C6X)
#include <c6x.h>
unsigned int se_prof[SE_NPROF];
static unsigned int prof_t;
#define PROF_START()  (prof_t = TSCL)
#define PROF_MARK(b)  do { unsigned int t_ = TSCL; se_prof[b] = t_ - prof_t; prof_t = t_; } while (0)
#else
unsigned int se_prof[SE_NPROF];
#define PROF_START()  ((void)0)
#define PROF_MARK(b)  ((void)0)
#endif

/* Square roots in the per-bin loops. On the C674x, RSQRSP gives 1/sqrt(x) to 8 bits and two
 * Newton steps take it to full single precision, with no call, so those loops pipeline. */
#ifdef _TMS320C6X
static inline float se_rsqrt(float x)
{
    float r = _rsqrsp(x);
    r = r * (1.5f - 0.5f * x * r * r);
    r = r * (1.5f - 0.5f * x * r * r);
    return r;
}
static inline float se_sqrt(float x) { return x > 0.0f ? x * se_rsqrt(x) : 0.0f; }
#else
static inline float se_rsqrt(float x) { return 1.0f / sqrtf(x); }
static inline float se_sqrt(float x) { return sqrtf(x); }
#endif

static float win[SE_N];
static float thr_k;                     /* sqrt(2 ln N) / 0.6745, eqs. (5)-(6) */                 /* sqrt periodic Hann                    */
static float tw_c[SE_N / 2], tw_s[SE_N / 2], tw_sn[SE_N / 2];
static short swap_a[SE_N / 2], swap_b[SE_N / 2];
static int   n_swaps;
static int   tables_ready = 0;
static void make_wavelet_tables(void);

static void make_tables(void)
{
    int n;
    for (n = 0; n < SE_N; n++)
        win[n] = sqrtf(0.5f - 0.5f * cosf(2.0f * PI_F * (float)n / (float)SE_N));
    for (n = 0; n < SE_N / 2; n++) {
        tw_c[n] = cosf(2.0f * PI_F * (float)n / (float)SE_N);
        tw_s[n] = sinf(2.0f * PI_F * (float)n / (float)SE_N);
        tw_sn[n] = -tw_s[n];
    }
    for (n = 0; n < SE_N; n++) {             /* bit-reversal swap list */
        int r = 0, b, v = n;
        for (b = 1; b < SE_N; b <<= 1) { r = (r << 1) | (v & 1); v >>= 1; }
        if (n < r) { swap_a[n_swaps] = (short)n; swap_b[n_swaps] = (short)r; n_swaps++; }
    }
    thr_k = sqrtf(2.0f * logf((float)SE_N)) / 0.6745f;
    make_wavelet_tables();
    tables_ready = 1;
}

void se_default_params(se_params *p)
{
    /* the same values as model/hybrid.py Params() */
    p->vad_kappa = 3.0f;  p->noise_lambda = 0.9f; p->init_frames = 6;
    p->alpha = 2.0f;      p->eps_rel = 0.05f;     p->iters = 2;  p->gamma = 1.2f;
    p->l1_alpha = 0.10f;  p->l2_beta = 0.3f;      p->var_adjust = 1;
    p->gate_db = 9.0f;    p->gate_lambda = 0.99f;
}

void se_init(se_state *s, se_mode mode, const se_params *p)
{
    int k;
    if (!tables_ready) make_tables();
    memset(s, 0, sizeof *s);
    s->p = *p;
    s->mode = mode;
    s->gate_lin = powf(10.0f, p->gate_db / 10.0f);
    for (k = 0; k < SE_K; k++) s->sub_min[k] = FLT_MAX;
}

/* ------------------------------------------------------------------------------------- */
/* radix-2 complex FFT, n = SE_N only (twiddles are tabulated for it)                     */
/* ------------------------------------------------------------------------------------- */
/* Radix-2 DIT. Each butterfly loop walks one array with two restrict pointers (top, bottom)
 * at linear indices, so cl6x sees no loop-carried memory dependence: short stages run the
 * loop over groups (stride len), long stages over butterflies (stride 1). */
static void bfly_groups(float *restrict tr, float *restrict ti, float *restrict br,
                        float *restrict bi, int ngroups, int len, float wr, float wi)
{
    int g;
    for (g = 0; g < ngroups; g++) {
        int o = g * len;
        float xr = br[o] * wr - bi[o] * wi, xi = br[o] * wi + bi[o] * wr;
        br[o] = tr[o] - xr; bi[o] = ti[o] - xi;
        tr[o] += xr;        ti[o] += xi;
    }
}

static void bfly_run(float *restrict tr, float *restrict ti, float *restrict br,
                     float *restrict bi, int half, int step,
                     const float *restrict wc, const float *restrict ws)
{
    int k;
    for (k = 0; k < half; k++) {
        float wr = wc[k * step], wi = ws[k * step];
        float xr = br[k] * wr - bi[k] * wi, xi = br[k] * wi + bi[k] * wr;
        br[k] = tr[k] - xr; bi[k] = ti[k] - xi;
        tr[k] += xr;        ti[k] += xi;
    }
}

void se_fft(float *restrict re, float *restrict im, int n, int inverse)
{
    const float *ws = inverse ? tw_s : tw_sn;     /* forward uses -sin */
    int i, k, len, half, step;
    for (i = 0; i < n_swaps; i++) {               /* tabulated bit reversal */
        int a = swap_a[i], b = swap_b[i];
        float t = re[a]; re[a] = re[b]; re[b] = t;
        t = im[a]; im[a] = im[b]; im[b] = t;
    }
    for (len = 2; len <= n; len <<= 1) {
        half = len >> 1;
        step = n / len;
        if (half < 16) {
            for (k = 0; k < half; k++)
                bfly_groups(re + k, im + k, re + k + half, im + k + half,
                            n / len, len, tw_c[k * step], ws[k * step]);
        } else {
            for (i = 0; i < n; i += len)
                bfly_run(re + i, im + i, re + i + half, im + i + half, half, step, tw_c, ws);
        }
    }
    if (inverse) {
        const float sc = 1.0f / (float)n;
        for (i = 0; i < n; i++) re[i] *= sc;
        for (i = 0; i < n; i++) im[i] *= sc;
    }
}

/* ------------------------------------------------------------------------------------- */
/* improved spectral subtraction, eqs. (20)-(29), one frame                               */
/* ------------------------------------------------------------------------------------- */
static void ss_frame(se_state *s, const float *re, const float *im, const float *restrict mag,
                     float *restrict out_mag)
{
    const se_params *p = &s->p;
    float *restrict nz = s->noise;
    float E = 0.0f, En = 0.0f;
    int k, j;

    for (k = 0; k < SE_K; k++) E += mag[k] * mag[k];                  /* eq. (20) */
    for (k = 0; k < SE_K; k++) En += nz[k] * nz[k];
    if (s->mode == SE_GATED) {
        /* running global power SNR (mean E - mean En) / mean En, before the noise update,
           exactly as model/hybrid.py; compared in the linear domain (no log10 per frame) */
        if (s->frame_no == 0) { s->gate_E = E; s->gate_N = En; }
        else {
            s->gate_E = p->gate_lambda * s->gate_E + (1.0f - p->gate_lambda) * E;
            s->gate_N = p->gate_lambda * s->gate_N + (1.0f - p->gate_lambda) * En;
        }
        {
            float num = s->gate_E - s->gate_N;
            if (num < 1e-20f) num = 1e-20f;
            s->gate[2] = num < s->gate_lin * (s->gate_N + 1e-20f);
        }
    }
    if (s->frame_no < p->init_frames) {
        float w = 1.0f / (float)(s->frame_no + 1);
        for (k = 0; k < SE_K; k++) nz[k] = (1.0f - w) * nz[k] + w * mag[k];
    } else {
        const float lam = p->noise_lambda;
        if (!(E > p->vad_kappa * En))                                  /* eq. (21) */
            for (k = 0; k < SE_K; k++)                                 /* eq. (22) */
                nz[k] = lam * nz[k] + (1.0f - lam) * mag[k];
    }
    s->frame_no++;

    /* sliding-window minimum of N-hat, eq. (23) */
    for (k = 0; k < SE_K; k++)
        if (s->noise[k] < s->sub_min[k]) s->sub_min[k] = s->noise[k];
    if (++s->sub_count == SE_SUBWIN) {
        if (s->n_store == SE_NSUB - 1) {
            for (j = 0; j < SE_NSUB - 2; j++) memcpy(s->store[j], s->store[j + 1], sizeof s->store[0]);
            s->n_store--;
        }
        memcpy(s->store[s->n_store++], s->sub_min, sizeof s->sub_min);
        for (k = 0; k < SE_K; k++) s->sub_min[k] = FLT_MAX;
        s->sub_count = 0;
    }

    for (k = 0; k < SE_K; k++) {
        float nmin = s->sub_min[k], eps, pre;
        for (j = 0; j < s->n_store; j++) if (s->store[j][k] < nmin) nmin = s->store[j][k];
        if (nmin >= FLT_MAX) nmin = s->noise[k];
        eps = p->eps_rel * nmin;
        pre = mag[k] - p->alpha * nmin;                                /* eq. (24) */
        if (pre < eps) pre = eps;
#ifdef SE_LITERAL
        {   /* eqs. (25)-(29) exactly as published: complex residual, K iterations */
            float ur = 1.0f, ui = 0.0f, xr, xi, a = p->alpha;
            int it;
            if (mag[k] > 0.0f) { ur = re[k] / mag[k]; ui = im[k] / mag[k]; }
            xr = pre * ur; xi = pre * ui;                              /* eq. (25) */
            for (it = 0; it < p->iters; it++) {
                float rr, ri, rm;
                a *= p->gamma;                                         /* eq. (26) */
                rr = re[k] - xr; ri = im[k] - xi;                      /* eq. (27) */
                rm = se_sqrt(rr * rr + ri * ri) - a * nmin;            /* eq. (28) */
                if (rm < eps) rm = eps;
                xr += rm * ur; xi += rm * ui;                          /* eq. (29) */
            }
            out_mag[k] = se_sqrt(xr * xr + xi * xi);
        }
#else
        (void)re; (void)im;
        /* eqs. (26)-(29) in closed form: each iteration adds exactly eps (Finding 1) */
        out_mag[k] = pre + (float)p->iters * eps;
#endif
    }
}

/* ------------------------------------------------------------------------------------- */
/* periodized sym10 DWT; synthesis is the transpose of analysis (orthogonal wavelet)       */
/* ------------------------------------------------------------------------------------- */
/* Polyphase form with periodically extended buffers: no modulo in any inner loop.
 * Analysis:  a[k] = sum_j lo[j] x[(2k + L/2 - j) mod n] = sum_i lor[i] xe[2k + i],
 *            lor[i] = lo[L-1-i], xe[v] = x[(v - (L/2-1)) mod n].
 * Synthesis (transpose): x[2q+p] = sum_t lo[2t+p] ae[q+p+t] + hi[2t+p] de[q+p+t],
 *            ae[v] = a[(v - L/4) mod h]. Needs L divisible by 4 (sym10: L = 20). */
#if WAV_LEN % 4 != 0
#error "polyphase DWT assumes WAV_LEN divisible by 4"
#endif
#define XOFF (WAV_LEN / 2 - 1)
#define AOFF (WAV_LEN / 4)

static float lor[WAV_LEN], hir[WAV_LEN];
static float lo_ph[2][WAV_LEN / 2], hi_ph[2][WAV_LEN / 2];

static void make_wavelet_tables(void)
{
    int i;
    for (i = 0; i < WAV_LEN; i++) {
        lor[i] = wav_lo[WAV_LEN - 1 - i];
        hir[i] = wav_hi[WAV_LEN - 1 - i];
        lo_ph[i & 1][i >> 1] = wav_lo[i];
        hi_ph[i & 1][i >> 1] = wav_hi[i];
    }
}

static void dwt_level(const float *restrict x, int n, float *restrict a, float *restrict d)
{
    float xe[SE_N + WAV_LEN];
    int k, i, h = n / 2;
    memcpy(xe, x + n - XOFF, XOFF * sizeof(float));
    memcpy(xe + XOFF, x, (size_t)n * sizeof(float));
    memcpy(xe + XOFF + n, x, (WAV_LEN - 2 - XOFF) * sizeof(float));
    for (k = 0; k < h; k++) {
        const float *restrict v = xe + 2 * k;
        float sa = 0.0f, sd = 0.0f;
        for (i = 0; i < WAV_LEN; i++) { sa += lor[i] * v[i]; sd += hir[i] * v[i]; }
        a[k] = sa; d[k] = sd;
    }
}

static void idwt_level(const float *restrict a, const float *restrict d, int n, float *restrict x)
{
    float ae[SE_N / 2 + WAV_LEN / 2], de[SE_N / 2 + WAV_LEN / 2];
    int q, t, h = n / 2;
    memcpy(ae, a + h - AOFF, AOFF * sizeof(float));
    memcpy(ae + AOFF, a, (size_t)h * sizeof(float));
    memcpy(ae + AOFF + h, a, AOFF * sizeof(float));
    memcpy(de, d + h - AOFF, AOFF * sizeof(float));
    memcpy(de + AOFF, d, (size_t)h * sizeof(float));
    memcpy(de + AOFF + h, d, AOFF * sizeof(float));
    for (q = 0; q < h; q++) {
        float se = 0.0f, so = 0.0f;
        for (t = 0; t < WAV_LEN / 2; t++) {
            se += lo_ph[0][t] * ae[q + t]     + hi_ph[0][t] * de[q + t];
            so += lo_ph[1][t] * ae[q + 1 + t] + hi_ph[1][t] * de[q + 1 + t];
        }
        x[2 * q] = se; x[2 * q + 1] = so;
    }
}

/* k-th smallest of t[0..n-1] (Hoare selection, partially reorders t) */
static float select_kth(float *t, int n, int k)
{
    int lo = 0, hi = n - 1;
    while (lo < hi) {
        float piv = t[(lo + hi) >> 1];
        int i = lo, j = hi;
        while (i <= j) {
            while (t[i] < piv) i++;
            while (t[j] > piv) j--;
            if (i <= j) { float x = t[i]; t[i] = t[j]; t[j] = x; i++; j--; }
        }
        if (k <= j) hi = j; else if (k >= i) lo = i; else break;
    }
    return t[k];
}

static float median_abs(const float *restrict d, int n)
{
    float t[SE_N / 2], m1, m2;
    int i;
    for (i = 0; i < n; i++) t[i] = fabsf(d[i]);
    m1 = select_kth(t, n, n / 2);
    if (n & 1) return m1;
    /* numpy convention for even n: mean of the two middle values; the lower one is the
       largest element left of position n/2 after the selection */
    m2 = t[0];
    for (i = 1; i < n / 2; i++) if (t[i] > m2) m2 = t[i];
    return 0.5f * (m1 + m2);
}

static float soft(float x, float t)
{
    float m = fabsf(x) - t;
    if (m <= 0.0f) return 0.0f;
    return x > 0.0f ? m : -m;
}

#ifndef SE_LITERAL
/* DWT-AT of [1] in the coefficient-domain closed form (Findings 2 and 3). */
static void shrink_band(float *restrict D, int m, const se_params *p)
{
    float tau = median_abs(D, m) * thr_k;                                       /* eqs. (5)-(6) */
    float T = tau, mean = 0.0f, var = 0.0f;
    const float inv_l2 = 1.0f / (1.0f + p->l2_beta), l1t = p->l1_alpha * tau;
    int i;
    if (p->var_adjust) {                                                         /* eq. (7) */
        for (i = 0; i < m; i++) mean += D[i];
        mean /= (float)m;
        for (i = 0; i < m; i++) var += (D[i] - mean) * (D[i] - mean);
        T = tau * sqrtf(var / (float)m);
    }
    for (i = 0; i < m; i++) {
        float Db = soft(D[i], l1t) * inv_l2;                                      /* eq. (4)  */
        float Dh = soft(Db, T);                                                   /* eq. (10) */
        D[i] = Dh + soft(D[i] - Dh, tau);                                         /* eqs. (14)-(17) */
    }
}
#endif

#ifdef SE_LITERAL
/* eqs. (8)-(11) as published: magnitude, phase via atan2, soft threshold, back to cartesian */
static float soft_phase(float x, float t)
{
    float m = fabsf(x) - t, ph = atan2f(0.0f, x);
    if (m < 0.0f) m = 0.0f;
    return m * cosf(ph);
}

/* eq. (12): 1-D bilateral filter, radius 2, periodic edges (same constants as model/hybrid.py) */
static void bilateral(float *a, int n, float sig_r)
{
    float out[SE_N / 4], den = 2.0f * sig_r * sig_r + 1e-30f;
    int i, o;
    for (i = 0; i < n; i++) {
        float num = 0.0f, wsum = 0.0f;
        for (o = -2; o <= 2; o++) {
            float v = a[(i + o + n) % n], dv = v - a[i];
            float w = expf(-(float)(o * o) / 2.0f) * expf(-dv * dv / den);
            num += w * v; wsum += w;
        }
        out[i] = num / wsum;
    }
    memcpy(a, out, (size_t)n * sizeof *a);
}

static void shrink_literal(float *D, int m, const se_params *p, float *tau_out)
{
    float tau = median_abs(D, m) * thr_k;
    float T = tau, mean = 0.0f, var = 0.0f;
    const float inv_l2 = 1.0f / (1.0f + p->l2_beta), l1t = p->l1_alpha * tau;
    int i;
    if (p->var_adjust) {
        for (i = 0; i < m; i++) mean += D[i];
        mean /= (float)m;
        for (i = 0; i < m; i++) var += (D[i] - mean) * (D[i] - mean);
        T = tau * sqrtf(var / (float)m);
    }
    for (i = 0; i < m; i++) {
        float Db = soft(D[i], l1t) * inv_l2;                               /* eq. (4) */
        D[i] = soft_phase(Db, T);                                          /* eqs. (8)-(11) */
    }
    *tau_out = tau;
}

/* the whole DWT stage of [1] as published: two DWT/IDWT pairs, bilateral filter, fusion */
void se_dwt_denoise(float *y, int n, const se_params *p)
{
    float a1[SE_N / 2], d1[SE_N / 2], a2[SE_N / 4], d2[SE_N / 4];
    float xd[SE_N], r[SE_N], t1, t2, sig1;
    int i;
    dwt_level(y, n, a1, d1);
    dwt_level(a1, n / 2, a2, d2);
    sig1 = median_abs(d1, n / 2) / 0.6745f;
    shrink_literal(d2, n / 4, p, &t2);
    shrink_literal(d1, n / 2, p, &t1);
    bilateral(a2, n / 4, 2.0f * sig1);                                    /* eq. (12) */
    idwt_level(a2, d2, n / 2, a1);
    idwt_level(a1, d1, n, xd);                                            /* eq. (13) */
    for (i = 0; i < n; i++) r[i] = y[i] - xd[i];                          /* eq. (14) */
    dwt_level(r, n, a1, d1);
    dwt_level(a1, n / 2, a2, d2);
    for (i = 0; i < n / 4; i++) d2[i] = soft_phase(d2[i], t2);            /* eq. (15) */
    for (i = 0; i < n / 2; i++) d1[i] = soft_phase(d1[i], t1);
    idwt_level(a2, d2, n / 2, a1);                                        /* eq. (16) */
    idwt_level(a1, d1, n, r);
    for (i = 0; i < n; i++) y[i] = xd[i] + r[i];                          /* eq. (17) */
}
#else
void se_dwt_denoise(float *y, int n, const se_params *p)
{
    float a1[SE_N / 2], d1[SE_N / 2], a2[SE_N / 4], d2[SE_N / 4];
    dwt_level(y, n, a1, d1);
    dwt_level(a1, n / 2, a2, d2);
    shrink_band(d2, n / 4, p);
    shrink_band(d1, n / 2, p);
    idwt_level(a2, d2, n / 2, a1);        /* approximation band passes unchanged */
    idwt_level(a1, d1, n, y);
}
#endif

/* ------------------------------------------------------------------------------------- */
/* one hop                                                                                */
/* ------------------------------------------------------------------------------------- */
void se_process(se_state *s, const float *in, float *out)
{
    float re[SE_N], im[SE_N], mag[SE_K];
    int k, n, use_ss = (s->mode == SE_SS || s->mode == SE_HYBRID || s->mode == SE_GATED);

    PROF_START();
    memmove(s->inbuf, s->inbuf + SE_M, (SE_N - SE_M) * sizeof(float));
    memcpy(s->inbuf + SE_N - SE_M, in, SE_M * sizeof(float));

    for (n = 0; n < SE_N; n++) { re[n] = s->inbuf[n] * win[n]; im[n] = 0.0f; }
    se_fft(re, im, SE_N, 0);
    for (k = 0; k < SE_K; k++) mag[k] = se_sqrt(re[k] * re[k] + im[k] * im[k]);
    PROF_MARK(SE_PROF_FFT);

    /* push the new frame into the 3-frame look-ahead ring: slot 2 = newest */
    memmove(s->re[0], s->re[1], 2 * sizeof s->re[0]);
    memmove(s->im[0], s->im[1], 2 * sizeof s->im[0]);
    memmove(s->mag[0], s->mag[1], 2 * sizeof s->mag[0]);
    s->gate[0] = s->gate[1]; s->gate[1] = s->gate[2]; s->gate[2] = 0;
    memcpy(s->re[2], re, sizeof s->re[2]);
    memcpy(s->im[2], im, sizeof s->im[2]);
    if (use_ss) ss_frame(s, re, im, mag, s->mag[2]);
    else        memcpy(s->mag[2], mag, sizeof s->mag[2]);
    if (s->have < 3) s->have++;
    PROF_MARK(SE_PROF_SS);

    if (s->have >= 2) {                   /* process the middle frame, slot 1 */
        int first = (s->have == 3) ? 0 : 1;
        const float inv_cnt = first ? 0.5f : (1.0f / 3.0f);
        for (k = 0; k < SE_K; k++) {
            float r = s->re[1][k], i = s->im[1][k], m;
            if (use_ss) {                 /* eq. (30) on magnitudes, W = 1 (Finding 4) */
                float a = 0.0f, p2 = r * r + i * i;
                int j;
                for (j = first; j < 3; j++) a += s->mag[j][k];
                a *= inv_cnt;
                if (p2 > 0.0f) { m = a * se_rsqrt(p2); r *= m; i *= m; }
                else           { r = a; i = 0.0f; }
            }
            re[k] = r; im[k] = i;
        }
        for (k = SE_K; k < SE_N; k++) { re[k] = re[SE_N - k]; im[k] = -im[SE_N - k]; }
        im[0] = 0.0f; im[SE_N / 2] = 0.0f;   /* numpy irfft ignores these imaginary parts */
        se_fft(re, im, SE_N, 1);
        PROF_MARK(SE_PROF_SYN);
        if (s->mode == SE_DWT || s->mode == SE_HYBRID || (s->mode == SE_GATED && s->gate[1]))
            se_dwt_denoise(re, SE_N, &s->p);
        PROF_MARK(SE_PROF_DWT);
        for (n = 0; n < SE_N; n++) s->ola[n] += re[n] * win[n];
    } else {
        PROF_MARK(SE_PROF_SYN); PROF_MARK(SE_PROF_DWT);
    }

    memcpy(out, s->ola, SE_M * sizeof(float));
    memmove(s->ola, s->ola + SE_M, (SE_N - SE_M) * sizeof(float));
    memset(s->ola + SE_N - SE_M, 0, SE_M * sizeof(float));
    PROF_MARK(SE_PROF_OLA);
}
