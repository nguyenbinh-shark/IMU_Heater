#include "controllers.h"

#include <math.h>
#include <string.h>

static float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

/* Output label of rule (i, j), both 0..6: sat(i + j) in label space. */
static int rule_label(int i, int j)
{
    int k = (i - 3) + (j - 3);
    return (k < -3 ? -3 : (k > 3 ? 3 : k)) + 3;
}

int ctrl_param_count(ctrl_kind_t kind)
{
    switch (kind)
    {
    case CTRL_VENDOR: return 0;
    case CTRL_PI:     return 2;
    case CTRL_FUZZY:
    case CTRL_HAC:    return 7;
    default:          return -1;
    }
}

/* --- shared pieces ------------------------------------------------------ */

static void power_centers(float gamma, float out[7])
{
    for (int k = 0; k < 7; k++)
    {
        float x = (float)(k - 3) / 3.0f;
        out[k] = (x < 0.0f ? -1.0f : (x > 0.0f ? 1.0f : 0.0f)) * powf(fabsf(x), gamma);
    }
}

/* Stretch symmetric centres on [-1, 1] to [-2 theta, 2 (1 - theta)]. */
static void asymmetric(float c[7], float theta)
{
    for (int k = 0; k < 7; k++)
        c[k] *= c[k] < 0.0f ? 2.0f * theta : 2.0f * (1.0f - theta);
}

/* {Vc-, c-, Lc-, W, Lc+, c+, Vc+}, hedges L (alpha) and V (beta = 1 - alpha). */
static void hedge_semantics(float theta, float alpha, float out[7])
{
    float beta = 1.0f - alpha;
    float cm = beta * theta, cp = theta + alpha * (1.0f - theta);
    out[0] = cm - alpha * beta * theta;
    out[1] = cm;
    out[2] = cm + alpha * alpha * theta;
    out[3] = theta;
    out[4] = cp - alpha * alpha * (1.0f - theta);
    out[5] = cp;
    out[6] = cp + alpha * beta * (1.0f - theta);
}

/* First index k with g[k] < x <= g[k+1] (numpy searchsorted 'left' minus 1). */
static int segment(const float g[7], float x)
{
    int k = 0;
    while (k < 6 && x > g[k + 1])
        k++;
    return k;
}

static void tri_memberships(float x, const float c[7], float mu[7])
{
    memset(mu, 0, 7 * sizeof(float));
    if (x <= c[0]) { mu[0] = 1.0f; return; }
    if (x >= c[6]) { mu[6] = 1.0f; return; }
    int k = segment(c, x);
    float w = (x - c[k]) / (c[k + 1] - c[k]);
    mu[k] = 1.0f - w;
    mu[k + 1] = w;
}

/* Least-squares slope of the last 4 samples spaced CTRL_T, K/s; 0 until full. */
static float rate_update(ctrl_t *c, float y)
{
    if (c->rate_n < 4)
        c->rate_buf[c->rate_n++] = y;
    else
    {
        memmove(c->rate_buf, c->rate_buf + 1, 3 * sizeof(float));
        c->rate_buf[3] = y;
    }
    if (c->rate_n < 4)
        return 0.0f;
    /* t = k*T, mean 1.5T, sum((t-mean)^2) = 5 T^2 */
    static const float d[4] = {-1.5f, -0.5f, 0.5f, 1.5f};
    float s = 0.0f;
    for (int k = 0; k < 4; k++)
        s += d[k] * c->rate_buf[k];
    return s / (5.0f * CTRL_T);
}

/* --- inference ----------------------------------------------------------- */

static float fuzzy_infer(const ctrl_t *c, float en, float dn)
{
    float mu_e[7], mu_d[7], strength[7] = {0};
    tri_memberships(en, c->c_in, mu_e);
    tri_memberships(dn, c->c_in, mu_d);
    for (int i = 0; i < 7; i++)
    {
        if (mu_e[i] == 0.0f)
            continue;
        for (int j = 0; j < 7; j++)
        {
            float f = fminf(mu_e[i], mu_d[j]);
            int k = rule_label(i, j);
            if (f > strength[k])
                strength[k] = f;
        }
    }
    float num = 0.0f, den = 0.0f;
    for (int z = 0; z < FUZZY_N_UNIVERSE; z++)
    {
        float agg = 0.0f;
        for (int k = 0; k < 7; k++)
        {
            float a = fminf(c->fz_out_mf[k][z], strength[k]);
            if (a > agg)
                agg = a;
        }
        num += agg * (-1.0f + 2.0f * (float)z / (FUZZY_N_UNIVERSE - 1));
        den += agg;
    }
    float y = den > 0.0f ? num / den : 0.0f;
    /* theta_out: one gain per side on the defuzzified value (sim/controllers.py). */
    return y * 2.0f * (y < 0.0f ? c->th_out : 1.0f - c->th_out);
}

