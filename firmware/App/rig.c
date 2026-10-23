#include "rig.h"

#include <string.h>

#include "bmi088.h"
#include "board.h"
#include "boost.h"
#include "controllers.h"
#include "heater_map.h"
#include "hw.h"
#include "link.h"
#include "main.h"

typedef enum { MODE_IDLE = 0, MODE_OPEN = 1, MODE_EXT = 2, MODE_CTRL = 3 } rig_mode_t;

enum
{
    FAULT_IMU = 1,       /* chip IDs wrong at boot: heater locked off until reset */
    FAULT_OVERTEMP = 2,  /* latched, cleared by CLR below T_TRIP_CLEAR_C */
    FAULT_SPI = 4,       /* temperature reads keep failing */
    FAULT_STALE = 8,     /* temperature frozen while heating hard: heater locked off until reset */
    FAULT_MCU_OVERTEMP = 16, /* latched, cleared by CLR below T_MCU_CLEAR_C */
};

static struct
{
    rig_mode_t mode;
    uint32_t faults;
    ctrl_t ctrl;
    boost_t boost;
    float params[CTRL_MAX_PARAMS];
    int n_params;
    int ff;
    float sp;
    float u_ext;
    float duty_open;
    float fan;
    float vcal;
    uint32_t last_cmd_ms;
    /* sensors */
    int16_t temp_raw;
    uint8_t have_temp;
    uint32_t temp_update_ms;
    uint32_t temp_change_ms;   /* last real change of the register (fallback samples excluded) */
    uint32_t temp_fail;
    float vbat, mcu_temp;
    uint8_t mcu_hot;           /* consecutive MCU readings at or above T_MCU_TRIP_C */
    int32_t gsum[3];
    uint32_t gn;
    /* control bookkeeping */
    uint32_t seq;
    uint32_t cycles;
    uint32_t heat_low_ms;      /* last time the heater was below half its power cap */
    uint32_t last_ms, next_poll, next_tlm, next_sense;
} R;

/* ---------- text output ---------------------------------------------------- */

typedef struct { char b[192]; uint32_t n; } line_t;

static void add_str(line_t *l, const char *s)
{
    while (*s && l->n < sizeof(l->b) - 2U)
        l->b[l->n++] = *s++;
}

static void add_i32(line_t *l, int32_t v)
{
    char tmp[12];
    int k = 0;
    uint32_t u = v < 0 ? (uint32_t)(-(int64_t)v) : (uint32_t)v;
    do { tmp[k++] = (char)('0' + u % 10U); u /= 10U; } while (u && k < 11);
    if (v < 0 && l->n < sizeof(l->b) - 2U)
        l->b[l->n++] = '-';
    while (k && l->n < sizeof(l->b) - 2U)
        l->b[l->n++] = tmp[--k];
}

static void add_f(line_t *l, float x, float scale)   /* ',' + round(x * scale) */
{
    add_str(l, ",");
    add_i32(l, (int32_t)(x * scale + (x >= 0.0f ? 0.5f : -0.5f)));
}

static void add_u(line_t *l, uint32_t v)
{
    add_str(l, ",");
    add_i32(l, (int32_t)v);
}

static void emit(line_t *l)
{
    l->b[l->n++] = '\n';
    link_write(l->b, l->n);
}

static void reply(const char *kind, const char *a, const char *b)
{
    line_t l = {.n = 0};
    add_str(&l, kind);
    if (a) { add_str(&l, ","); add_str(&l, a); }
    if (b) { add_str(&l, ","); add_str(&l, b); }
    emit(&l);
}

/* ---------- heater ------------------------------------------------------------ */

static int boosting(void)
{
    return R.mode == MODE_CTRL && R.boost.phase != BOOST_OFF;
}

/* Controller output, or the fast-start override while it runs. */
static float ctrl_output(void)
{
    return boosting() ? boost_u(&R.boost) : R.ctrl.u;
}

static void apply_heater(void)
{
    float duty = 0.0f;
    if (R.faults == 0U)
    {
        switch (R.mode)
        {
        case MODE_OPEN: duty = heater_clamp_duty(R.duty_open, R.vbat); break;
        case MODE_EXT:  duty = heater_duty_from_u(R.u_ext, R.vbat, R.ff); break;
        /* The fast start is planned in watts, so it is always supply-compensated:
         * uncompensated, a full 25.2 V pack gives 10 % more power and ~2 K overshoot. */
        case MODE_CTRL: duty = heater_duty_from_u(ctrl_output(), R.vbat, R.ff || boosting()); break;
        default: break;
        }
    }
    hw_heater_set_duty(duty);
}

