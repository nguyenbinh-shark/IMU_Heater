"""Heater controllers. Each one outputs u in [0, 1] = fraction of the heater
power cap; plant.heater_power turns u into a duty (with or without battery FF).

Event-driven controllers act only when the BMI088 register refreshes
(every 1.28 s). The vendor baseline acts on every call, like the vendor task
that runs on every IMU data-ready interrupt while the temperature is held.
"""
from collections import deque

import numpy as np

T_CTRL = 1.28  # s, one BMI088 temperature update


class RateEstimator:
    """Least-squares slope of the last n measurements, in K/s. A plain
    first difference is useless here: with 0.125 K steps every 1.28 s it is
    mostly zero with occasional +-0.1 K/s spikes."""

    def __init__(self, n: int = 4, period: float = T_CTRL):
        self.n = n
        self.buf = deque(maxlen=n)
        k = np.arange(n) * period
        self.w = (k - k.mean()) / np.sum((k - k.mean()) ** 2)

    def reset(self):
        self.buf.clear()

    def update(self, y: float) -> float:
        self.buf.append(y)
        if len(self.buf) < self.n:
            return 0.0
        return float(self.w @ np.fromiter(self.buf, float, self.n))


class Controller:
    name = "base"
    every_call = False

    def reset(self, setpoint: float):
        self.sp = setpoint

    def preload(self, u0: float):
        """Bumpless start at output u0 (firmware fast start). No-op for
        controllers whose output carries no state, like the vendor P loop."""


class VendorBaseline(Controller):
    """CtrBoard-H7_IMU_TempCtrl/App/imu_temp_ctrl.c, verbatim structure:
    out = KP*e + KI*(e + e1 + e2) + KD*(e - e1), clamped to [0, MAX_OUT].
    The KI term is a 3-sample sum, not an integral, so this is P control
    with Kp_eff = KP + 3*KI and a steady-state offset."""

    name = "Vendor"
    every_call = True
    KP, KI, KD, MAX_OUT = 100.0, 50.0, 10.0, 500.0

    def reset(self, setpoint):
        super().reset(setpoint)
        self.e = self.e1 = self.e2 = 0.0

    def update(self, y, new_sample):
        self.e2, self.e1 = self.e1, self.e
        self.e = self.sp - y
        out = self.KP * self.e + self.KI * (self.e + self.e1 + self.e2) + self.KD * (self.e - self.e1)
        return min(max(out, 0.0), self.MAX_OUT) / self.MAX_OUT


class PIController(Controller):
    """Positional PI with back-calculation anti-windup (Tt = Ti).
    params: [log10 Kp (1/K), log10 Ti (s)]"""

    name = "PI"
    bounds = [(-3.0, 1.0), (0.0, 3.5)]

    def __init__(self, params):
        self.kp, self.ti = 10 ** params[0], 10 ** params[1]

    def reset(self, setpoint):
        super().reset(setpoint)
        self.i = 0.0
        self.u = 0.0

    def preload(self, u0):
        self.u = self.i = min(max(u0, 0.0), 1.0)

    def update(self, y, new_sample):
        if not new_sample:
            return self.u
        e = self.sp - y
        v = self.kp * e + self.i
        self.u = min(max(v, 0.0), 1.0)
        self.i += self.kp * T_CTRL / self.ti * e + (self.u - v) * T_CTRL / self.ti
        return self.u


