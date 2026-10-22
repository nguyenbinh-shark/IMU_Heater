/* u -> heater duty, identical to sim/plant.py heater_power(). */
#ifndef HEATER_MAP_H
#define HEATER_MAP_H

#include "board.h"

/* (V_NOM / v)^2, with an absent or implausible supply treated as V_NOM. */
static inline float heater_v_scale(float v)
{
    float vv = v >= V_MIN_VALID ? v : V_NOM;
    return (V_NOM / vv) * (V_NOM / vv);
}

/* Highest duty allowed at supply v: the vendor power cap (5 % at V_NOM) held
 * constant in watts below V_NOM, never above HEATER_DUTY_ABS. */
static inline float heater_duty_cap(float v)
{
    float s = heater_v_scale(v);
    float cap = HEATER_DUTY_NOM * (s > 1.0f ? s : 1.0f);
    return cap < HEATER_DUTY_ABS ? cap : HEATER_DUTY_ABS;
}

static inline float heater_clamp_duty(float duty, float v)
{
    float cap = heater_duty_cap(v);
    return duty < 0.0f ? 0.0f : (duty > cap ? cap : duty);
}

/* u in [0, 1] is a fraction of the power cap. Without FF the delivered power
 * falls with (v / V_NOM)^2; with FF the duty is rescaled to hold it. */
static inline float heater_duty_from_u(float u, float v, int ff)
{
    return heater_clamp_duty(u * HEATER_DUTY_NOM * (ff ? heater_v_scale(v) : 1.0f), v);
}

#endif
