/* Board peripherals used by the rig: power switches, SPI2, heater and fan
 * PWM, VCC_IN and MCU temperature ADCs, IWDG, DWT cycle counter. */
#ifndef HW_H
#define HW_H

#include <stdint.h>

void hw_init(void);
void hw_heater_set_duty(float duty);   /* fraction; clamped to [0, HEATER_DUTY_ABS] */
uint32_t hw_heater_counts(void);       /* current compare value, out of HEATER_ARR */
void hw_heater_force_off(void);        /* used by fault paths */
void hw_fan_set(float frac);           /* 0..1 */
float hw_read_vbat(void);              /* V at VCC_IN, uncalibrated divider */
float hw_read_mcu_temp(void);          /* degC, STM32 internal sensor (ADC3) */
void hw_iwdg_start(void);
void hw_iwdg_kick(void);

static inline uint32_t hw_cycles(void) { return *(volatile uint32_t *)0xE0001004UL; } /* DWT->CYCCNT */

#endif