class _IncrementalRuleController(Controller):
    """Shared PI-type (velocity form) skeleton for Fuzzy and HAC:
    en = sat(Ke*e), dn = sat(Kd*de/dt), u += Ku * f(en, dn), u in [0, 1].
    Clamping the accumulated u is the anti-windup. Rule table is the standard
    7x7 Macvicar-Whelan PI table: output label = sat(i + j).

    Optional asymmetry theta_in, theta_out (params 5 and 6, default 0.5): the
    neutral label W sits at theta on [0, 1], so the negative side spans
    [-2 theta, 0] and the positive side [0, 2 (1 - theta)] in normalised
    units. Zero error stays on W and maps to zero output; heating (e > 0) and
    letting cool (e < 0) get different reach and resolution."""

    def __init__(self, params):
        self.ke, self.kd, self.ku = 10 ** params[0], 10 ** params[1], 10 ** params[2]
        self.th_in, self.th_out = (params[5], params[6]) if len(params) >= 7 else (0.5, 0.5)
        self.lo, self.hi = -2.0 * self.th_in, 2.0 * (1.0 - self.th_in)
        self.rate = RateEstimator()

    def reset(self, setpoint):
        super().reset(setpoint)
        self.rate.reset()
        self.u = 0.0

    def preload(self, u0):
        self.u = min(max(u0, 0.0), 1.0)

    def update(self, y, new_sample):
        if not new_sample:
            return self.u
        e = self.sp - y
        de = -self.rate.update(y)  # d(sp - y)/dt
        en = min(max(self.ke * e, self.lo), self.hi)
        dn = min(max(self.kd * de, self.lo), self.hi)
        self.u = min(max(self.u + self.ku * self.infer(en, dn), 0.0), 1.0)
        return self.u


def _rule_table(n):
    """MacVicar-Whelan table for n labels: output label = sat(i + j), indices from the middle."""
    m = (n - 1) // 2
    k = np.arange(-m, m + 1)
    return np.clip(np.add.outer(k, k), -m, m) + m


_RULE = _rule_table(7)  # label index 0..6


def _power_centers(gamma: float, n: int = 7):
    m = (n - 1) // 2
    k = np.arange(-m, m + 1) / m
    return np.sign(k) * np.abs(k) ** gamma


def _asymmetric(c, theta):
    """Stretch symmetric centres on [-1, 1] to [-2 theta, 2 (1 - theta)]."""
    return np.where(c < 0, c * 2.0 * theta, c * 2.0 * (1.0 - theta))


def _tri_memberships(x: float, centers):
    """Triangular partition of unity over sorted centers, shoulders at the ends."""
    mu = np.zeros(len(centers))
    if x <= centers[0]:
        mu[0] = 1.0
    elif x >= centers[-1]:
        mu[-1] = 1.0
    else:
        k = int(np.searchsorted(centers, x) - 1)
        w = (x - centers[k]) / (centers[k + 1] - centers[k])
        mu[k], mu[k + 1] = 1.0 - w, w
    return mu


class FuzzyMamdaniPI(_IncrementalRuleController):
    """Mamdani FLC: triangular MFs, min AND, min implication, max aggregation,
    centroid defuzzification on a 201-point output universe.
    params: [log10 Ke, log10 Kd, log10 Ku, gamma_in, gamma_out, theta_in, theta_out];
    gamma = 1 gives uniform labels, gamma > 1 packs labels near zero (finer action
    near setpoint); theta stretches the two sides apart as in HAC (5 parameters:
    theta = 0.5, symmetric)."""

    name = "Fuzzy"
    bounds = [(-2.0, 1.5), (-2.0, 3.0), (-3.0, 0.0), (0.25, 3.0), (0.25, 3.0), (0.05, 0.95), (0.05, 0.95)]
    N_UNIVERSE = 201

    def __init__(self, params):
        super().__init__(params)
        self.c_in = _asymmetric(_power_centers(params[3]), self.th_in)
        # Output MFs stay symmetric on [-1, 1]: a lopsided triangle's centroid is
        # off its peak, so W would no longer give zero. theta_out scales the
        # defuzzified value instead, one gain per side (as HAC's output mapping).
        c_out = _power_centers(params[4])
        z = np.linspace(-1.0, 1.0, self.N_UNIVERSE)
        self.z = z
        self.out_mf = np.array([self._out_mf(z, c_out, k) for k in range(7)])

    @staticmethod
    def _out_mf(z, c, k):
        left = c[k - 1] if k > 0 else c[k] - 1e-9
        right = c[k + 1] if k < len(c) - 1 else c[k] + 1e-9
        rise = np.clip((z - left) / (c[k] - left), 0, 1)
        fall = np.clip((right - z) / (right - c[k]), 0, 1)
        return np.minimum(rise, fall)

    def infer(self, en, dn):
        mu_e = _tri_memberships(en, self.c_in)
        mu_d = _tri_memberships(dn, self.c_in)
        fire = np.minimum.outer(mu_e, mu_d)
        strength = np.zeros(7)
        np.maximum.at(strength, _RULE.ravel(), fire.ravel())
        agg = np.max(np.minimum(self.out_mf, strength[:, None]), axis=0)
        s = agg.sum()
        y = float(agg @ self.z / s) if s > 0 else 0.0
        return y * 2.0 * (self.th_out if y < 0 else 1.0 - self.th_out)


