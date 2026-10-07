/* se.h -- streaming hybrid SS-DWT speech enhancer (Iqbal et al., IEEE Access 2025).
 *
 * Portable C89-ish float code: builds on the PC (zig cc / gcc) and with TI cl6x for the C6748.
 * Golden reference: model/hybrid.py with Params(fast_dwt=True). Equation numbers are the paper's.
 *
 * Streaming contract: call se_process() once per hop with SE_M new input samples; it writes
 * SE_M output samples. Output is the reference model's output delayed by SE_DELAY samples.
 */
#ifndef SE_H
#define SE_H

#define SE_N      256              /* frame length                         */
#define SE_M      128              /* hop                                  */
#define SE_K      (SE_N / 2 + 1)   /* rfft bins                            */
#define SE_DELAY  (2 * SE_M)       /* one frame + one hop of look-ahead    */
#define SE_SUBWIN 12               /* minimum-statistics sub-window, frames */
#define SE_NSUB   4                /* sub-windows in the sliding minimum    */

/* SE_GATED (our extension): hybrid whose DWT stage runs only while the estimated input SNR is
   below gate_db (model/hybrid.py method "gated") */
typedef enum { SE_BYPASS = 0, SE_SS = 1, SE_DWT = 2, SE_HYBRID = 3, SE_GATED = 4 } se_mode;

typedef struct {
    float vad_kappa, noise_lambda, alpha, eps_rel, gamma;
    int   init_frames, iters;
    float l1_alpha, l2_beta;
    int   var_adjust;
    float gate_db, gate_lambda;
} se_params;

typedef struct {
    se_params p;
    se_mode   mode;
    /* analysis */
    float inbuf[SE_N];                 /* last N input samples                 */
    /* spectral subtraction state */
    float noise[SE_K];                 /* N-hat(f), eq. (22)                   */
    float sub_min[SE_K];               /* minimum within current sub-window    */
    float store[SE_NSUB - 1][SE_K];    /* minima of completed sub-windows      */
    int   n_store, sub_count;
    long  frame_no;
    /* one-frame look-ahead for the smoothing of eq. (30) */
    float re[3][SE_K], im[3][SE_K];    /* noisy spectra   (frames i-1, i, i+1) */
    float mag[3][SE_K];                /* |X_final|                            */
    int   have;                        /* frames seen so far, saturates at 3   */
    /* SE_GATED */
    int   gate[3];                     /* per-frame DWT decision, same ring    */
    float gate_E, gate_N, gate_lin;    /* running powers; 10^(gate_db/10)     */
    /* synthesis */
    float ola[SE_N];
} se_state;

void se_default_params(se_params *p);
void se_init(se_state *s, se_mode mode, const se_params *p);
void se_process(se_state *s, const float *in, float *out);

/* per-block cycles of the last se_process() call; filled only in SE_PROFILE builds on the C6748 */
enum { SE_PROF_FFT, SE_PROF_SS, SE_PROF_SYN, SE_PROF_DWT, SE_PROF_OLA, SE_NPROF };
extern unsigned int se_prof[SE_NPROF];

/* exposed for unit tests and profiling */
void se_fft(float *re, float *im, int n, int inverse);
void se_dwt_denoise(float *y, int n, const se_params *p);

#endif
