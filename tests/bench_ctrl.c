/* Host timing of firmware/App/controllers.c: ns per ctrl_update for every kind.
 * Relative cost only; the STM32 figure is the DWT count in the rig's C lines.
 * Built and run by tests/bench_ctrl_cost.py, which supplies bench_params.h. */
#include <stdio.h>
#include <math.h>
#include <windows.h>

#include "controllers.h"
#include "bench_params.h"   /* N_CASES, NAMES[], KINDS[], NPAR[], PARAMS[][CTRL_MAX_PARAMS] */

static double now_s(void)
{
    LARGE_INTEGER f, t;
    QueryPerformanceFrequency(&f);
    QueryPerformanceCounter(&t);
    return (double)t.QuadPart / (double)f.QuadPart;
}

int main(void)
{
    enum { N = 400000, REPS = 5 };
    static float y[N];
    for (int k = 0; k < N; k++)   /* warm-up ramp then 0.125 K wander: visits every rule cell */
        y[k] = roundf((40.0f - 15.0f * expf(-(float)(k % 4000) / 300.0f)
                       + 0.4f * sinf(0.013f * (float)k)) / 0.125f) * 0.125f;
    static ctrl_t c;
    volatile float sink = 0.0f;
    printf("name,kind,ns_per_update,ns_configure\n");
    for (int i = 0; i < N_CASES; i++)
    {
        double best = 1e9, cfg = 1e9;
        for (int r = 0; r < REPS; r++)
        {
            double t0 = now_s();
            for (int q = 0; q < 50; q++)
                ctrl_configure(&c, (ctrl_kind_t)KINDS[i], PARAMS[i], NPAR[i]);
            double t1 = now_s();
            if ((t1 - t0) / 50 < cfg) cfg = (t1 - t0) / 50;
            ctrl_reset(&c, 40.0f);
            t0 = now_s();
            for (int k = 0; k < N; k++)
                sink += ctrl_update(&c, y[k], 1);
            t1 = now_s();
            if ((t1 - t0) / N < best) best = (t1 - t0) / N;
        }
        printf("%s,%d,%.1f,%.0f\n", NAMES[i], KINDS[i], best * 1e9, cfg * 1e9);
    }
    return sink == 12345.0f;
}