def hedge_semantics(theta: float, alpha: float):
    """Semantically quantifying mapping for {Vc-, c-, Lc-, W, Lc+, c+, Vc+}
    with hedges L (mu = alpha) and V (mu = beta = 1 - alpha):
      v(c-) = beta*theta,               v(c+) = theta + alpha*(1 - theta)
      v(Vc-) = v(c-) - alpha*beta*theta, v(Lc-) = v(c-) + alpha^2*theta
      v(Lc+) = v(c+) - alpha^2*(1-theta), v(Vc+) = v(c+) + alpha*beta*(1-theta)
    alpha = theta = 0.5 gives the uniform grid 1/8 .. 7/8."""
    beta = 1.0 - alpha
    cm, cp = beta * theta, theta + alpha * (1 - theta)
    return np.array([
        cm - alpha * beta * theta,
        cm,
        cm + alpha * alpha * theta,
        theta,
        cp - alpha * alpha * (1 - theta),
        cp,
        cp + alpha * beta * (1 - theta),
    ])


def hedge_semantics_deep(theta: float, alpha: float, depth: int):
    """Semantic values of every label with up to `depth` hedges, sorted:
    2 (2^(depth+1) - 1) + 1 labels (depth 1: the 7 of hedge_semantics).

    Each term x owns a fuzziness interval of length fm(x) (fm(c-) = theta,
    fm(h x) = mu(h) fm(x)); its two children L x and V x split it, and v(x)
    is the split point. V strengthens and L weakens whatever term it acts on,
    so below v(x) lies the child that moves towards W for a term that increases
    away from W (L x), or the one that moves away from W otherwise (V x). That
    puts the lower child of any term at alpha (if the term grows upwards) or
    beta of its interval, and makes the lower child a "decreasing" term and the
    upper child an "increasing" one."""
    beta = 1.0 - alpha

    def node(left, length, up, d):
        low = (alpha if up else beta) * length
        v = left + low
        if d == 0:
            return [v]
        return node(left, low, False, d - 1) + [v] + node(v, length - low, True, d - 1)

    return np.array(node(0.0, theta, False, depth) + [theta] + node(theta, 1.0 - theta, True, depth))


def hedge_semantics4(theta: float, a: float, rho_n: float, rho_p: float, depth: int = 1):
    """Semantic values with four hedges, H- = {L, P} (Little, Possibly) and
    H+ = {M, V} (More, Very): mu(L) = a rho_n, mu(P) = a (1 - rho_n),
    mu(V) = (1 - a) rho_p, mu(M) = (1 - a)(1 - rho_p), summing to 1.

    As in hedge_semantics_deep, a term's fuzziness interval is split by its value
    into the negative-hedge block (length a fm(x)) and the positive one
    (1 - a); within a block the stronger hedge lies further from the term:
    for a term growing away from W, L x < P x < x < M x < V x, mirrored otherwise.
    With mu(P) = mu(M) = 0 this is the two-hedge algebra. Depth 1: 11 labels."""
    b = 1.0 - a
    mu = {"L": a * rho_n, "P": a * (1.0 - rho_n), "M": b * (1.0 - rho_p), "V": b * rho_p}

    def node(left, length, up, d):
        v = left + (a if up else b) * length
        if d == 0:
            return [v]
        lower, upper = (("L", "P"), ("M", "V")) if up else (("V", "M"), ("P", "L"))
        out, pos = [], left
        for h in lower:
            out += node(pos, mu[h] * length, False, d - 1)
            pos += mu[h] * length
        out.append(v)
        for h in upper:
            out += node(pos, mu[h] * length, True, d - 1)
            pos += mu[h] * length
        return out

    return np.array(node(0.0, theta, False, depth) + [theta] + node(theta, 1.0 - theta, True, depth))


