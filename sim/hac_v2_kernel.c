/* Fast 20 ms simulation kernel for testing and optimizing the improved
 * Anti-Windup Symmetric 4-Hedge HAC structure (CTRL_HAC_PURE_PI4H).
 */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <math.h>

#define CTRL_T 1.28f
#define NL_MAX 15
#define SYM_E_RANGE 15.0f
#define SYM_D_RANGE 3.0f

static float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

static int rule_label(int i, int j, int n)
{
    int m = (n - 1) / 2;
    int k = (i - m) + (j - m);
    return (k < -m ? -m : (k > m ? m : k)) + m;
}

static int hedge4_node(float left, float len, int up, int depth, const float mu[4], float a, float *out, int k)
{
    static const int order_up[4] = {0, 1, 2, 3};
    static const int order_down[4] = {3, 2, 1, 0};
    const int *ord = up ? order_up : order_down;
    float v = left + (up ? a : 1.0f - a) * len;
    if (depth == 0)
    {
        out[k++] = v;
        return k;
    }
    float pos = left;
    for (int h = 0; h < 2; h++)
    {
        k = hedge4_node(pos, mu[ord[h]] * len, 0, depth - 1, mu, a, out, k);
        pos += mu[ord[h]] * len;
    }
    out[k++] = v;
    for (int h = 2; h < 4; h++)
    {
        k = hedge4_node(pos, mu[ord[h]] * len, 1, depth - 1, mu, a, out, k);
        pos += mu[ord[h]] * len;
    }
    return k;
}

static int hedge_semantics4(float theta, float a, float rho_n, float rho_p, float *out)
{
    float b = 1.0f - a;
    float mu[4] = {a * rho_n, a * (1.0f - rho_n), b * (1.0f - rho_p), b * rho_p};
    int k = hedge4_node(0.0f, theta, 0, 1, mu, a, out, 0);
    out[k++] = theta;
    return hedge4_node(theta, 1.0f - theta, 1, 1, mu, a, out, k);
}

static int segment(const float *g, int n, float x)
{
    int k = 0;
    while (k < n - 1 && x > g[k + 1])
        k++;
    return k;
}

typedef struct
{
    float sp;
    float u;
    float integ;
    float prev_y;
    uint8_t have_prev;
    uint8_t nl;
    float c_in[NL_MAX];
    float c_d[NL_MAX];
    float hac_surface[NL_MAX][NL_MAX];
} hac_v2_t;

static float bilinear_v2(const hac_v2_t *c, const float *ge, const float *gd, float xe, float xd)
{
    int n = c->nl;
    xe = clampf(xe, ge[0], ge[n - 1]);
    xd = clampf(xd, gd[0], gd[n - 1]);
    int i = xe > ge[0] ? segment(ge, n, xe) : 0;
    int j = xd > gd[0] ? segment(gd, n, xd) : 0;
    if (i > n - 2) i = n - 2;
    if (j > n - 2) j = n - 2;
    float wi = (xe - ge[i]) / (ge[i + 1] - ge[i]);
    float wj = (xd - gd[j]) / (gd[j + 1] - gd[j]);
    const float (*s)[NL_MAX] = c->hac_surface;
    return (1.0f - wi) * (1.0f - wj) * s[i][j] + wi * (1.0f - wj) * s[i + 1][j]
         + (1.0f - wi) * wj * s[i][j + 1] + wi * wj * s[i + 1][j + 1];
}

int hac_v2_configure(hac_v2_t *c, const float *p)
{
    memset(c, 0, sizeof(*c));
    c->nl = 11;
    float s_out[NL_MAX];
    hedge_semantics4(0.5f, p[0], p[1], p[2], c->c_in);
    hedge_semantics4(0.5f, p[3], p[4], p[5], c->c_d);
    hedge_semantics4(0.5f, p[6], p[7], p[8], s_out);
    for (int i = 0; i < c->nl; i++)
        for (int j = 0; j < c->nl; j++)
            c->hac_surface[i][j] = s_out[rule_label(i, j, c->nl)];
    return 0;
}

