/* PC driver for the enhancer: raw float32 in -> raw float32 out.
   usage: se_host <bypass|ss|dwt|hybrid|gated> in.f32 out.f32
   Appends SE_DELAY zeros of input so the whole signal comes out, then drops the delay. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../se.h"

int main(int argc, char **argv)
{
    static se_state st;
    se_params p;
    se_mode mode;
    FILE *fi, *fo;
    float *x, *y, blk[SE_M];
    long n, total, i, skip;

    if (argc != 4) { fprintf(stderr, "usage: se_host <bypass|ss|dwt|hybrid|gated> in.f32 out.f32\n"); return 2; }
    mode = !strcmp(argv[1], "ss") ? SE_SS : !strcmp(argv[1], "dwt") ? SE_DWT
         : !strcmp(argv[1], "gated") ? SE_GATED
         : !strcmp(argv[1], "hybrid") ? SE_HYBRID : SE_BYPASS;
    if (!(fi = fopen(argv[2], "rb"))) { perror(argv[2]); return 1; }
    fseek(fi, 0, SEEK_END); n = ftell(fi) / (long)sizeof(float); fseek(fi, 0, SEEK_SET);
    total = ((n + SE_DELAY + SE_M - 1) / SE_M) * SE_M;
    x = calloc((size_t)total, sizeof *x); y = calloc((size_t)total, sizeof *y);
    if (fread(x, sizeof *x, (size_t)n, fi) != (size_t)n) { fprintf(stderr, "short read\n"); return 1; }
    fclose(fi);

    se_default_params(&p);
    se_init(&st, mode, &p);
    for (i = 0; i < total; i += SE_M) {
        memcpy(blk, x + i, sizeof blk);
        se_process(&st, blk, y + i);
    }
    skip = SE_DELAY;
    if (!(fo = fopen(argv[3], "wb"))) { perror(argv[3]); return 1; }
    fwrite(y + skip, sizeof *y, (size_t)n, fo);
    fclose(fo);
    free(x); free(y);
    return 0;
}
