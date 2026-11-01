#include "controllers.h"

#include <math.h>
#include <string.h>

static float clampf(float x, float lo, float hi)
{
    return x < lo ? lo : (x > hi ? hi : x);
}

/* Output label of rule (i, j), both 0..n-1: sat(i + j) counted from the middle label. */
static int rule_label(int i, int j, int n)
{
    int m = (n - 1) / 2;
    int k = (i - m) + (j - m);
    return (k < -m ? -m : (k > m ? m : k)) + m;
}

int ctrl_param_count(ctrl_kind_t kind)
{
    switch (kind)
    {
    case CTRL_VENDOR: return 0;
    case CTRL_PI:     return 2;
    case CTRL_FUZZY:
    case CTRL_HAC:    return 7;
    case CTRL_FUZZY_PURE:
    case CTRL_HAC_PURE: return 6;
    case CTRL_FUZZY_PURE_PI:
    case CTRL_HAC_PURE_PI:
    case CTRL_FUZZY_PURE_PI15:
    case CTRL_HAC_PURE_PI15: return 3;
    case CTRL_HAC_PURE_PI4H:
    case CTRL_FUZZY_PURE_PI4H: return 9;
    default:          return -1;
    }
}

/* --- shared pieces ------------------------------------------------------ */

static void power_centers(float gamma, float *out, int n)
{
    int m = (n - 1) / 2;
    for (int k = 0; k < n; k++)
    {
        float x = (float)(k - m) / (float)m;
        out[k] = (x < 0.0f ? -1.0f : (x > 0.0f ? 1.0f : 0.0f)) * powf(fabsf(x), gamma);
    }
}

/* Stretch symmetric centres on [-1, 1] to [-2 theta, 2 (1 - theta)]. */
static void asymmetric(float c[7], float theta)
{
    for (int k = 0; k < 7; k++)
        c[k] *= c[k] < 0.0f ? 2.0f * theta : 2.0f * (1.0f - theta);
}

/* Centres on [-1, 1] with the middle one moved to 2 theta - 1 and the ends
   kept, returned on [0, 1] (pure FC, as theta places W in HAC). */
