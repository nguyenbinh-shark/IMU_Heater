/* Heater controllers, a line-by-line port of sim/controllers.py.
 * Pure C (no HAL) so tests/test_controllers_c.py can build it on the host and
 * check it against the Python reference. Parameter vectors use exactly the
 * layout of sim/results/tuned_params.json. */
#ifndef CONTROLLERS_H
#define CONTROLLERS_H

#include <stdint.h>

#define CTRL_T          1.28f   /* s, one BMI088 temperature update */
#define CTRL_MAX_PARAMS 7
#define FUZZY_N_UNIVERSE 201

typedef enum
{
    CTRL_VENDOR = 0,  /* vendor imu_temp_ctrl.c, acts on every call */
    CTRL_PI     = 1,  /* [log10 Kp, log10 Ti] */
    CTRL_FUZZY  = 2,  /* [log10 Ke, log10 Kd, log10 Ku, gamma_in, gamma_out, theta_in, theta_out] */
    CTRL_HAC    = 3,  /* [log10 Ke, log10 Kd, log10 Ku, alpha_in, alpha_out, theta_in, theta_out] */
    CTRL_COUNT
} ctrl_kind_t;

typedef struct
{
    ctrl_kind_t kind;
    float sp;
    float u;
    /* vendor */
    float e, e1, e2;
    /* PI */
    float kp, ti, integ;
    /* incremental rule controllers */
    float ke, kd, ku;
    float th_in, th_out;                        /* asymmetry: W at theta (0.5 = symmetric) */
    float lo, hi;                               /* normalised input range [-2 th_in, 2 (1 - th_in)] */
    float rate_buf[4];
    uint8_t rate_n;
    float c_in[7];                              /* fuzzy label centres / HAC input grid */
    float hac_surface[7][7];                    /* HAC output semantics per rule */
    float fz_out_mf[7][FUZZY_N_UNIVERSE];       /* fuzzy output MFs on the universe */
} ctrl_t;

/* Returns 0 on success, -1 on a bad kind or parameter count. Fuzzy and HAC
 * take 7 parameters, or 5 for the symmetric form (theta_in = theta_out = 0.5). */
int ctrl_configure(ctrl_t *c, ctrl_kind_t kind, const float *params, int n);
void ctrl_reset(ctrl_t *c, float setpoint);
/* Bumpless start at output u0 (clamped to [0, 1]): PI integral and the
 * incremental controllers' u. No effect on Vendor, which keeps no state in u. */
void ctrl_preload(ctrl_t *c, float u0);
/* y: measured temperature (degC). new_sample: 1 when the BMI088 register
 * refreshed. Returns u in [0, 1] = fraction of the heater power cap. */
float ctrl_update(ctrl_t *c, float y, int new_sample);
int ctrl_param_count(ctrl_kind_t kind);

#endif
