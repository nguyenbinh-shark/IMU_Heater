/* Model-based fast start for MODE CTRL. From the first-order fit of the board
 * (data/stlink_20261022_115648/first_order_fit.json): full power for the time
 * the model needs to reach (setpoint - margin), then the model's holding
 * output while the delayed sensor catches up, then the configured controller,
 * preloaded with that holding output. Pure C (no HAL) so tests/test_boost_c.py
 * can run it on the host. All times are HAL ticks (ms), wrap-safe. */
#ifndef BOOST_H
#define BOOST_H

#include <stdint.h>

#define BOOST_MAX_MS 10000U   /* hard bound on the full-power phase */

typedef enum { BOOST_OFF = 0, BOOST_FULL = 1, BOOST_SETTLE = 2 } boost_phase_t;

typedef struct
{
    uint8_t enabled;
    uint8_t phase;          /* boost_phase_t */
    float gain;             /* K of steady rise at u = 1 (whole power cap) */
    float tau;              /* s */
    float margin;           /* K below the setpoint the full-power phase aims for */
    uint32_t settle_ms;     /* hold u_hold this long after full power, no feedback */
    float u_hold;           /* u that holds the setpoint in the model */
    uint32_t full_ms;       /* length of the last full-power phase */
    uint32_t t_full_end, t_settle_end;
} boost_t;

/* Returns 0 and enables the fast start, or -1 (unchanged) on implausible values. */
int boost_configure(boost_t *b, float gain, float tau, float margin, float settle_s);
void boost_disable(boost_t *b);
/* Plan a sequence from the current reading y0, taken as the idle baseline.
 * Returns the new phase; BOOST_OFF means no full-power phase is needed and the
 * controller should start now, preloaded with b->u_hold. */
uint8_t boost_start(boost_t *b, float setpoint, float y0, uint32_t now);
/* Advance the phase at time now. Returns BOOST_OFF on the call that ends the
 * sequence (and on every call after): preload the controller then. */
uint8_t boost_update(boost_t *b, uint32_t now);
/* u to apply while the phase is not BOOST_OFF. */
float boost_u(const boost_t *b);

#endif
