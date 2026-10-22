/* Minimal BMI088 driver for the rig: gyro (+-250 dps, 1 kHz ODR) and the
 * temperature register in the accel die. */
#ifndef BMI088_H
#define BMI088_H

#include <stdint.h>

#define BMI088_GYRO_DPS_PER_LSB (250.0f / 32768.0f)

/* Returns 0 when both chip IDs answer, otherwise a bitmask: 1 accel, 2 gyro. */
int bmi088_init(uint8_t *acc_id, uint8_t *gyro_id);
/* Raw gyro counts x, y, z. Returns 0 on success. */
int bmi088_read_gyro(int16_t g[3]);
/* Temperature register as signed 11-bit LSB; degC = raw * 0.125 + 23. */
int bmi088_read_temp_raw(int16_t *raw);

static inline float bmi088_temp_c(int16_t raw) { return (float)raw * 0.125f + 23.0f; }

#endif
