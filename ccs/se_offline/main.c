/* se_offline -- run the hybrid SS-DWT enhancer on the C6748 over a recorded file and time it.
 *
 * Audio moves through CCS's host file I/O (CIO): each hop reads SE_M float32 samples from
 * input.f32 on the PC and writes SE_M samples to out_<mode>.f32. CIO is slow, but it sits
 * outside the timed region; only se_process() is timed, with the C674x time-stamp counter.
 *
 * Make input.f32 with:  python eval/make_input.py <noise> <snr> <sentence>
 * and set INPUT_DIR below (or in the build options) to the folder holding it.
 * If the file is missing the program uses a synthetic noisy tone so timing still runs.
 */
#include <c6x.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "se.h"

#ifndef INPUT_DIR
#define INPUT_DIR "C:/se_data/"
#endif
#define MAX_HOPS 1024                 /* 1024 hops = 16.4 s at 8 kHz */

static se_state st;
static unsigned int cyc[MAX_HOPS];

static inline unsigned long long tsc(void) { return _itoll(TSCH, TSCL); }

static int cmp_u(const void *a, const void *b)
{
    unsigned int x = *(const unsigned int *)a, y = *(const unsigned int *)b;
    return (x > y) - (x < y);
}

static void synth_hop(float *x, long hop)
{
    int n;
    for (n = 0; n < SE_M; n++) {
        long t = hop * SE_M + n;
        x[n] = 0.3f * sinf(2.0f * 3.14159265f * 440.0f * (float)t / 8000.0f)
             + 0.05f * ((float)rand() / (float)RAND_MAX - 0.5f);
    }
}

static void run(se_mode mode, const char *name)
{
    char path[128];
    float in[SE_M], out[SE_M];
    FILE *fi, *fo;
    long hops = 0, h;
    se_params p;

    se_default_params(&p);
    se_init(&st, mode, &p);
    sprintf(path, "%sinput.f32", INPUT_DIR);
    fi = fopen(path, "rb");
    sprintf(path, "%sout_%s.f32", INPUT_DIR, name);
    fo = fopen(path, "wb");
    if (!fi) printf("[%s] %sinput.f32 not found: using a synthetic tone\n", name, INPUT_DIR);

    for (h = 0; h < MAX_HOPS; h++) {
        unsigned long long t0, t1;
        if (fi) {
            size_t got = fread(in, sizeof(float), SE_M, fi);
            if (got == 0) break;
            if (got < SE_M) memset(in + got, 0, (SE_M - got) * sizeof(float));
        } else {
            if (h == 200) break;
            synth_hop(in, h);
        }
        t0 = tsc();
        se_process(&st, in, out);
        t1 = tsc();
        cyc[hops++] = (unsigned int)(t1 - t0);
        if (fo) fwrite(out, sizeof(float), SE_M, fo);
    }
    if (fi) fclose(fi);
    if (fo) fclose(fo);

    if (hops > 2) {
        unsigned int first = cyc[0], med, mx;
        qsort(cyc + 2, (size_t)(hops - 2), sizeof cyc[0], cmp_u);   /* skip cold-cache hops */
        med = cyc[2 + (hops - 2) / 2];
        mx = cyc[hops - 1];
        printf("%-7s hops=%4ld  first=%7u  median=%7u  max=%7u cycles  "
               "= %6.1f us median, %5.2f %% of the 16 ms budget\n",
               name, hops, first, med, mx, med / 456.0, 100.0 * med / (456.0e6 * 0.016));
    }
}

int main(void)
{
    TSCL = 0;                         /* any write starts the counter */
    printf("Hybrid SS-DWT enhancer, C6748 @ 456 MHz, N=%d, hop=%d\n", SE_N, SE_M);
    run(SE_BYPASS, "bypass");
    run(SE_SS, "ss");
    run(SE_DWT, "dwt");
    run(SE_HYBRID, "hybrid");
    printf("done\n");
    return 0;
}