static void set_fault(uint32_t f, const char *name)
{
    if (R.faults & f)
        return;
    R.faults |= f;
    R.mode = MODE_IDLE;
    hw_heater_force_off();
    if (f == FAULT_OVERTEMP || f == FAULT_MCU_OVERTEMP)
    {
        R.fan = 1.0f;
        hw_fan_set(R.fan);
    }
    reply("E", name, NULL);
}

/* ---------- commands ---------------------------------------------------------- */

static int parse_float(const char *s, float *out)
{
    float sign = 1.0f, v = 0.0f, scale = 1.0f;
    int digits = 0, exp = 0, esign = 1;
    if (*s == '-') { sign = -1.0f; s++; } else if (*s == '+') s++;
    while (*s >= '0' && *s <= '9') { v = v * 10.0f + (float)(*s++ - '0'); digits++; }
    if (*s == '.')
    {
        s++;
        while (*s >= '0' && *s <= '9') { scale *= 0.1f; v += (float)(*s++ - '0') * scale; digits++; }
    }
    if (*s == 'e' || *s == 'E')
    {
        s++;
        if (*s == '-') { esign = -1; s++; } else if (*s == '+') s++;
        while (*s >= '0' && *s <= '9') exp = exp * 10 + (*s++ - '0');
    }
    if (!digits || *s != '\0')
        return -1;
    while (exp-- > 0)
        v = esign > 0 ? v * 10.0f : v * 0.1f;
    *out = sign * v;
    return 0;
}

static int split(char *s, char **tok, int max)
{
    int n = 0;
    while (*s && n < max)
    {
        while (*s == ' ') s++;
        if (!*s) break;
        tok[n++] = s;
        while (*s && *s != ' ') s++;
        if (*s) *s++ = '\0';
    }
    return n;
}

static void status(void)
{
    line_t l = {.n = 0};
    add_str(&l, "S");
    add_u(&l, R.mode);
    add_u(&l, R.ctrl.kind);
    add_u(&l, (uint32_t)R.ff);
    add_f(&l, R.sp, 1000.0f);
    add_f(&l, R.fan, 1000.0f);
    add_u(&l, R.faults);
    add_u(&l, link_tx_dropped());
    add_f(&l, R.vcal, 1e6f);
    add_u(&l, (uint32_t)R.n_params);
    for (int i = 0; i < R.n_params; i++)
        add_f(&l, R.params[i], 1e6f);
    emit(&l);
}

static int heater_mode_allowed(void)
{
    return R.faults == 0U;
}

/* Controller reset, plus the fast start when enabled: planned from the latest
 * reading, or straight to the preloaded controller when no full-power phase
 * is needed. */
static void start_ctrl(void)
{
    ctrl_reset(&R.ctrl, R.sp);
    if (R.boost.enabled && R.have_temp
        && boost_start(&R.boost, R.sp, bmi088_temp_c(R.temp_raw), HAL_GetTick()) == BOOST_OFF)
        ctrl_preload(&R.ctrl, R.boost.u_hold);
}

