#include "boost.h"

#include <math.h>

int boost_configure(boost_t *b, float gain, float tau, float margin, float settle_s)
{
    /* The comparisons also reject NaN. */
    if (!(gain >= 1.0f && gain <= 500.0f) || !(tau >= 0.5f && tau <= 300.0f)
        || !(margin >= 0.0f && margin <= 2.0f) || !(settle_s >= 0.0f && settle_s <= 30.0f))
        return -1;
    b->gain = gain;
    b->tau = tau;
    b->margin = margin;
    b->settle_ms = (uint32_t)(settle_s * 1000.0f + 0.5f);
    b->phase = BOOST_OFF;
    b->enabled = 1U;
    return 0;
}

void boost_disable(boost_t *b)
{
    b->enabled = 0U;
    b->phase = BOOST_OFF;
}

uint8_t boost_start(boost_t *b, float setpoint, float y0, uint32_t now)
{
    float hold = (setpoint - y0) / b->gain;
    float rise = setpoint - b->margin - y0;
    b->u_hold = hold < 0.0f ? 0.0f : (hold > 1.0f ? 1.0f : hold);
    b->phase = BOOST_OFF;
    b->full_ms = 0U;
    if (!b->enabled || !(rise > 0.0f))
        return b->phase;
    /* First order at u = 1 from y0: y0 + gain * (1 - exp(-t / tau)). */
    float frac = rise / b->gain;
    float ms = frac < 1.0f ? -b->tau * logf(1.0f - frac) * 1000.0f : (float)BOOST_MAX_MS;
    b->full_ms = ms < (float)BOOST_MAX_MS ? (uint32_t)(ms + 0.5f) : BOOST_MAX_MS;
    if (b->full_ms == 0U)
        return b->phase;
    b->t_full_end = now + b->full_ms;
    b->t_settle_end = b->t_full_end + b->settle_ms;
    b->phase = BOOST_FULL;
    return b->phase;
}

uint8_t boost_update(boost_t *b, uint32_t now)
{
    if (b->phase == BOOST_FULL && (int32_t)(now - b->t_full_end) >= 0)
        b->phase = BOOST_SETTLE;
    if (b->phase == BOOST_SETTLE && (int32_t)(now - b->t_settle_end) >= 0)
        b->phase = BOOST_OFF;
    return b->phase;
}

float boost_u(const boost_t *b)
{
    return b->phase == BOOST_FULL ? 1.0f : b->u_hold;
}
