/* Thin C entry point around the ITU-T P.862 code shipped in the pesq-0.0.4 sdist,
   so it can be called through ctypes without Cython or MSVC. */
#include <string.h>
#include "pesqio.h"
#include "pesqmain.h"

__declspec(dllexport) double pesq_score(long fs, float *ref, long nref,
                                        float *deg, long ndeg, int wb)
{
    SIGNAL_INFO r, d;
    ERROR_INFO e;
    long flag = 0;
    char *type = "unknown";

    memset(&r, 0, sizeof r); memset(&d, 0, sizeof d); memset(&e, 0, sizeof e);
    select_rate(fs, &flag, &type);
    if (flag) return -2.0;
    strcpy(r.path_name, "ref"); strcpy(r.file_name, "ref");
    strcpy(d.path_name, "deg"); strcpy(d.file_name, "deg");
    r.Nsamples = nref; r.data = ref; r.input_filter = wb ? 2 : 1;
    d.Nsamples = ndeg; d.data = deg; d.input_filter = wb ? 2 : 1;
    e.mode = wb ? WB_MODE : NB_MODE;
    pesq_measure(&r, &d, &e, &flag, &type);
    if (flag) return -(double)flag - 10.0;
    return e.mapped_mos;
}