static void command(char *s)
{
    /* CTRL <id> plus up to CTRL_MAX_PARAMS values, and one more token so an
     * over-long parameter list is rejected instead of silently cut. */
    char *t[3 + CTRL_MAX_PARAMS];
    int n = split(s, t, 3 + CTRL_MAX_PARAMS);
    if (n == 0)
        return;
    R.last_cmd_ms = HAL_GetTick();
    const char *c = t[0];
    float v = 0.0f;

    if (!strcmp(c, "HB"))
        return;
    if (!strcmp(c, "PING")) { reply("I", "PONG", NULL); return; }
    if (!strcmp(c, "?")) { status(); return; }

    if (!strcmp(c, "MODE") && n == 2)
    {
        rig_mode_t m;
        if (!strcmp(t[1], "IDLE")) m = MODE_IDLE;
        else if (!strcmp(t[1], "OPEN")) m = MODE_OPEN;
        else if (!strcmp(t[1], "EXT")) m = MODE_EXT;
        else if (!strcmp(t[1], "CTRL")) m = MODE_CTRL;
        else { reply("I,ERR", c, "bad mode"); return; }
        if (m != MODE_IDLE && !heater_mode_allowed()) { reply("I,ERR", c, "fault"); return; }
        R.boost.phase = BOOST_OFF;
        if (m == MODE_CTRL)
            start_ctrl();
        if (m == MODE_EXT)
            R.u_ext = 0.0f;
        if (m == MODE_OPEN)
            R.duty_open = 0.0f;
        R.mode = m;
        apply_heater();
        reply("I,OK", c, t[1]);
        return;
    }
    if (!strcmp(c, "DUTY") && n == 2 && parse_float(t[1], &v) == 0)
    {
        R.duty_open = v;
        apply_heater();
        reply("I,OK", c, NULL);
        return;
    }
    if (!strcmp(c, "U") && n == 2 && parse_float(t[1], &v) == 0)
    {
        R.u_ext = v < 0.0f ? 0.0f : (v > 1.0f ? 1.0f : v);
        apply_heater();
        return;   /* sent every sample in EXT mode: no ack */
    }
    if (!strcmp(c, "CTRL") && n >= 2)
    {
        float p[CTRL_MAX_PARAMS];
        int kind = 0;
        for (const char *d = t[1]; *d; d++)   /* ids have two digits (CTRL_HAC_PURE_PI4H = 10) */
            kind = (*d >= '0' && *d <= '9' && kind < 100) ? kind * 10 + (*d - '0') : -1;
        int np = n - 2;
        if (np > CTRL_MAX_PARAMS) { reply("I,ERR", c, "params"); return; }
        for (int i = 0; i < np; i++)
            if (parse_float(t[2 + i], &p[i]) != 0) { reply("I,ERR", c, "number"); return; }
        if (kind < 0 || kind >= CTRL_COUNT || ctrl_configure(&R.ctrl, (ctrl_kind_t)kind, p, np) != 0)
        {
            reply("I,ERR", c, "kind/params");
            return;
        }
        memcpy(R.params, p, sizeof(float) * (uint32_t)np);
        R.n_params = np;
        ctrl_reset(&R.ctrl, R.sp);
        R.boost.phase = BOOST_OFF;
        apply_heater();
        reply("I,OK", c, t[1]);
        return;
    }
    if (!strcmp(c, "FF") && n == 2)
    {
        R.ff = t[1][0] == '1';
        apply_heater();
        reply("I,OK", c, t[1]);
        return;
    }
    if (!strcmp(c, "SP") && n == 2 && parse_float(t[1], &v) == 0 && v >= 20.0f && v <= 55.0f)
    {
        R.sp = v;
        R.ctrl.sp = v;
        reply("I,OK", c, t[1]);
        return;
    }
    if (!strcmp(c, "FAN") && n == 2 && parse_float(t[1], &v) == 0)
    {
        R.fan = v < 0.0f ? 0.0f : (v > 1.0f ? 1.0f : v);
        hw_fan_set(R.fan);
        reply("I,OK", c, t[1]);
        return;
    }
    if (!strcmp(c, "RST"))
    {
        ctrl_reset(&R.ctrl, R.sp);
        R.boost.phase = BOOST_OFF;
        apply_heater();
        reply("I,OK", c, NULL);
        return;
    }
    if (!strcmp(c, "BOOST") && (n == 2 || n == 5))
    {
        float p[4] = {0};
        for (int i = 0; i < n - 1; i++)
            if (parse_float(t[1 + i], &p[i]) != 0) { reply("I,ERR", c, "number"); return; }
        if (n == 2 && p[0] == 0.0f)
            boost_disable(&R.boost);
        else if (n == 2 || boost_configure(&R.boost, p[0], p[1], p[2], p[3]) != 0)
        {
            reply("I,ERR", c, "params");
            return;
        }
        apply_heater();
        reply("I,OK", c, t[1]);
        return;
    }
    if (!strcmp(c, "CLR"))
    {
        float tc = bmi088_temp_c(R.temp_raw);
        if ((R.faults & (FAULT_IMU | FAULT_STALE)) || tc >= T_TRIP_CLEAR_C || R.mcu_temp >= T_MCU_CLEAR_C)
        {
            reply("I,ERR", c, "not clearable");
            return;
        }
        R.faults = 0U;
        R.temp_fail = 0U;
        R.mcu_hot = 0U;
        reply("I,OK", c, NULL);
        return;
    }
    if (!strcmp(c, "VCAL") && n == 2 && parse_float(t[1], &v) == 0 && v > 0.8f && v < 1.2f)
    {
        R.vcal = v;
        reply("I,OK", c, t[1]);
        return;
    }
    reply("I,ERR", c, "unknown/args");
}