class HACPI(_IncrementalRuleController):
    """Hedge-algebra controller: inputs mapped linearly to [0, 1] with zero on
    W = theta_in, rule table quantified to a semantic surface, output by
    bilinear interpolation on it, read back with zero on W = theta_out.
    params: [log10 Ke, log10 Kd, log10 Ku, alpha_in, alpha_out, theta_in, theta_out]
    (5 parameters: theta = 0.5, symmetric). theta = fm(c-) is the fuzziness of
    the negative generator, so theta != 0.5 makes the two sides unequal."""

    name = "HAC"
    bounds = [(-2.0, 1.5), (-2.0, 3.0), (-3.0, 0.0), (0.02, 0.98), (0.02, 0.98), (0.05, 0.95), (0.05, 0.95)]

    def __init__(self, params):
        super().__init__(params)
        self.s_in = hedge_semantics(self.th_in, params[3])
        self.surface = hedge_semantics(self.th_out, params[4])[_RULE]

    def infer(self, en, dn):
        g = self.s_in
        y = _bilinear(g, g, self.surface, self.th_in + en / 2, self.th_in + dn / 2)
        return 2.0 * (y - self.th_out)


def _bilinear(ge, gd, s, xe, xd):
    """Bilinear interpolation of the n x n surface s on the node grid (ge, gd);
    inputs beyond the end nodes are held at them."""
    xe = min(max(xe, ge[0]), ge[-1])
    xd = min(max(xd, gd[0]), gd[-1])
    i = min(int(np.searchsorted(ge, xe) - 1), len(ge) - 2) if xe > ge[0] else 0
    j = min(int(np.searchsorted(gd, xd) - 1), len(gd) - 2) if xd > gd[0] else 0
    wi = (xe - ge[i]) / (ge[i + 1] - ge[i])
    wj = (xd - gd[j]) / (gd[j + 1] - gd[j])
    return ((1 - wi) * (1 - wj) * s[i, j] + wi * (1 - wj) * s[i + 1, j]
            + (1 - wi) * wj * s[i, j + 1] + wi * wj * s[i + 1, j + 1])


class _PureRuleController(Controller):
    """Positional, gain-free ("pure") rule controller: u = f(e, de/dt).

    The error and its rate enter through FIXED physical reference domains,
    e in [-E_RANGE, E_RANGE] K and de/dt in [-D_RANGE, D_RANGE] K/s, mapped
    linearly onto [0, 1]; the output on [0, 1] IS u. Nothing scales the signals,
    so tuning can only reshape each variable's partition, i.e. the control
    surface (6 parameters, a pair per variable). There is no integral action:
    a load change (air, ambient) leaves a steady offset."""

    E_RANGE = 15.0   # K: a cold start at 25 degC to 40 degC
    D_RANGE = 3.0    # K/s: about the fastest rise at the power cap

    def __init__(self, params):
        self.rate = RateEstimator()

    def reset(self, setpoint):
        super().reset(setpoint)
        self.rate.reset()
        self.u = 0.0

    def update(self, y, new_sample):
        if not new_sample:
            return self.u
        e = self.sp - y
        de = -self.rate.update(y)  # d(sp - y)/dt
        xe = min(max((e + self.E_RANGE) / (2.0 * self.E_RANGE), 0.0), 1.0)
        xd = min(max((de + self.D_RANGE) / (2.0 * self.D_RANGE), 0.0), 1.0)
        self.u = min(max(self.infer(xe, xd), 0.0), 1.0)
        return self.u