void hac_v2_reset(hac_v2_t *c, float setpoint)
{
    c->sp = setpoint;
    c->u = 0.0f;
    c->integ = 0.0f;
    c->prev_y = setpoint;
    c->have_prev = 0;
}

/* Variant A: Dual-slice Anti-Windup P+I on the 11x11 HAC surface:
 *   xe = clamp((e + 15) / 30, 0, 1)
 *   xd = clamp((de + 3) / 6, 0, 1)   where de = -(y - prev_y) / CTRL_T
 *   u_p = 2 * bilinear(c_in, c_d, S, 0.5, xe) - 1   (proportional error slice on c_d)
 *   d_i = 2 * bilinear(c_in, c_d, S, xe, xd) - 1 - (2 * bilinear(c_in, c_d, S, 0.5, xd) - 1)
 *         or d_i = 2 * bilinear(c_in, c_d, S, xe, 0.5) - 1 (integral error slice on c_in)
 *         plus rate damping u_d = 2 * bilinear(c_in, c_d, S, 0.5, xd) - 1
 */
float hac_v2_update(hac_v2_t *c, float y, int new_sample, int variant)
{
    if (!new_sample)
        return c->u;
    float e = c->sp - y;
    float xe = clampf((e + SYM_E_RANGE) / (2.0f * SYM_E_RANGE), 0.0f, 1.0f);

    float si = 2.0f * bilinear_v2(c, c->c_in, c->c_d, xe, 0.5f) - 1.0f;
    float sp = 2.0f * bilinear_v2(c, c->c_in, c->c_d, 0.5f, xe) - 1.0f;
    float d_i, u_p;
    if (variant == 2) {
        d_i = 0.125f * si;
        u_p = 2.0f * sp * fabsf(sp);
    } else if (variant == 6 || variant == 7 || variant == 8) {
        /* c->prev_y used as unidirectional 1-LSB wall streak state e1 */
        if (fabsf(e) > 0.20f) {
            c->prev_y = 0.0f;
        } else if (fabsf(e) > 0.05f) {
            float sgn = (e > 0.0f) ? 1.0f : -1.0f;
            if (c->prev_y * sgn > 0.0f) {
                c->prev_y = clampf(c->prev_y + sgn, -8.0f, 8.0f);
            } else {
                c->prev_y = sgn;
            }
        }
        float thresh = (variant == 6) ? 5.5f : (variant == 7) ? 6.5f : 6.5f;
        float ki_u = (variant == 8) ? 1.6f : 1.5f;
        int unidir = (fabsf(e) <= 0.20f && fabsf(e) > 0.05f && fabsf(c->prev_y) >= thresh);
        d_i = (unidir ? ki_u : 1.0f) * si;
        u_p = unidir ? 0.0f : (2.0f * sp);
    } else if (variant >= 3) {
        float alpha = clampf((fabsf(e) - 0.125f) / 0.125f, 0.0f, 1.0f);
        float ki_1 = (variant == 4) ? 1.5f : (variant == 5) ? 2.0f : 1.0f;
        d_i = (1.0f + (1.0f - alpha) * (ki_1 - 1.0f)) * si;
        u_p = 2.0f * alpha * sp;
    } else {
        float scale_i = (variant == 1) ? 0.125f : 1.0f;
        d_i = scale_i * si;
        u_p = 2.0f * sp;
    }
    float v = u_p + c->integ;
    c->u = clampf(v, 0.0f, 1.0f);
    float w = clampf(v + d_i, 0.0f, 1.0f);
    c->integ = clampf(w - u_p, 0.0f, 1.0f);
    return c->u;
}

