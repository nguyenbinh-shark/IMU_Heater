"""Lumped thermal model of the DM-MC02 IMU heater zone and the BMI088 sensor.

Every numeric default in PlantParams is an ASSUMED placeholder until a
step-test identification on the real board replaces it (see README.md).
Units: J/K, K/W, W, s, degC, V.
"""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm


@dataclass(frozen=True)
class PlantParams:
    # Heater: resistor bank fed from VCC_IN, switched by Q9 on TIM3_CH4 (PB1).
    r_heater: float = 28.8   # ohm, whole bank (assumed: 20 W at 24 V, 100 % duty; schematic says 10 x 470 = 47)
    duty_max: float = 0.05   # vendor code: MAX_OUT 500 / ARR 10000
    duty_abs: float = 0.07   # firmware hard ceiling (board.h HEATER_DUTY_ABS)
    v_nom: float = 24.0      # V, voltage the power cap is defined at
    # Thermal network: heater zone h, IMU die i, board bulk b, ambient a.
    c_h: float = 1.5         # heater zone copper + resistors
    c_i: float = 0.05        # BMI088 package
    c_b: float = 25.0        # rest of the board
    r_hi: float = 40.0       # heater zone -> IMU die
    r_ha: float = 80.0       # heater zone -> ambient (convection, still air)
    r_hb: float = 25.0       # heater zone -> board (spreading)
    r_ba: float = 15.0       # board -> ambient (convection, still air)
    p_self: float = 0.5      # MCU + DC/DC self-heating into the board
    sensor_delay: float = 0.0  # s, die -> temperature register lag (identified L)

    @property
    def p_cap(self) -> float:
        """Heater power at duty_max and v_nom (the power the cap allows)."""
        return self.duty_max * self.v_nom ** 2 / self.r_heater


def load_plant(path):
    """(PlantParams, k_fan) from bench/identify.py's identified_params.json;
    the defaults above when path is None."""
    if not path:
        return PlantParams(), None
    import json
    with open(path, encoding="utf-8") as f:
        rep = json.load(f)
    known = PlantParams.__dataclass_fields__
    params = {k: v for k, v in rep["params"].items() if k in known}
    params["sensor_delay"] = rep.get("delay_s", 0.0)
    return PlantParams(**params), rep.get("k_fan")


def load_first_order(path, params: PlantParams):
    """(gain K per unit u, tau s) of the first-order fit stored next to the
    identified model (other_models.M1), or None. This is the model the firmware
    fast start uses: u = 1 is the power cap at v_nom."""
    if not path:
        return None
    import json
    with open(path, encoding="utf-8") as f:
        m1 = json.load(f).get("other_models", {}).get("M1")
    if not m1:
        return None
    return m1["q"]["K"] * params.p_cap, m1["q"]["tau"]


def perturb(p: PlantParams, rng: np.random.Generator, spread: float) -> PlantParams:
    """Scale every physical parameter by an independent U(1-spread, 1+spread)."""
    names = ("r_heater", "c_h", "c_i", "c_b", "r_hi", "r_ha", "r_hb", "r_ba", "p_self")
    scaled = {n: getattr(p, n) * rng.uniform(1 - spread, 1 + spread) for n in names}
    return PlantParams(**{**p.__dict__, **scaled})


class ThermalPlant:
    """x = [T_h, T_i, T_b], inputs w = [P_heater, P_self, T_amb].

    `air` multiplies the two convective conductances (1/r_ha, 1/r_ba) to model
    airflow from motion or a fan. Each step is an exact zero-order-hold
    discretisation, cached per (air, dt).
    """

    def __init__(self, p: PlantParams):
        self.p = p
        self._cache = {}

    def _matrices(self, air: float):
        p = self.p
        g_hi, g_hb = 1 / p.r_hi, 1 / p.r_hb
        g_ha, g_ba = air / p.r_ha, air / p.r_ba
        a = np.array([
            [-(g_hi + g_ha + g_hb) / p.c_h, g_hi / p.c_h, g_hb / p.c_h],
            [g_hi / p.c_i, -g_hi / p.c_i, 0.0],
            [g_hb / p.c_b, 0.0, -(g_hb + g_ba) / p.c_b],
        ])
        b = np.array([
            [1 / p.c_h, 0.0, g_ha / p.c_h],
            [0.0, 0.0, 0.0],
            [0.0, 1 / p.c_b, g_ba / p.c_b],
        ])
        return a, b

    def _discrete(self, air: float, dt: float):
        key = (air, dt)
        if key not in self._cache:
            a, b = self._matrices(air)
            m = np.zeros((6, 6))
            m[:3, :3], m[:3, 3:] = a, b
            e = expm(m * dt)
            self._cache[key] = (e[:3, :3].copy(), e[:3, 3:].copy())
        return self._cache[key]

    def step(self, x, p_heater: float, t_amb: float, air: float, dt: float):
        ad, bd = self._discrete(air, dt)
        return ad @ x + bd @ np.array([p_heater, self.p.p_self, t_amb])

    def steady_state(self, p_heater: float, t_amb: float, air: float = 1.0):
        a, b = self._matrices(air)
        return np.linalg.solve(a, -b @ np.array([p_heater, self.p.p_self, t_amb]))


class Bmi088TempSensor:
    """BMI088 temperature register: refreshed every 1.28 s, 0.125 K/LSB
    (datasheet BST-BMI088-DS001, section 5.3.7). Reads the IMU die node."""

    PERIOD = 1.28
    LSB = 0.125

    def __init__(self, phase: float = 0.0):
        self.next_t = phase
        self.value = None

    def sample(self, t: float, t_die: float):
        """Return (new_sample, held_value) at time t. The register already
        holds a value at boot, so the first call always samples."""
        due = t + 1e-9 >= self.next_t
        if due or self.value is None:
            self.value = round(t_die / self.LSB) * self.LSB
            if due:
                self.next_t += self.PERIOD
            return True, self.value
        return False, self.value


def heater_power(u: float, v_in: float, p: PlantParams, ff: bool):
    """Map controller output u in [0, 1] (fraction of the power cap) to duty and watts.
    Same rule as firmware/App/heater_map.h.

    Without FF the duty is u * duty_max, so the delivered power falls with
    (v_in / v_nom)^2 as the battery drains. With FF the duty is rescaled by
    (v_nom / v_in)^2 so power stays u * p_cap: same resistor stress at any voltage.
    The duty never exceeds the power cap held below v_nom, nor duty_abs.
    """
    scale = (p.v_nom / v_in) ** 2
    cap = min(p.duty_max * max(scale, 1.0), p.duty_abs)
    duty = min(max(u * p.duty_max * (scale if ff else 1.0), 0.0), cap)
    return duty, duty * v_in ** 2 / p.r_heater