class HACPure(_PureRuleController):
    """Pure HAC: each of e, de/dt and u has its own hedge algebra, theta = fm(c-)
    places W and alpha = mu(L) spreads the hedged labels. The same 7 x 7 rule
    table, quantified to a semantic surface, bilinear interpolation.
    params: [theta_e, alpha_e, theta_d, alpha_d, theta_u, alpha_u]"""

    name = "HACpure"
    bounds = [(0.05, 0.95), (0.02, 0.98)] * 3

    def __init__(self, params):
        super().__init__(params)
        self.s_e = hedge_semantics(params[0], params[1])
        self.s_d = hedge_semantics(params[2], params[3])
        self.surface = hedge_semantics(params[4], params[5])[_RULE]

    def infer(self, xe, xd):
        return _bilinear(self.s_e, self.s_d, self.surface, xe, xd)


def _warp(c, theta):
    """Centres on [-1, 1] with the middle one moved to 2 theta - 1 and the ends kept,
    as theta places W in HAC; returned on [0, 1]."""
    z0 = 2.0 * theta - 1.0
    return (np.where(c < 0, z0 + c * (1.0 + z0), z0 + c * (1.0 - z0)) + 1.0) / 2.0


class FuzzyPure(_PureRuleController):
    """Pure Mamdani FC, the counterpart of HACPure: fixed domains, the same rule
    table, triangular partitions whose middle label sits at theta and whose
    labels gather towards it for gamma > 1; min/max, centroid on [0, 1] = u.
    params: [theta_e, gamma_e, theta_d, gamma_d, theta_u, gamma_u]"""

    name = "Fuzzypure"
    bounds = [(0.05, 0.95), (0.25, 3.0)] * 3
    N_UNIVERSE = 201

    def __init__(self, params):
        super().__init__(params)
        self.c_e = _warp(_power_centers(params[1]), params[0])
        self.c_d = _warp(_power_centers(params[3]), params[2])
        c_u = _warp(_power_centers(params[5]), params[4])
        self.z = np.linspace(0.0, 1.0, self.N_UNIVERSE)
        self.out_mf = np.array([FuzzyMamdaniPI._out_mf(self.z, c_u, k) for k in range(7)])

    def infer(self, xe, xd):
        fire = np.minimum.outer(_tri_memberships(xe, self.c_e), _tri_memberships(xd, self.c_d))
        strength = np.zeros(7)
        np.maximum.at(strength, _RULE.ravel(), fire.ravel())
        agg = np.max(np.minimum(self.out_mf, strength[:, None]), axis=0)
        s = agg.sum()
        return float(agg @ self.z / s) if s > 0 else 0.0


class _PurePIController(Controller):
    """Incremental (PI-type), gain-free rule controller: u += du(e, de/dt).

    Fixed physical reference domains map linearly onto [0, 1]:
    e in [E_MIN, E_MAX] K, de/dt in [D_MIN, D_MAX] K/s, and the output [0, 1]
    onto du in [-DU, DU] per sensor update. The domains are asymmetric because
    the heater only heats: a cold start is a large positive error and a fast
    rise a large negative rate, while overshoot and natural cooling stay small.
    Zero error, zero rate and zero du sit exactly on W, so each theta is fixed
    by its domain (theta = share of the domain below zero) and the steady state
    is offset-free (internal model principle: the sum over updates is the
    integrator). Only the hedges are tuned: 3 parameters, one per variable."""

    E_MIN, E_MAX = -5.0, 15.0    # K
    D_MIN, D_MAX = -3.0, 1.0     # K/s: fastest rise at the power cap, natural cooling
    DU = 1.0                     # full power range in one update
    TH_E = -E_MIN / (E_MAX - E_MIN)
    TH_D = -D_MIN / (D_MAX - D_MIN)
    TH_U = 0.5

    def __init__(self, params):
        self.rate = RateEstimator()

    def reset(self, setpoint):
        super().reset(setpoint)
        self.rate.reset()
        self.u = 0.0

    def preload(self, u0):
        self.u = min(max(u0, 0.0), 1.0)

    def update(self, y, new_sample):
        if not new_sample:
            return self.u
        e = self.sp - y
        de = -self.rate.update(y)  # d(sp - y)/dt
        xe = min(max((e - self.E_MIN) / (self.E_MAX - self.E_MIN), 0.0), 1.0)
        xd = min(max((de - self.D_MIN) / (self.D_MAX - self.D_MIN), 0.0), 1.0)
        du = self.DU * (2.0 * self.infer(xe, xd) - 1.0)
        self.u = min(max(self.u + du, 0.0), 1.0)
        return self.u