static int temp_gate(int now, int raw, int *last_update, int *previous_raw)
{
    if (raw != *previous_raw) {
        *previous_raw = raw;
        *last_update = now;
        return 1;
    }
    if (now - *last_update >= 1280 + 40) {
        *last_update += 1280;
        return 2;
    }
    return 0;
}

int hf_sim_v2(int variant, const float *params, int n, const double *ab,
              const double *env, const double *noise, const unsigned char *sensor_fresh,
              const double *initial, double self_w, double resistance, double delay,
              int mode, int initial_last_update_ms, double *metrics)
{
    hac_v2_t ctrl;
    hac_v2_configure(&ctrl, params);
    hac_v2_reset(&ctrl, 40.0f);

    double x[3];
    memcpy(x, initial, sizeof(x));
    double history[512];
    for (int j = 0; j < 512; j++) history[j] = x[1];
    int li = (int)(delay / 0.02);
    double lw = delay / 0.02 - li;
    double y = nearbyint(x[1] / 0.125) * 0.125, u = 0.0, previous = 0.0;
    int previous_raw = (int)nearbyint((y - 23.0) * 8), last_update = initial_last_update_ms;
    double gate[10] = {0}, ready = NAN, overshoot = 0.0, sum_e2 = 0.0, sum_t2 = 0.0, sum_e = 0.0, tv = 0.0, energy = 0.0;
    int gate_n = 0, ns = 0, nt = 0, have_previous = 0;

    for (int k = 0; k < n; k++) {
        double t = k * 0.02;
        history[k % 512] = x[1];
        if (sensor_fresh[k]) {
            double sensed = (1.0 - lw) * history[(k - li + 1024) % 512] + lw * history[(k - li - 1 + 1024) % 512] + noise[k];
            y = nearbyint(sensed / 0.125) * 0.125;
        }
        int raw = (int)nearbyint((y - 23.0) * 8);
        int event = mode ? temp_gate(k * 20, raw, &last_update, &previous_raw) : (sensor_fresh[k] ? 1 : 0);
        if (event) {
            u = hac_v2_update(&ctrl, (float)y, 1, variant);
            double error = y - 40.0;
            if (error > overshoot) overshoot = error;
            gate[gate_n % 10] = y;
            gate_n++;
            if (isnan(ready) && gate_n >= 10) {
                double low = gate[0], high = gate[0];
                for (int j = 1; j < 10; j++) {
                    if (gate[j] < low) low = gate[j];
                    if (gate[j] > high) high = gate[j];
                }
                if (low >= 39.5 && high <= 40.5 && high - low <= 0.125) ready = t;
            }
            if (t >= 600.0 && t < 900.0) {
                sum_e2 += error * error;
                sum_e += error;
                ns++;
                if (have_previous) tv += fabs(u - previous);
                previous = u;
                have_previous = 1;
            }
        }
        if (t >= 600.0 && t < 900.0) {
            double error = x[1] - 40.0;
            sum_t2 += error * error;
            nt++;
        }
        double v = env[3 * k + 1];
        double cap = 0.05 * fmax((24.0 / v) * (24.0 / v), 1.0);
        if (cap > 0.07) cap = 0.07;
        double duty = fmin(fmax(u * 0.05, 0.0), cap);
        duty = floor(duty * 10000.0 + 0.5) / 10000.0;
        double power = duty * v * v / resistance;
        energy += power * 0.02 / 3600.0;
        int air = env[3 * k + 2] > 0.5 ? 1 : 0;
        const double *a = ab + 18 * air, *b = a + 9;
        double next[3];
        for (int j = 0; j < 3; j++)
            next[j] = a[3 * j] * x[0] + a[3 * j + 1] * x[1] + a[3 * j + 2] * x[2]
                    + b[3 * j] * power + b[3 * j + 1] * self_w + b[3 * j + 2] * env[3 * k];
        memcpy(x, next, sizeof(x));
        if (!isfinite(x[1]) || x[1] > 65.0 || x[1] < -20.0) return -3;
    }
    if (!ns || !nt) return -4;
    metrics[0] = sqrt(sum_e2 / ns);
    metrics[1] = tv / 5.0;
    metrics[2] = isnan(ready) ? 900.0 : ready;
    metrics[3] = overshoot;
    metrics[4] = sqrt(sum_t2 / nt);
    metrics[5] = sum_e / ns;
    metrics[6] = energy;
    return 0;
}

