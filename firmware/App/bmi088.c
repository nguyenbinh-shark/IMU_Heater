#include "bmi088.h"

#include "main.h"

/* Register map (BST-BMI088-DS001). */
#define ACC_CHIP_ID       0x00
#define ACC_CHIP_ID_VAL   0x1E
#define ACC_TEMP_MSB      0x22
#define ACC_CONF          0x40
#define ACC_CONF_100HZ    0xA8   /* normal bandwidth, 100 Hz ODR */
#define ACC_PWR_CONF      0x7C
#define ACC_PWR_CTRL      0x7D
#define ACC_SOFTRESET     0x7E
#define GYRO_CHIP_ID      0x00
#define GYRO_CHIP_ID_VAL  0x0F
#define GYRO_RATE_X_LSB   0x02
#define GYRO_RANGE        0x0F
#define GYRO_RANGE_250    0x03
#define GYRO_BANDWIDTH    0x10
#define GYRO_BW_1000_116  0x82   /* 1 kHz ODR, 116 Hz filter, bit 7 must be set */
#define GYRO_LPM1         0x11
#define GYRO_SOFTRESET    0x14
#define SOFTRESET_VAL     0xB6

#define ACC_CS_PORT  GPIOC
#define ACC_CS_PIN   GPIO_PIN_0
#define GYRO_CS_PORT GPIOC
#define GYRO_CS_PIN  GPIO_PIN_3

extern SPI_HandleTypeDef hspi2;

static int xfer(uint8_t *tx, uint8_t *rx, uint16_t n)
{
    return HAL_SPI_TransmitReceive(&hspi2, tx, rx, n, 2) == HAL_OK ? 0 : -1;
}

/* Accel reads return one dummy byte after the address (datasheet 6.1.2). */
static int acc_read(uint8_t reg, uint8_t *buf, uint8_t n)
{
    uint8_t tx[8] = {0}, rx[8];
    tx[0] = reg | 0x80;
    HAL_GPIO_WritePin(ACC_CS_PORT, ACC_CS_PIN, GPIO_PIN_RESET);
    int r = xfer(tx, rx, (uint16_t)(n + 2));
    HAL_GPIO_WritePin(ACC_CS_PORT, ACC_CS_PIN, GPIO_PIN_SET);
    for (uint8_t i = 0; i < n; i++)
        buf[i] = rx[i + 2];
    return r;
}

static int gyro_read(uint8_t reg, uint8_t *buf, uint8_t n)
{
    uint8_t tx[8] = {0}, rx[8];
    tx[0] = reg | 0x80;
    HAL_GPIO_WritePin(GYRO_CS_PORT, GYRO_CS_PIN, GPIO_PIN_RESET);
    int r = xfer(tx, rx, (uint16_t)(n + 1));
    HAL_GPIO_WritePin(GYRO_CS_PORT, GYRO_CS_PIN, GPIO_PIN_SET);
    for (uint8_t i = 0; i < n; i++)
        buf[i] = rx[i + 1];
    return r;
}

static void write_reg(GPIO_TypeDef *port, uint16_t pin, uint8_t reg, uint8_t val)
{
    uint8_t tx[2] = {reg & 0x7F, val}, rx[2];
    HAL_GPIO_WritePin(port, pin, GPIO_PIN_RESET);
    (void)xfer(tx, rx, 2);
    HAL_GPIO_WritePin(port, pin, GPIO_PIN_SET);
}

int bmi088_init(uint8_t *acc_id, uint8_t *gyro_id)
{
    uint8_t id = 0;
    /* A rising CS edge switches the accel to SPI mode: read the ID twice. */
    acc_read(ACC_CHIP_ID, &id, 1);
    HAL_Delay(1);
    write_reg(ACC_CS_PORT, ACC_CS_PIN, ACC_SOFTRESET, SOFTRESET_VAL);
    HAL_Delay(80);
    acc_read(ACC_CHIP_ID, &id, 1);
    HAL_Delay(1);
    acc_read(ACC_CHIP_ID, &id, 1);
    *acc_id = id;
    /* The temperature sensor only runs while the accel is active. */
    write_reg(ACC_CS_PORT, ACC_CS_PIN, ACC_PWR_CONF, 0x00);
    HAL_Delay(5);
    write_reg(ACC_CS_PORT, ACC_CS_PIN, ACC_PWR_CTRL, 0x04);
    HAL_Delay(5);
    write_reg(ACC_CS_PORT, ACC_CS_PIN, ACC_CONF, ACC_CONF_100HZ);
    HAL_Delay(1);

    write_reg(GYRO_CS_PORT, GYRO_CS_PIN, GYRO_SOFTRESET, SOFTRESET_VAL);
    HAL_Delay(80);
    gyro_read(GYRO_CHIP_ID, &id, 1);
    *gyro_id = id;
    write_reg(GYRO_CS_PORT, GYRO_CS_PIN, GYRO_RANGE, GYRO_RANGE_250);
    HAL_Delay(1);
    write_reg(GYRO_CS_PORT, GYRO_CS_PIN, GYRO_BANDWIDTH, GYRO_BW_1000_116);
    HAL_Delay(1);
    write_reg(GYRO_CS_PORT, GYRO_CS_PIN, GYRO_LPM1, 0x00);
    HAL_Delay(1);

    return (*acc_id != ACC_CHIP_ID_VAL ? 1 : 0) | (*gyro_id != GYRO_CHIP_ID_VAL ? 2 : 0);
}

int bmi088_read_gyro(int16_t g[3])
{
    uint8_t b[6];
    if (gyro_read(GYRO_RATE_X_LSB, b, 6) != 0)
        return -1;
    for (int i = 0; i < 3; i++)
        g[i] = (int16_t)((uint16_t)b[2 * i + 1] << 8 | b[2 * i]);
    return 0;
}

int bmi088_read_temp_raw(int16_t *raw)
{
    uint8_t b[2];
    if (acc_read(ACC_TEMP_MSB, b, 2) != 0)
        return -1;
    int16_t r = (int16_t)((b[0] << 3) | (b[1] >> 5));
    if (r > 1023)
        r -= 2048;
    *raw = r;
    return 0;
}
