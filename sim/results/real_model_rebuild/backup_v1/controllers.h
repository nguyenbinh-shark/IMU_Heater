/* Heater controllers, a line-by-line port of sim/controllers.py.
 * Pure C (no HAL) so tests/test_controllers_c.py can build it on the host and
 * check it against the Python reference. Parameter vectors use exactly the
 * layout of sim/results/tuned_params.json. */
#ifndef CONTROLLERS_H
#define CONTROLLERS_H

#include <stdint.h>

#define CTRL_T          1.28f   /* s, one BMI088 temperature update */
#define CTRL_MAX_PARAMS 9
#define FUZZY_N_UNIVERSE 201
#define NL_MAX          15      /* labels per variable: 7, or 15 with two hedge levels */
#define PURE_E_RANGE    15.0f   /* K: e in [-15, 15] maps onto [0, 1] */
#define PURE_D_RANGE    3.0f    /* K/s: de/dt in [-3, 3] maps onto [0, 1] */
/* Pure incremental domains (sim/controllers.py _PurePIController); zero sits on W. */
#define PPI_E_MIN  (-5.0f)
#define PPI_E_MAX  15.0f
#define PPI_D_MIN  (-3.0f)
#define PPI_D_MAX  1.0f
#define PPI_DU     1.0f

typedef enum
{
    CTRL_VENDOR = 0,  /* vendor imu_temp_ctrl.c, acts on every call */
    CTRL_PI     = 1,  /* [log10 Kp, log10 Ti] */
    CTRL_FUZZY  = 2,  /* [log10 Ke, log10 Kd, log10 Ku, gamma_in, gamma_out, theta_in, theta_out] */
    CTRL_HAC    = 3,  /* [log10 Ke, log10 Kd, log10 Ku, alpha_in, alpha_out, theta_in, theta_out] */
    /* Positional, gain-free ("pure"): u = f(e, de/dt), fixed physical domains. */
    CTRL_FUZZY_PURE = 4,  /* [theta_e, gamma_e, theta_d, gamma_d, theta_u, gamma_u] */
    CTRL_HAC_PURE   = 5,  /* [theta_e, alpha_e, theta_d, alpha_d, theta_u, alpha_u] */
    /* Incremental, gain-free: u += du(e, de/dt), thetas fixed by the domains. */
    CTRL_FUZZY_PURE_PI = 6,  /* [gamma_e, gamma_d, gamma_u] */
    CTRL_HAC_PURE_PI   = 7,  /* [alpha_e, alpha_d, alpha_u] */
    /* The same with 15 labels per variable (two hedge levels / 15 MFs). */
    CTRL_FUZZY_PURE_PI15 = 8,  /* [gamma_e, gamma_d, gamma_u] */
    CTRL_HAC_PURE_PI15   = 9,  /* [alpha_e, alpha_d, alpha_u] */
    /* Four hedges L, P | M, V, one level: 11 labels. [a, rho_n, rho_p] for e, de/dt, du. */
    CTRL_HAC_PURE_PI4H   = 10,
    /* Mamdani with the same 11 centres (the four-hedge semantics) and parameters. */
    CTRL_FUZZY_PURE_PI4H = 11,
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
    uint8_t nl;                                 /* labels per variable (7 or 15) */
    float c_in[NL_MAX];                         /* fuzzy label centres / HAC input grid (pure: of e) */
    float c_d[NL_MAX];                          /* pure controllers: the same for de/dt */
    float hac_surface[NL_MAX][NL_MAX];          /* HAC output semantics per rule */
    float fz_out_mf[NL_MAX][FUZZY_N_UNIVERSE];  /* fuzzy output MFs on the universe */
} ctrl_t;

/* Returns 0 on success, -1 on a bad kind or parameter count. Fuzzy and HAC
 * take 7 parameters, or 5 for the symmetric form (theta_in = theta_out = 0.5);
 * the pure positional forms take 6, the pure incremental forms 3. */
int ctrl_configure(ctrl_t *c, ctrl_kind_t kind, const float *params, int n);
void ctrl_reset(ctrl_t *c, float setpoint);
/* Bumpless start at output u0 (clamped to [0, 1]): PI integral and the
 * incremental controllers' u. No effect on Vendor and the pure controllers,
 * which keep no state in u. */
void ctrl_preload(ctrl_t *c, float u0);
/* y: measured temperature (degC). new_sample: 1 when the BMI088 register
 * refreshed. Returns u in [0, 1] = fraction of the heater power cap. */
float ctrl_update(ctrl_t *c, float y, int new_sample);
int ctrl_param_count(ctrl_kind_t kind);

#endif