class HACPurePI(_PurePIController):
    """Pure incremental HAC. params: [alpha_e, alpha_d, alpha_u]; thetas from the
    domains. DEPTH hedges per label: 1 gives 7 labels, 2 gives 15 (finer near W
    with the same 3 parameters)."""

    name = "HACpurePI"
    bounds = [(0.02, 0.98)] * 3
    DEPTH = 1

    def __init__(self, params):
        super().__init__(params)
        self.s_e = hedge_semantics_deep(self.TH_E, params[0], self.DEPTH)
        self.s_d = hedge_semantics_deep(self.TH_D, params[1], self.DEPTH)
        s_u = hedge_semantics_deep(self.TH_U, params[2], self.DEPTH)
        self.surface = s_u[_rule_table(len(s_u))]

    def infer(self, xe, xd):
        return _bilinear(self.s_e, self.s_d, self.surface, xe, xd)


class FuzzyPurePI(_PurePIController):
    """Pure incremental Mamdani FC, the counterpart of HACPurePI: N_LABELS label
    centres warped so ZE sits at the domain's zero (theta), gamma gathers them
    towards it. params: [gamma_e, gamma_d, gamma_u]"""

    name = "FuzzypurePI"
    bounds = [(0.25, 3.0)] * 3
    N_UNIVERSE = 201
    N_LABELS = 7

    def __init__(self, params):
        super().__init__(params)
        n = self.N_LABELS
        self.c_e = _warp(_power_centers(params[0], n), self.TH_E)
        self.c_d = _warp(_power_centers(params[1], n), self.TH_D)
        c_u = _warp(_power_centers(params[2], n), self.TH_U)
        self.z = np.linspace(0.0, 1.0, self.N_UNIVERSE)
        self.out_mf = np.array([FuzzyMamdaniPI._out_mf(self.z, c_u, k) for k in range(n)])
        self.rule = _rule_table(n)

    def infer(self, xe, xd):
        fire = np.minimum.outer(_tri_memberships(xe, self.c_e), _tri_memberships(xd, self.c_d))
        strength = np.zeros(self.N_LABELS)
        np.maximum.at(strength, self.rule.ravel(), fire.ravel())
        agg = np.max(np.minimum(self.out_mf, strength[:, None]), axis=0)
        s = agg.sum()
        return float(agg @ self.z / s) if s > 0 else 0.0


class HACPurePI15(HACPurePI):
    """HACPurePI with two hedge levels: 15 labels per variable."""
    name = "HACpurePI15"
    DEPTH = 2


class HACPurePI4H_V1(_PurePIController):
    """Legacy velocity-form 4-hedge HAC (asymmetric [-5, 15] K / [-3, 1] K/s domains,
    4-sample LS4 rate filter, pure velocity clamping). Preserved for historical replay."""

    name = "HACpurePI4H_V1"
    bounds = [(0.02, 0.98)] * 9

    def __init__(self, params):
        super().__init__(params)
        self.s_e = hedge_semantics4(self.TH_E, *params[0:3])
        self.s_d = hedge_semantics4(self.TH_D, *params[3:6])
        s_u = hedge_semantics4(self.TH_U, *params[6:9])
        self.surface = s_u[_rule_table(len(s_u))]

    def infer(self, xe, xd):
        return _bilinear(self.s_e, self.s_d, self.surface, xe, xd)


