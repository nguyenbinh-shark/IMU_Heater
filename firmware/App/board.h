/* DM-MC02 (STM32H723VGT6) pin map and limits for the IMU heater test rig.
 * Sources: CtrBoard-H7_V1.0-240124.pdf schematic, vendor imu_temp_ctrl.c. */
#ifndef BOARD_H
#define BOARD_H

#define FW_VERSION "imu-heater-rig 0.2.0"

/* USART1 on the 3-pin GH header "USART1" (T R G): PA9 TX, PA10 RX, AF7. */
#define LINK_BAUD            460800U

/* Heater: resistor bank from VCC_IN, MOSFET Q9, TIM3_CH4 on PB1 (AF2).
 * TIM3: 192 MHz / 24 / 10000 = 800 Hz PWM, duty resolution 1e-4 (vendor values). */
#define HEATER_PSC           (24U - 1U)
#define HEATER_ARR           10000U
#define HEATER_DUTY_NOM      0.05f   /* vendor MAX_OUT 500 / 10000: the power cap at V_NOM */
#define HEATER_DUTY_ABS      0.07f   /* hard ceiling in every mode */
#define V_NOM                24.0f
#define V_MIN_VALID          12.0f   /* below this VCC_IN is absent (USB power): FF falls back to V_NOM */

/* Fan for forced cooling / repeatable airflow: TIM2_CH3 on PA2 (AF1), the
 * servo header row "TIM2_CH3", which also carries 5V (VCC_5V, PC15) and GND.
 * The pin drives a logic-level MOSFET, never the fan directly. 25 kHz PWM. */
#define FAN_ARR              7680U   /* 192 MHz / 7680 = 25 kHz */

/* VCC_IN sense: PC4 = ADC1_INP4 through a 1:11 divider (vendor ADC example). */
#define VBAT_DIVIDER         11.0f
#define ADC_VREF             3.3f

/* Power switches (active high). Motors stay unpowered on this firmware. */
#define PWR_OUT2_EN_PIN      GPIO_PIN_13 /* PC13, XT30 OUT2 */
#define PWR_OUT1_EN_PIN      GPIO_PIN_14 /* PC14, XT30 OUT1 */
#define PWR_5V_EN_PIN        GPIO_PIN_15 /* PC15, external 5V (servo header, fan) */

/* BMI088 on SPI2: PB13 SCK, PC1 MOSI, PC2_C MISO (AF5); CS accel PC0, CS gyro PC3_C. */
#define BMI_TEMP_PERIOD_MS   1280U   /* datasheet 5.3.7 */
#define BMI_TEMP_GRACE_MS    40U     /* fallback trigger if the value did not change */

/* Safety. */
#define T_TRIP_C             60.0f   /* heater off + fan on, latched */
#define T_TRIP_CLEAR_C       50.0f   /* CLR accepted only below this */
#define T_MCU_TRIP_C         75.0f   /* MCU internal sensor, backup: heater off + fan on, latched */
#define T_MCU_CLEAR_C        65.0f   /* CLR also needs the MCU below this */
#define LINK_TIMEOUT_MS      5000U   /* heater-active modes need a command at least this often */
#define TEMP_STALE_MS        30000U  /* heater >= half its power cap this long with no temperature change: latched */

/* Scheduling (ms). */
#define TEMP_POLL_MS         20U
#define TELEMETRY_MS         20U
#define SENSE_MS             100U

#endif