/* ---------- periodic work -------------------------------------------------------- */

static void control_sample(uint32_t now, int fallback)
{
    R.seq++;
    if (R.mode == MODE_CTRL && R.ctrl.kind != CTRL_VENDOR && !boosting())
    {
        uint32_t c0 = hw_cycles();
        ctrl_update(&R.ctrl, bmi088_temp_c(R.temp_raw), 1);
        R.cycles = hw_cycles() - c0;
        apply_heater();
    }
    line_t l = {.n = 0};
    add_str(&l, "C");
    add_u(&l, now);
    add_u(&l, R.seq);
    add_str(&l, ","); add_i32(&l, R.temp_raw);
    add_u(&l, (uint32_t)fallback);
    add_u(&l, R.mode);
    add_u(&l, R.ctrl.kind);
    add_u(&l, (uint32_t)R.ff);
    add_f(&l, R.sp, 1000.0f);
    add_f(&l, R.mode == MODE_EXT ? R.u_ext : ctrl_output(), 1e6f);
    add_u(&l, hw_heater_counts());
    add_f(&l, R.vbat, 1000.0f);
    add_u(&l, R.cycles);
    emit(&l);
}

/* The BMI088 refreshes its temperature every 1.28 s without a ready flag.
 * Poll every 20 ms: a changed value marks a refresh; if the value is unchanged
 * one period (+grace) after the last known refresh, assume one happened and
 * keep the phase. */
static void poll_temperature(uint32_t now)
{
    int16_t raw;
    if (bmi088_read_temp_raw(&raw) != 0)
    {
        if (++R.temp_fail > 50U)
            set_fault(FAULT_SPI, "SPI");
        return;
    }
    R.temp_fail = 0U;
    if (bmi088_temp_c(raw) >= T_TRIP_C)
        set_fault(FAULT_OVERTEMP, "OVERTEMP");
    if (!R.have_temp || raw != R.temp_raw)
    {
        R.temp_raw = raw;
        R.have_temp = 1U;
        R.temp_update_ms = now;
        R.temp_change_ms = now;
        control_sample(now, 0);
    }
    else if (now - R.temp_update_ms >= BMI_TEMP_PERIOD_MS + BMI_TEMP_GRACE_MS)
    {
        R.temp_update_ms += BMI_TEMP_PERIOD_MS;
        control_sample(now, 1);
    }
}

/* A register that stops changing while SPI still answers would let a
 * controller below its setpoint hold the heater at the cap, and the overtemp
 * trip reads the same register. At half the power cap or more the die keeps
 * moving (22/10 data: never unchanged over 1.3 s at >= 2.5 % duty), so no
 * change for TEMP_STALE_MS at that power means the reading is not trusted. */
static void check_stale_temperature(uint32_t now)
{
    float duty = (float)hw_heater_counts() / (float)HEATER_ARR;
    if (duty < 0.5f * heater_duty_cap(R.vbat))
        R.heat_low_ms = now;
    else if (now - R.heat_low_ms >= TEMP_STALE_MS && now - R.temp_change_ms >= TEMP_STALE_MS)
        set_fault(FAULT_STALE, "STALE_TEMP");
}

/* Backup trip on the MCU's own sensor. It sits away from the heater (+1 K
 * while the IMU rose 8 K on 22/10), so it catches a board running hot as a
 * whole, not a fast heater fault. Three readings in a row (300 ms) so one bad
 * ADC sample cannot trip it; a failed read (-273) or NaN never counts. */
static void check_mcu_temperature(void)
{
    if (!(R.mcu_temp >= T_MCU_TRIP_C))
        R.mcu_hot = 0U;
    else if (R.mcu_hot < 3U)
        R.mcu_hot++;
    if (R.mcu_hot >= 3U)
        set_fault(FAULT_MCU_OVERTEMP, "MCU_OVERTEMP");
}