class HACPurePI4H(Controller):
    """Symmetric Anti-Windup Dual-Slice 4-Hedge Semantic P+I HAC:
    11 labels per variable on symmetric [-15, 15] K domain (theta = 0.5).
    Evaluates the integral semantic slice dI(e) = 2*bilinear(s_I, s_P, S, xe, 0.5) - 1
    and the proportional semantic slice u_P(e) = 2*bilinear(s_I, s_P, S, 0.5, xe) - 1
    on the 11x11 rule surface with back-calculation anti-windup.
    params: [a, rho_n, rho_p] for integral grid, proportional grid, and output grid (9)."""

    name = "HACpurePI4H"
    bounds = [(0.02, 0.98)] * 9
    E_RANGE = 15.0

    def __init__(self, params):
        self.s_e = hedge_semantics4(0.5, *params[0:3])
        self.s_d = hedge_semantics4(0.5, *params[3:6])
        s_u = hedge_semantics4(0.5, *params[6:9])
        self.surface = s_u[_rule_table(len(s_u))]
        self.integ = 0.0
        self.e1 = 0.0

    def reset(self, setpoint):
        super().reset(setpoint)
        self.u = 0.0
        self.integ = 0.0
        self.e1 = 0.0

    def preload(self, u0):
        u0 = min(max(u0, 0.0), 1.0)
        self.u = u0
        self.integ = u0

    def update(self, y, new_sample):
        if not new_sample:
            return self.u
        e = self.sp - y
        if abs(e) > 0.20:
            self.e1 = 0.0
        elif abs(e) > 0.05:
            sgn = 1.0 if e > 0.0 else -1.0
            self.e1 = min(max(self.e1 + sgn, -8.0), 8.0) if self.e1 * sgn > 0.0 else sgn
        unidir = 0.05 < abs(e) <= 0.20 and abs(self.e1) >= 5.5
        xe = min(max((e + self.E_RANGE) / (2.0 * self.E_RANGE), 0.0), 1.0)
        si = 2.0 * _bilinear(self.s_e, self.s_d, self.surface, xe, 0.5) - 1.0
        sp = 2.0 * _bilinear(self.s_e, self.s_d, self.surface, 0.5, xe) - 1.0
        d_i = (1.5 if unidir else 1.0) * si
        u_p = 0.0 if unidir else 2.0 * sp
        v = u_p + self.integ
        self.u = min(max(v, 0.0), 1.0)
        w = min(max(v + d_i, 0.0), 1.0)
        self.integ = min(max(w - u_p, 0.0), 1.0)
        return self.u


class FuzzyPurePI15(FuzzyPurePI):
    """FuzzyPurePI with 15 membership functions per variable."""
    name = "FuzzypurePI15"
    N_LABELS = 15


class FuzzyPurePI4H(FuzzyPurePI):
    """Mamdani counterpart of HACPurePI4H with the SAME 9 parameters: its 11 label
    centres per variable are the four-hedge semantic values, so FC and HAC share
    partition, rule table and domains and differ only in the reasoning
    (min/max/centroid against interpolation on the semantic surface)."""

    name = "FuzzypurePI4H"
    bounds = [(0.02, 0.98)] * 9
    N_LABELS = 11

    def __init__(self, params):
        _PurePIController.__init__(self, params)
        self.c_e = hedge_semantics4(self.TH_E, *params[0:3])
        self.c_d = hedge_semantics4(self.TH_D, *params[3:6])
        c_u = hedge_semantics4(self.TH_U, *params[6:9])
        self.z = np.linspace(0.0, 1.0, self.N_UNIVERSE)
        self.out_mf = np.array([FuzzyMamdaniPI._out_mf(self.z, c_u, k) for k in range(self.N_LABELS)])
        self.rule = _rule_table(self.N_LABELS)


# Order matters: firmware CTRL ids are 1 + the position here (bench/protocol.py).
TUNABLE = {"PI": PIController, "Fuzzy": FuzzyMamdaniPI, "HAC": HACPI,
           "Fuzzypure": FuzzyPure, "HACpure": HACPure,
           "FuzzypurePI": FuzzyPurePI, "HACpurePI": HACPurePI,
           "FuzzypurePI15": FuzzyPurePI15, "HACpurePI15": HACPurePI15,
           "HACpurePI4H": HACPurePI4H, "FuzzypurePI4H": FuzzyPurePI4H}
