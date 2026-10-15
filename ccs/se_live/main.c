/* se_live -- the hybrid SS-DWT enhancer running live: LINE IN -> enhancer -> LINE OUT / HP.
 *
 * Bring-up order:
 *   1. set la_raw = 1 (below, or in the Expressions window): raw pass-through in the ISR.
 *      Phone into LINE IN, headphones on HP OUT: you should hear the phone. If not, check
 *      g_init_rc (a negative value = the codec register write that failed over I2C).
 *   2. la_raw = 0, g_mode = 0 (bypass): the full hop path with no processing, 32 ms later.
 *   3. g_mode = 1 (SS), 3 (hybrid), 2 (DWT only), 4 (SNR-gated hybrid). Takes effect next hop.
 *
 * Nothing prints while audio runs (CIO halts the CPU). Watch these in the Expressions window:
 *   g_cyc_last, g_cyc_max, g_cyc_avg  cycles per se_process() call (budget 7,296,000 = 16 ms)
 *   g_late       hops whose processing finished after the next hop was already captured
 *   la_overruns  McASP receive overruns
 *   g_prof[]     per-block cycles of the last hop (SE_PROFILE builds)
 */
#include <c6x.h>
#include <stdio.h>
#include "lcdk_audio.h"
#include "se.h"

volatile int  g_mode = SE_HYBRID;
volatile int  g_init_rc;
volatile unsigned int g_cyc_last, g_cyc_max;
volatile float g_cyc_avg;
volatile long g_late;
volatile unsigned int g_prof[SE_NPROF];

static se_state st;

interrupt void unused_isr(void) { }

int main(void)
{
    se_params p;
    int mode;

    TSCL = 0;
    se_default_params(&p);
    mode = g_mode;
    se_init(&st, (se_mode)mode, &p);

    /* No printf once audio runs: CIO halts the CPU, which underruns the McASP transmitter. */
    printf("se_live: starting audio; watch g_* and la_* in the Expressions window.\n");
    g_init_rc = la_init();
    if (g_init_rc != 0) {
        printf("se_live: la_init() = %d (codec write %d failed)\n", g_init_rc, -g_init_rc);
        return 1;
    }

    for (;;) {
        int b;
        long hop_at_start;
        unsigned int t0, t1;

        while (la_ready < 0) la_poll();            /* wait for a full input hop */
        b = la_ready;
        la_ready = -1;
        hop_at_start = la_hops;

        if (g_mode != mode) {                      /* switch algorithm live */
            mode = g_mode;
            se_init(&st, (se_mode)mode, &p);
        }
        t0 = TSCL;
        se_process(&st, la_in[b], la_out[b]);
        t1 = TSCL;

        g_cyc_last = t1 - t0;
        if (g_cyc_last > g_cyc_max) g_cyc_max = g_cyc_last;
        g_cyc_avg = 0.99f * g_cyc_avg + 0.01f * (float)g_cyc_last;
        if (la_hops != hop_at_start) g_late++;
        {
            int k;
            for (k = 0; k < SE_NPROF; k++) g_prof[k] = se_prof[k];
        }
    }
}