/* Fast 0.32 s scenario evaluator matching sim/sim.py::simulate + metrics */
int hf_scen_v2(int variant, const float *params, int n, const double *ab,
               const double *env, const unsigned char *sensor_fresh,
               const double *initial, double self_w, double resistance, double delay,
               double end_settle, int has_dist, double *metrics)
{
    hac_v2_t ctrl;
    hac_v2_configure(&ctrl, params);
    hac_v2_reset(&ctrl, 40.0f);

    double x[3];
    memcpy(x, initial, sizeof(x));
    double hist[32];
    for (int j = 0; j < 32; j++) hist[j] = x[1];
    double lag = delay / 0.32;
    int li = (int)lag;
    double lw = lag - li;
    double y = nearbyint(x[1] / 0.125) * 0.125, u = 0.0, prev_u = 0.0;
    double gate[10] = {0}, ready = NAN, overshoot = 0.0;
    double sum_ss2 = 0.0, sum_dist2 = 0.0, tv = 0.0;
    int gate_n = 0, n_ss = 0, n_dist = 0, have_prev_u = 0;

    for (int k = 0; k < n; k++) {
        double t = k * 0.32;
        for (int j = li + 1; j > 0; j--) hist[j] = hist[j - 1];
        hist[0] = x[1];
        double sensed = (1.0 - lw) * hist[li] + lw * hist[li + 1];
        if (sensor_fresh[k]) {
            y = nearbyint(sensed / 0.125) * 0.125;
            u = hac_v2_update(&ctrl, (float)y, 1, variant);
            gate[gate_n % 10] = y;
            gate_n++;
            if (isnan(ready) && gate_n >= 10) {
                double low = gate[0], high = gate[0];
                for (int j = 1; j < 10; j++) {
                    if (gate[j] < low) low = gate[j];
                    if (gate[j] > high) high = gate[j];
                }
                if (low >= 39.5 && high <= 40.5 && high - low <= 0.125) ready = t;
            }
        }
        double e = x[1] - 40.0;
        if (t < end_settle) {
            if (e > overshoot) overshoot = e;
            if (t >= end_settle - 300.0) {
                sum_ss2 += e * e;
                n_ss++;
                if (have_prev_u) tv += fabs(u - prev_u);
                prev_u = u;
                have_prev_u = 1;
            }
        } else if (has_dist) {
            sum_dist2 += e * e;
            n_dist++;
        }
        double v = env[3 * k + 1];
        double duty = fmin(fmax(u * 0.05, 0.0), 0.05);
        double power = duty * v * v / resistance;
        int air = env[3 * k + 2] > 1.05 ? 1 : 0;
        const double *a = ab + 18 * air, *b = a + 9;
        double next[3];
        for (int j = 0; j < 3; j++)
            next[j] = a[3 * j] * x[0] + a[3 * j + 1] * x[1] + a[3 * j + 2] * x[2]
                    + b[3 * j] * power + b[3 * j + 1] * self_w + b[3 * j + 2] * env[3 * k];
        memcpy(x, next, sizeof(x));
        if (!isfinite(x[1]) || x[1] > 65.0 || x[1] < -20.0) return -3;
    }
    metrics[0] = n_ss ? sqrt(sum_ss2 / n_ss) : 10.0;
    metrics[1] = tv / 5.0;
    metrics[2] = isnan(ready) ? 900.0 : ready;
    metrics[3] = overshoot;
    metrics[4] = n_dist ? sqrt(sum_dist2 / n_dist) : 0.0;
    return 0;
}