static void telemetry(uint32_t now)
{
    line_t l = {.n = 0};
    float k = R.gn ? BMI088_GYRO_DPS_PER_LSB / (float)R.gn : 0.0f;
    add_str(&l, "G");
    add_u(&l, now);
    for (int i = 0; i < 3; i++)
        add_f(&l, (float)R.gsum[i] * k, 1e4f);   /* 1e-4 dps */
    add_u(&l, R.gn);
    add_str(&l, ","); add_i32(&l, R.temp_raw);
    add_f(&l, R.vbat, 1000.0f);
    add_f(&l, R.mcu_temp, 1000.0f);
    add_u(&l, hw_heater_counts());
    add_f(&l, R.fan, 1000.0f);
    add_u(&l, R.mode);
    add_u(&l, R.faults);
    emit(&l);
    R.gsum[0] = R.gsum[1] = R.gsum[2] = 0;
    R.gn = 0U;
}

static void tick_1ms(uint32_t now)
{
    int16_t g[3];
    if (bmi088_read_gyro(g) == 0)
    {
        R.gsum[0] += g[0]; R.gsum[1] += g[1]; R.gsum[2] += g[2];
        R.gn++;
    }
    /* Fast start: phase changes land on the exact ms. */
    if (boosting())
    {
        if (boost_update(&R.boost, now) == BOOST_OFF)
            ctrl_preload(&R.ctrl, R.boost.u_hold);
        apply_heater();
    }
    /* Vendor loop runs on every IMU sample with the held temperature. */
    if (R.mode == MODE_CTRL && R.ctrl.kind == CTRL_VENDOR && R.have_temp && !boosting())
    {
        uint32_t c0 = hw_cycles();
        ctrl_update(&R.ctrl, bmi088_temp_c(R.temp_raw), 0);
        R.cycles = hw_cycles() - c0;
        apply_heater();
    }
    if ((int32_t)(now - R.next_poll) >= 0)
    {
        R.next_poll += TEMP_POLL_MS;
        poll_temperature(now);
    }
    if ((int32_t)(now - R.next_sense) >= 0)
    {
        R.next_sense += SENSE_MS;
        float v = hw_read_vbat();
        R.vbat = v > 0.0f ? v * R.vcal : 0.0f;
        R.mcu_temp = hw_read_mcu_temp();
        check_mcu_temperature();
        if (R.mode != MODE_IDLE && now - R.last_cmd_ms > LINK_TIMEOUT_MS)
        {
            R.mode = MODE_IDLE;
            reply("E", "LINK_TIMEOUT", NULL);
        }
        apply_heater();
        check_stale_temperature(now);
    }
    if ((int32_t)(now - R.next_tlm) >= 0)
    {
        R.next_tlm += TELEMETRY_MS;
        telemetry(now);
    }
}

void rig_init(void)
{
    uint8_t acc_id = 0, gyro_id = 0;
    memset(&R, 0, sizeof(R));
    R.sp = 40.0f;
    R.vcal = 1.0f;
    hw_init();
    link_init();
    (void)ctrl_configure(&R.ctrl, CTRL_VENDOR, NULL, 0);
    ctrl_reset(&R.ctrl, R.sp);

    int imu = bmi088_init(&acc_id, &gyro_id);
    float v = hw_read_vbat();
    R.vbat = v > 0.0f ? v : 0.0f;

    line_t l = {.n = 0};
    add_str(&l, "I,BOOT," FW_VERSION);
    add_u(&l, acc_id);
    add_u(&l, gyro_id);
    add_u(&l, (uint32_t)imu);
    emit(&l);
    if (imu != 0)
        set_fault(FAULT_IMU, "IMU");

    uint32_t now = HAL_GetTick();
    R.last_ms = now;
    R.temp_change_ms = R.heat_low_ms = now;
    R.next_poll = R.next_tlm = R.next_sense = now + 1U;
    hw_iwdg_start();
}

void rig_poll(void)
{
    char buf[128];
    while (link_get_line(buf, sizeof(buf)) >= 0)
        command(buf);

    uint32_t now = HAL_GetTick();
    /* Catch up at most a few ms; a longer stall just skips gyro samples. */
    for (int i = 0; i < 5 && R.last_ms != now; i++)
    {
        R.last_ms++;
        tick_1ms(R.last_ms);
    }
    R.last_ms = now;
    hw_iwdg_kick();
}