static float hac_infer(const ctrl_t *c, float en, float dn)
{
    const float *g = c->c_in;
    float xe = clampf(c->th_in + 0.5f * en, g[0], g[6]);
    float xd = clampf(c->th_in + 0.5f * dn, g[0], g[6]);
    int i = xe > g[0] ? segment(g, xe) : 0;
    int j = xd > g[0] ? segment(g, xd) : 0;
    if (i > 5) i = 5;
    if (j > 5) j = 5;
    float wi = (xe - g[i]) / (g[i + 1] - g[i]);
    float wj = (xd - g[j]) / (g[j + 1] - g[j]);
    float (*s)[7] = (float (*)[7])c->hac_surface;
    float y = (1 - wi) * (1 - wj) * s[i][j] + wi * (1 - wj) * s[i + 1][j]
            + (1 - wi) * wj * s[i][j + 1] + wi * wj * s[i + 1][j + 1];
    return 2.0f * (y - c->th_out);
}

/* --- public API ------------------------------------------------------------ */

int ctrl_configure(ctrl_t *c, ctrl_kind_t kind, const float *p, int n)
{
    int rule = kind == CTRL_FUZZY || kind == CTRL_HAC;
    if (kind >= CTRL_COUNT || !(n == ctrl_param_count(kind) || (rule && n == 5)))
        return -1;
    memset(c, 0, sizeof(*c));
    c->kind = kind;
    c->th_in = n == 7 ? p[5] : 0.5f;
    c->th_out = n == 7 ? p[6] : 0.5f;
    c->lo = -2.0f * c->th_in;
    c->hi = 2.0f * (1.0f - c->th_in);
    switch (kind)
    {
    case CTRL_PI:
        c->kp = powf(10.0f, p[0]);
        c->ti = powf(10.0f, p[1]);
        break;
    case CTRL_FUZZY:
    {
        float c_out[7];
        c->ke = powf(10.0f, p[0]); c->kd = powf(10.0f, p[1]); c->ku = powf(10.0f, p[2]);
        power_centers(p[3], c->c_in);
        power_centers(p[4], c_out);
        asymmetric(c->c_in, c->th_in);
        for (int k = 0; k < 7; k++)
        {
            /* Triangles peaking at c_out[k], feet on the neighbours; the end
               labels are half-triangles (edge at the universe boundary). */
            for (int z = 0; z < FUZZY_N_UNIVERSE; z++)
            {
                float x = -1.0f + 2.0f * (float)z / (FUZZY_N_UNIVERSE - 1);
                float rise = k == 0 ? 1.0f
                           : clampf((x - c_out[k - 1]) / (c_out[k] - c_out[k - 1]), 0.0f, 1.0f);
                float fall = k == 6 ? 1.0f
                           : clampf((c_out[k + 1] - x) / (c_out[k + 1] - c_out[k]), 0.0f, 1.0f);
                c->fz_out_mf[k][z] = fminf(rise, fall);
            }
        }
        break;
    }
    case CTRL_HAC:
    {
        float s_out[7];
        c->ke = powf(10.0f, p[0]); c->kd = powf(10.0f, p[1]); c->ku = powf(10.0f, p[2]);
        hedge_semantics(c->th_in, p[3], c->c_in);
        hedge_semantics(c->th_out, p[4], s_out);
        for (int i = 0; i < 7; i++)
            for (int j = 0; j < 7; j++)
                c->hac_surface[i][j] = s_out[rule_label(i, j)];
        break;
    }
    default:
        break;
    }
    return 0;
}

void ctrl_reset(ctrl_t *c, float setpoint)
{
    c->sp = setpoint;
    c->u = 0.0f;
    c->e = c->e1 = c->e2 = 0.0f;
    c->integ = 0.0f;
    c->rate_n = 0;
}

void ctrl_preload(ctrl_t *c, float u0)
{
    u0 = clampf(u0, 0.0f, 1.0f);
    c->u = u0;
    c->integ = u0;   /* PI: output u0 at zero error */
}

float ctrl_update(ctrl_t *c, float y, int new_sample)
{
    switch (c->kind)
    {
    case CTRL_VENDOR:
    {
        /* KP=100, KI=50, KD=10, MAX_OUT=500: the KI term is a 3-sample sum. */
        c->e2 = c->e1;
        c->e1 = c->e;
        c->e = c->sp - y;
        float out = 100.0f * c->e + 50.0f * (c->e + c->e1 + c->e2) + 10.0f * (c->e - c->e1);
        c->u = clampf(out, 0.0f, 500.0f) / 500.0f;
        return c->u;
    }
    case CTRL_PI:
    {
        if (!new_sample)
            return c->u;
        float e = c->sp - y;
        float v = c->kp * e + c->integ;
        c->u = clampf(v, 0.0f, 1.0f);
        c->integ += c->kp * CTRL_T / c->ti * e + (c->u - v) * CTRL_T / c->ti;
        return c->u;
    }
    case CTRL_FUZZY:
    case CTRL_HAC:
    {
        if (!new_sample)
            return c->u;
        float e = c->sp - y;
        float de = -rate_update(c, y);
        float en = clampf(c->ke * e, c->lo, c->hi);
        float dn = clampf(c->kd * de, c->lo, c->hi);
        float f = c->kind == CTRL_FUZZY ? fuzzy_infer(c, en, dn) : hac_infer(c, en, dn);
        c->u = clampf(c->u + c->ku * f, 0.0f, 1.0f);
        return c->u;
    }
    default:
        return 0.0f;
    }
}
