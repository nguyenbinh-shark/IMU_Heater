"""Test scenarios. Plain dataclasses (no lambdas) so they pickle for the
multiprocessing optimiser on Windows."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Scenario:
    name: str
    duration: float = 900.0
    t_amb0: float = 25.0
    # Ambient step at t_amb_step (first-order, time constant t_amb_tau) to t_amb1.
    t_amb1: float = None
    t_amb_step: float = None
    t_amb_tau: float = 60.0
    # Battery: linear v0 -> v1 over the run, plus periodic load sags.
    v0: float = 24.0
    v1: float = None
    sag_start: float = None
    sag_period: float = 120.0
    sag_len: float = 15.0
    sag_depth: float = 3.0
    # Airflow: convective conductance x air_factor between air_on and air_off.
    air_on: float = None
    air_off: float = None
    air_factor: float = 2.5
    # Start of the disturbance; before it is warm-up + settling, after it is rejection.
    disturbance: float = None

    def env(self, t: float):
        """(ambient degC, battery V, airflow factor) at time t."""
        ta = self.t_amb0
        if self.t_amb_step is not None and t >= self.t_amb_step:
            ta = self.t_amb1 + (self.t_amb0 - self.t_amb1) * math.exp(-(t - self.t_amb_step) / self.t_amb_tau)
        v = self.v0 if self.v1 is None else self.v0 + (self.v1 - self.v0) * t / self.duration
        if self.sag_start is not None and t >= self.sag_start and (t - self.sag_start) % self.sag_period < self.sag_len:
            v -= self.sag_depth
        air = self.air_factor if self.air_on is not None and self.air_on <= t < self.air_off else 1.0
        return ta, v, air


COLD_START_25 = Scenario("cold_start_25")
BATTERY_SAG = Scenario("battery_sag", duration=1800.0, v0=25.2, v1=21.0,
                       sag_start=600.0, disturbance=600.0)
AIRFLOW = Scenario("airflow", duration=1800.0, air_on=600.0, air_off=1200.0, disturbance=600.0)

COLD_START_15 = Scenario("cold_start_15", t_amb0=15.0)
COLD_START_30 = Scenario("cold_start_30", t_amb0=30.0)
AMBIENT_DROP = Scenario("ambient_drop", duration=1800.0, t_amb1=15.0, t_amb_step=600.0,
                        t_amb_tau=120.0, disturbance=600.0)
COLD_LOW_BATTERY = Scenario("cold_low_battery", t_amb0=15.0, v0=21.0)

# Tuning uses only TRAIN; TEST scenarios are never seen by the optimiser.
TRAIN = [COLD_START_25, BATTERY_SAG, AIRFLOW]
TEST = [COLD_START_15, COLD_START_30, AMBIENT_DROP, COLD_LOW_BATTERY]
ALL = TRAIN + TEST


def scenario_sets(k_fan=None, fan=0.6):
    """(TRAIN, TEST, ALL). With an identified fan gain, the airflow scenario
    uses the same disturbance as the E3 plans (FAN 0.6): air = 1 + k_fan * fan."""
    if k_fan is None:
        return TRAIN, TEST, ALL
    from dataclasses import replace
    airflow = replace(AIRFLOW, air_factor=1.0 + k_fan * fan)
    train = [airflow if s is AIRFLOW else s for s in TRAIN]
    return train, TEST, train + TEST
