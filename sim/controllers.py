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
    bounds = [(-2.0, 1.0), (0.5, 3.0)]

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


_RULE = np.clip(np.add.outer(np.arange(-3, 4), np.arange(-3, 4)), -3, 3) + 3  # label index 0..6


def _power_centers(gamma: float):
    k = np.arange(-3, 4) / 3.0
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
    bounds = [(-1.0, 1.5), (0.0, 3.0), (-3.0, -0.5), (0.4, 2.5), (0.4, 2.5), (0.15, 0.85), (0.15, 0.85)]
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
        right = c[k + 1] if k < 6 else c[k] + 1e-9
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


class HACPI(_IncrementalRuleController):
    """Hedge-algebra controller: inputs mapped linearly to [0, 1] with zero on
    W = theta_in, rule table quantified to a semantic surface, output by
    bilinear interpolation on it, read back with zero on W = theta_out.
    params: [log10 Ke, log10 Kd, log10 Ku, alpha_in, alpha_out, theta_in, theta_out]
    (5 parameters: theta = 0.5, symmetric). theta = fm(c-) is the fuzziness of
    the negative generator, so theta != 0.5 makes the two sides unequal."""

    name = "HAC"
    bounds = [(-1.0, 1.5), (0.0, 3.0), (-3.0, -0.5), (0.05, 0.95), (0.05, 0.95), (0.15, 0.85), (0.15, 0.85)]

    def __init__(self, params):
        super().__init__(params)
        self.s_in = hedge_semantics(self.th_in, params[3])
        self.surface = hedge_semantics(self.th_out, params[4])[_RULE]

    def infer(self, en, dn):
        g = self.s_in
        xe = min(max(self.th_in + en / 2, g[0]), g[-1])
        xd = min(max(self.th_in + dn / 2, g[0]), g[-1])
        i = min(int(np.searchsorted(g, xe) - 1), 5) if xe > g[0] else 0
        j = min(int(np.searchsorted(g, xd) - 1), 5) if xd > g[0] else 0
        wi = (xe - g[i]) / (g[i + 1] - g[i])
        wj = (xd - g[j]) / (g[j + 1] - g[j])
        s = self.surface
        y = ((1 - wi) * (1 - wj) * s[i, j] + wi * (1 - wj) * s[i + 1, j]
             + (1 - wi) * wj * s[i, j + 1] + wi * wj * s[i + 1, j + 1])
        return 2.0 * (y - self.th_out)


TUNABLE = {"PI": PIController, "Fuzzy": FuzzyMamdaniPI, "HAC": HACPI}