static void warp(float *c, float theta, int n)
{
    float z0 = 2.0f * theta - 1.0f;
    for (int k = 0; k < n; k++)
        c[k] = ((c[k] < 0.0f ? z0 + c[k] * (1.0f + z0) : z0 + c[k] * (1.0f - z0)) + 1.0f) * 0.5f;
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

/* All labels with up to `depth` hedges, sorted (sim/controllers.py
   hedge_semantics_deep): each term's fuzziness interval is split by its value
   into its two children; the lower child takes alpha of the interval for a
   term growing away from W, beta otherwise. Returns the next free index. */
static int hedge_node(float left, float len, int up, int depth, float alpha, float *out, int k)
{
    float low = (up ? alpha : 1.0f - alpha) * len;
    float v = left + low;
    if (depth > 0)
        k = hedge_node(left, low, 0, depth - 1, alpha, out, k);
    out[k++] = v;
    if (depth > 0)
        k = hedge_node(v, len - low, 1, depth - 1, alpha, out, k);
    return k;
}

static int hedge_semantics_deep(float theta, float alpha, int depth, float *out)
{
    int k = hedge_node(0.0f, theta, 0, depth, alpha, out, 0);
    out[k++] = theta;
    return hedge_node(theta, 1.0f - theta, 1, depth, alpha, out, k);
}

/* Four hedges, H- = {L, P}, H+ = {M, V} (sim/controllers.py hedge_semantics4):
   mu(L) = a rho_n, mu(P) = a (1 - rho_n), mu(V) = (1 - a) rho_p, mu(M) = (1 - a)(1 - rho_p).
   A term's interval splits at its value into the negative-hedge block (a) and
   the positive one; the stronger hedge lies further from the term. */
static int hedge4_node(float left, float len, int up, int depth, const float mu[4], float a, float *out, int k)
{
    /* mu: L, P, M, V; block order low to high */
    static const int order_up[4] = {0, 1, 2, 3};     /* L, P | M, V */
    static const int order_down[4] = {3, 2, 1, 0};   /* V, M | P, L */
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

/* First index k with g[k] < x <= g[k+1] (numpy searchsorted 'left' minus 1). */
static int segment(const float *g, int n, float x)
{
    int k = 0;
    while (k < n - 1 && x > g[k + 1])
        k++;
    return k;
}

static void tri_memberships(float x, const float *c, int n, float *mu)
{
    memset(mu, 0, (size_t)n * sizeof(float));
    if (x <= c[0]) { mu[0] = 1.0f; return; }
    if (x >= c[n - 1]) { mu[n - 1] = 1.0f; return; }
    int k = segment(c, n, x);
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

/* Mamdani min/max, centroid of the aggregated output on the universe [z0, z1]. */
static float mamdani(const ctrl_t *c, const float *ce, const float *cd, float xe, float xd,
                     float z0, float z1)
{
    int n = c->nl;
    float mu_e[NL_MAX], mu_d[NL_MAX], strength[NL_MAX] = {0};
    tri_memberships(xe, ce, n, mu_e);
    tri_memberships(xd, cd, n, mu_d);
    for (int i = 0; i < n; i++)
    {
        if (mu_e[i] == 0.0f)
            continue;
        for (int j = 0; j < n; j++)
        {
            float f = fminf(mu_e[i], mu_d[j]);
            int k = rule_label(i, j, n);
            if (f > strength[k])
                strength[k] = f;
        }
    }
    float num = 0.0f, den = 0.0f;
    for (int z = 0; z < FUZZY_N_UNIVERSE; z++)
    {
        float agg = 0.0f;
        for (int k = 0; k < n; k++)
        {
            float a = fminf(c->fz_out_mf[k][z], strength[k]);
            if (a > agg)
                agg = a;
        }
        num += agg * (z0 + (z1 - z0) * (float)z / (FUZZY_N_UNIVERSE - 1));
        den += agg;
    }
    return den > 0.0f ? num / den : 0.0f;
}

static float fuzzy_infer(const ctrl_t *c, float en, float dn)
{
    float y = mamdani(c, c->c_in, c->c_in, en, dn, -1.0f, 1.0f);
    /* theta_out: one gain per side on the defuzzified value (sim/controllers.py). */
    return y * 2.0f * (y < 0.0f ? c->th_out : 1.0f - c->th_out);
}

/* Bilinear interpolation of the HAC surface on the node grid (ge, gd); inputs
   beyond the end nodes are held at them. */
static float bilinear(const ctrl_t *c, const float *ge, const float *gd, float xe, float xd)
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
    return (1 - wi) * (1 - wj) * s[i][j] + wi * (1 - wj) * s[i + 1][j]
         + (1 - wi) * wj * s[i][j + 1] + wi * wj * s[i + 1][j + 1];
}

static float hac_infer(const ctrl_t *c, float en, float dn)
{
    float y = bilinear(c, c->c_in, c->c_in, c->th_in + 0.5f * en, c->th_in + 0.5f * dn);
    return 2.0f * (y - c->th_out);
}

/* Output MFs: triangles peaking at c_out[k] on the universe [z0, z1], feet on the
   neighbours; the end labels are half-triangles that stop at their centre (at the
   universe boundary when the centre is on it, inside it for the four-hedge
   semantics), as FuzzyMamdaniPI._out_mf. The 1e-6 margin keeps a centre that
   rounds just off the boundary from dropping the first or last universe point. */
static void output_mfs(ctrl_t *c, const float *c_out, float z0, float z1)
{
    int n = c->nl;
    for (int k = 0; k < n; k++)
        for (int z = 0; z < FUZZY_N_UNIVERSE; z++)
        {
            float x = z0 + (z1 - z0) * (float)z / (FUZZY_N_UNIVERSE - 1);
            float rise = k == 0 ? (x >= c_out[0] - 1e-6f ? 1.0f : 0.0f)
                       : clampf((x - c_out[k - 1]) / (c_out[k] - c_out[k - 1]), 0.0f, 1.0f);
            float fall = k == n - 1 ? (x <= c_out[n - 1] + 1e-6f ? 1.0f : 0.0f)
                       : clampf((c_out[k + 1] - x) / (c_out[k + 1] - c_out[k]), 0.0f, 1.0f);
            c->fz_out_mf[k][z] = fminf(rise, fall);
        }
}

/* HAC rule surface: the output label's semantic value for every rule. */
static void fill_surface(ctrl_t *c, const float *s_out)
{
    for (int i = 0; i < c->nl; i++)
        for (int j = 0; j < c->nl; j++)
            c->hac_surface[i][j] = s_out[rule_label(i, j, c->nl)];
}

/* --- public API ------------------------------------------------------------ */

int ctrl_configure(ctrl_t *c, ctrl_kind_t kind, const float *p, int n)
{
    int rule = kind == CTRL_FUZZY || kind == CTRL_HAC;
    if (kind >= CTRL_COUNT || !(n == ctrl_param_count(kind) || (rule && n == 5)))
        return -1;
    memset(c, 0, sizeof(*c));
    c->kind = kind;
    c->nl = kind == CTRL_FUZZY_PURE_PI15 || kind == CTRL_HAC_PURE_PI15 ? 15
          : kind == CTRL_HAC_PURE_PI4H || kind == CTRL_FUZZY_PURE_PI4H ? 11 : 7;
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
        power_centers(p[3], c->c_in, 7);
        power_centers(p[4], c_out, 7);
        asymmetric(c->c_in, c->th_in);
        output_mfs(c, c_out, -1.0f, 1.0f);
        break;
    }
    case CTRL_FUZZY_PURE:
    {
        float c_out[7];
        power_centers(p[1], c->c_in, 7);
        warp(c->c_in, p[0], 7);
        power_centers(p[3], c->c_d, 7);
        warp(c->c_d, p[2], 7);
        power_centers(p[5], c_out, 7);
        warp(c_out, p[4], 7);
        output_mfs(c, c_out, 0.0f, 1.0f);
        break;
    }
    case CTRL_FUZZY_PURE_PI:
    case CTRL_FUZZY_PURE_PI15:
    {
        float c_out[NL_MAX];
        power_centers(p[0], c->c_in, c->nl);
        warp(c->c_in, -PPI_E_MIN / (PPI_E_MAX - PPI_E_MIN), c->nl);
        power_centers(p[1], c->c_d, c->nl);
        warp(c->c_d, -PPI_D_MIN / (PPI_D_MAX - PPI_D_MIN), c->nl);
        power_centers(p[2], c_out, c->nl);
        warp(c_out, 0.5f, c->nl);
        output_mfs(c, c_out, 0.0f, 1.0f);
        break;
    }
    case CTRL_FUZZY_PURE_PI4H:
    {
        float c_out[NL_MAX];
        hedge_semantics4(-PPI_E_MIN / (PPI_E_MAX - PPI_E_MIN), p[0], p[1], p[2], c->c_in);
        hedge_semantics4(-PPI_D_MIN / (PPI_D_MAX - PPI_D_MIN), p[3], p[4], p[5], c->c_d);
        hedge_semantics4(0.5f, p[6], p[7], p[8], c_out);
        output_mfs(c, c_out, 0.0f, 1.0f);
        break;
    }
    case CTRL_HAC_PURE_PI4H:
    {
        float s_out[NL_MAX];
        hedge_semantics4(0.5f, p[0], p[1], p[2], c->c_in);
        hedge_semantics4(0.5f, p[3], p[4], p[5], c->c_d);
        hedge_semantics4(0.5f, p[6], p[7], p[8], s_out);
        fill_surface(c, s_out);
        break;
    }
    case CTRL_HAC_PURE_PI:
    case CTRL_HAC_PURE_PI15:
    {
        float s_out[NL_MAX];
        int depth = c->nl == 15 ? 2 : 1;
        hedge_semantics_deep(-PPI_E_MIN / (PPI_E_MAX - PPI_E_MIN), p[0], depth, c->c_in);
        hedge_semantics_deep(-PPI_D_MIN / (PPI_D_MAX - PPI_D_MIN), p[1], depth, c->c_d);
        hedge_semantics_deep(0.5f, p[2], depth, s_out);
        fill_surface(c, s_out);
        break;
    }
    case CTRL_HAC_PURE:
    {
        float s_out[7];
        hedge_semantics(p[0], p[1], c->c_in);
        hedge_semantics(p[2], p[3], c->c_d);
        hedge_semantics(p[4], p[5], s_out);
        fill_surface(c, s_out);
        break;
    }
    case CTRL_HAC:
    {
        float s_out[7];
        c->ke = powf(10.0f, p[0]); c->kd = powf(10.0f, p[1]); c->ku = powf(10.0f, p[2]);
        hedge_semantics(c->th_in, p[3], c->c_in);
        hedge_semantics(c->th_out, p[4], s_out);
        fill_surface(c, s_out);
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
    if (c->kind == CTRL_FUZZY_PURE || c->kind == CTRL_HAC_PURE)
        return;   /* positional: u carries no state */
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
    case CTRL_FUZZY_PURE:
    case CTRL_HAC_PURE:
    {
        if (!new_sample)
            return c->u;
        float e = c->sp - y;
        float de = -rate_update(c, y);
        float xe = clampf((e + PURE_E_RANGE) / (2.0f * PURE_E_RANGE), 0.0f, 1.0f);
        float xd = clampf((de + PURE_D_RANGE) / (2.0f * PURE_D_RANGE), 0.0f, 1.0f);
        float f = c->kind == CTRL_FUZZY_PURE ? mamdani(c, c->c_in, c->c_d, xe, xd, 0.0f, 1.0f)
                                             : bilinear(c, c->c_in, c->c_d, xe, xd);
        c->u = clampf(f, 0.0f, 1.0f);
        return c->u;
    }
    case CTRL_HAC_PURE_PI4H:
    {
        if (!new_sample)
            return c->u;
        float e = c->sp - y;
        if (fabsf(e) > 0.20f)
            c->e1 = 0.0f;
        else if (fabsf(e) > 0.05f)
        {
            float sgn = e > 0.0f ? 1.0f : -1.0f;
            c->e1 = c->e1 * sgn > 0.0f ? clampf(c->e1 + sgn, -8.0f, 8.0f) : sgn;
        }
        int unidir = fabsf(e) <= 0.20f && fabsf(e) > 0.05f && fabsf(c->e1) >= 5.5f;
        float xe = clampf((e + PURE_E_RANGE) / (2.0f * PURE_E_RANGE), 0.0f, 1.0f);
        float si = 2.0f * bilinear(c, c->c_in, c->c_d, xe, 0.5f) - 1.0f;
        float sp = 2.0f * bilinear(c, c->c_in, c->c_d, 0.5f, xe) - 1.0f;
        float d_i = (unidir ? 1.5f : 1.0f) * si;
        float u_p = unidir ? 0.0f : 2.0f * sp;
        float v = u_p + c->integ;
        c->u = clampf(v, 0.0f, 1.0f);
        float w = clampf(v + d_i, 0.0f, 1.0f);
        c->integ = clampf(w - u_p, 0.0f, 1.0f);
        return c->u;
    }
    case CTRL_FUZZY_PURE_PI:
    case CTRL_HAC_PURE_PI:
    case CTRL_FUZZY_PURE_PI15:
    case CTRL_HAC_PURE_PI15:
    case CTRL_FUZZY_PURE_PI4H:
    {
        if (!new_sample)
            return c->u;
        float e = c->sp - y;
        float de = -rate_update(c, y);
        float xe = clampf((e - PPI_E_MIN) / (PPI_E_MAX - PPI_E_MIN), 0.0f, 1.0f);
        float xd = clampf((de - PPI_D_MIN) / (PPI_D_MAX - PPI_D_MIN), 0.0f, 1.0f);
        int fuzzy = c->kind == CTRL_FUZZY_PURE_PI || c->kind == CTRL_FUZZY_PURE_PI15
                 || c->kind == CTRL_FUZZY_PURE_PI4H;
        float f = fuzzy ? mamdani(c, c->c_in, c->c_d, xe, xd, 0.0f, 1.0f)
                        : bilinear(c, c->c_in, c->c_d, xe, xd);
        c->u = clampf(c->u + PPI_DU * (2.0f * f - 1.0f), 0.0f, 1.0f);
        return c->u;
    }
    default:
        return 0.0f;
    }
}
