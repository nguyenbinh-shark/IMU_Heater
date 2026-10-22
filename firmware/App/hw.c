#include "hw.h"

#include "board.h"
#include "main.h"

SPI_HandleTypeDef hspi2;
static TIM_HandleTypeDef htim3;   /* heater */
static TIM_HandleTypeDef htim2;   /* fan */
static ADC_HandleTypeDef hadc1;   /* VCC_IN on PC4 */
static ADC_HandleTypeDef hadc3;   /* internal temperature sensor */
static IWDG_HandleTypeDef hiwdg;

static void power_pins_init(void)
{
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_GPIOC_CLK_ENABLE();
    /* XT30 motor outputs off, external 5V on (fan supply on the servo header). */
    HAL_GPIO_WritePin(GPIOC, PWR_OUT1_EN_PIN | PWR_OUT2_EN_PIN, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOC, PWR_5V_EN_PIN, GPIO_PIN_SET);
    g.Pin = PWR_OUT1_EN_PIN | PWR_OUT2_EN_PIN | PWR_5V_EN_PIN;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOC, &g);
}

static void spi2_init(void)
{
    GPIO_InitTypeDef g = {0};
    RCC_PeriphCLKInitTypeDef clk = {0};
    clk.PeriphClockSelection = RCC_PERIPHCLK_SPI2;
    clk.Spi123ClockSelection = RCC_SPI123CLKSOURCE_PLL;
    if (HAL_RCCEx_PeriphCLKConfig(&clk) != HAL_OK)
        Error_Handler();
    __HAL_RCC_SPI2_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_SYSCFG_CLK_ENABLE();

    /* Same as the robot firmware: close the PC3 analog switch for GYRO_CS. */
    HAL_SYSCFG_AnalogSwitchConfig(SYSCFG_SWITCH_PC3, SYSCFG_SWITCH_PC3_CLOSE);

    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_0 | GPIO_PIN_3, GPIO_PIN_SET);
    g.Pin = GPIO_PIN_0 | GPIO_PIN_3;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Speed = GPIO_SPEED_FREQ_MEDIUM;
    HAL_GPIO_Init(GPIOC, &g);

    g.Pin = GPIO_PIN_1 | GPIO_PIN_2;
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Alternate = GPIO_AF5_SPI2;
    HAL_GPIO_Init(GPIOC, &g);
    g.Pin = GPIO_PIN_13;
    HAL_GPIO_Init(GPIOB, &g);

    hspi2.Instance = SPI2;
    hspi2.Init.Mode = SPI_MODE_MASTER;
    hspi2.Init.Direction = SPI_DIRECTION_2LINES;
    hspi2.Init.DataSize = SPI_DATASIZE_8BIT;
    hspi2.Init.CLKPolarity = SPI_POLARITY_HIGH;
    hspi2.Init.CLKPhase = SPI_PHASE_2EDGE;
    hspi2.Init.NSS = SPI_NSS_SOFT;
    hspi2.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_32;
    hspi2.Init.FirstBit = SPI_FIRSTBIT_MSB;
    hspi2.Init.TIMode = SPI_TIMODE_DISABLE;
    hspi2.Init.CRCCalculation = SPI_CRCCALCULATION_DISABLE;
    hspi2.Init.NSSPMode = SPI_NSS_PULSE_ENABLE;
    hspi2.Init.NSSPolarity = SPI_NSS_POLARITY_LOW;
    hspi2.Init.FifoThreshold = SPI_FIFO_THRESHOLD_10DATA;
    hspi2.Init.MasterSSIdleness = SPI_MASTER_SS_IDLENESS_00CYCLE;
    hspi2.Init.MasterInterDataIdleness = SPI_MASTER_INTERDATA_IDLENESS_00CYCLE;
    hspi2.Init.MasterReceiverAutoSusp = SPI_MASTER_RX_AUTOSUSP_DISABLE;
    hspi2.Init.MasterKeepIOState = SPI_MASTER_KEEP_IO_STATE_DISABLE;
    hspi2.Init.IOSwap = SPI_IO_SWAP_DISABLE;
    if (HAL_SPI_Init(&hspi2) != HAL_OK)
        Error_Handler();
}

static void pwm_init(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t psc, uint32_t arr, uint32_t ch)
{
    TIM_OC_InitTypeDef oc = {0};
    h->Instance = inst;
    h->Init.Prescaler = psc;
    h->Init.CounterMode = TIM_COUNTERMODE_UP;
    h->Init.Period = arr - 1U;
    h->Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    h->Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_PWM_Init(h) != HAL_OK)
        Error_Handler();
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 0;
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    oc.OCFastMode = TIM_OCFAST_DISABLE;
    if (HAL_TIM_PWM_ConfigChannel(h, &oc, ch) != HAL_OK)
        Error_Handler();
    if (HAL_TIM_PWM_Start(h, ch) != HAL_OK)
        Error_Handler();
}

static void timers_init(void)
{
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_TIM3_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();

    pwm_init(&htim3, TIM3, HEATER_PSC, HEATER_ARR, TIM_CHANNEL_4);
    pwm_init(&htim2, TIM2, 0U, FAN_ARR, TIM_CHANNEL_3);

    /* Pins last, so they only see the timers once the compare values are 0. */
    g.Pin = GPIO_PIN_1;
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLDOWN;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Alternate = GPIO_AF2_TIM3;
    HAL_GPIO_Init(GPIOB, &g);
    g.Pin = GPIO_PIN_2;
    g.Alternate = GPIO_AF1_TIM2;
    HAL_GPIO_Init(GPIOA, &g);
}

static void adc_common(ADC_HandleTypeDef *h, ADC_TypeDef *inst, uint32_t res)
{
    h->Instance = inst;
    h->Init.ClockPrescaler = ADC_CLOCK_ASYNC_DIV64;
    h->Init.Resolution = res;
    h->Init.ScanConvMode = ADC_SCAN_DISABLE;
    h->Init.EOCSelection = ADC_EOC_SINGLE_CONV;
    h->Init.LowPowerAutoWait = DISABLE;
    h->Init.ContinuousConvMode = DISABLE;
    h->Init.NbrOfConversion = 1;
    h->Init.DiscontinuousConvMode = DISABLE;
    h->Init.ExternalTrigConv = ADC_SOFTWARE_START;
    h->Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
    h->Init.ConversionDataManagement = ADC_CONVERSIONDATA_DR;
    h->Init.Overrun = ADC_OVR_DATA_OVERWRITTEN;
    h->Init.LeftBitShift = ADC_LEFTBITSHIFT_NONE;
    h->Init.OversamplingMode = DISABLE;
    if (HAL_ADC_Init(h) != HAL_OK)
        Error_Handler();
}

static void adc_init(void)
{
    GPIO_InitTypeDef g = {0};
    ADC_ChannelConfTypeDef ch = {0};
    __HAL_RCC_ADC12_CLK_ENABLE();
    __HAL_RCC_ADC3_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    g.Pin = GPIO_PIN_4;
    g.Mode = GPIO_MODE_ANALOG;
    g.Pull = GPIO_NOPULL;
    HAL_GPIO_Init(GPIOC, &g);

    adc_common(&hadc1, ADC1, ADC_RESOLUTION_16B);
    ch.Channel = ADC_CHANNEL_4;
    ch.Rank = ADC_REGULAR_RANK_1;
    ch.SamplingTime = ADC_SAMPLETIME_387CYCLES_5;
    ch.SingleDiff = ADC_SINGLE_ENDED;
    ch.OffsetNumber = ADC_OFFSET_NONE;
    if (HAL_ADC_ConfigChannel(&hadc1, &ch) != HAL_OK)
        Error_Handler();
    (void)HAL_ADCEx_Calibration_Start(&hadc1, ADC_CALIB_OFFSET, ADC_SINGLE_ENDED);

    adc_common(&hadc3, ADC3, ADC_RESOLUTION_12B);
    ch.Channel = ADC_CHANNEL_TEMPSENSOR;
    ch.SamplingTime = ADC3_SAMPLETIME_640CYCLES_5;
    if (HAL_ADC_ConfigChannel(&hadc3, &ch) != HAL_OK)
        Error_Handler();
    (void)HAL_ADCEx_Calibration_Start(&hadc3, ADC_CALIB_OFFSET, ADC_SINGLE_ENDED);
}

static void dwt_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->LAR = 0xC5ACCE55;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

void hw_init(void)
{
    power_pins_init();
    timers_init();
    spi2_init();
    adc_init();
    dwt_init();
}

void hw_heater_set_duty(float duty)
{
    if (!(duty > 0.0f))   /* also catches NaN */
        duty = 0.0f;
    if (duty > HEATER_DUTY_ABS)
        duty = HEATER_DUTY_ABS;
    __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_4, (uint32_t)(duty * HEATER_ARR + 0.5f));
}

uint32_t hw_heater_counts(void)
{
    return __HAL_TIM_GET_COMPARE(&htim3, TIM_CHANNEL_4);
}

void hw_heater_force_off(void)
{
    __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_4, 0U);
}

void hw_fan_set(float frac)
{
    if (!(frac > 0.0f))
        frac = 0.0f;
    if (frac > 1.0f)
        frac = 1.0f;
    __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_3, (uint32_t)(frac * FAN_ARR + 0.5f));
}

static int adc_read(ADC_HandleTypeDef *h, uint32_t *out)
{
    if (HAL_ADC_Start(h) != HAL_OK)
        return -1;
    int r = HAL_ADC_PollForConversion(h, 2) == HAL_OK ? 0 : -1;
    if (r == 0)
        *out = HAL_ADC_GetValue(h);
    HAL_ADC_Stop(h);
    return r;
}

float hw_read_vbat(void)
{
    uint32_t raw;
    if (adc_read(&hadc1, &raw) != 0)
        return -1.0f;
    return (float)raw * ADC_VREF / 65535.0f * VBAT_DIVIDER;
}

float hw_read_mcu_temp(void)
{
    uint32_t raw;
    if (adc_read(&hadc3, &raw) != 0)
        return -273.0f;
    /* H723 ADC3 and its factory TS_CAL values are both 12-bit at 3.3 V.
     * The generic H7 LL helper in this HAL incorrectly assumes 16-bit TS_CAL. */
    float calibrated_raw = (float)raw * (ADC_VREF * 1000.0f) / (float)TEMPSENSOR_CAL_VREFANALOG;
    float c1 = (float)*TEMPSENSOR_CAL1_ADDR, c2 = (float)*TEMPSENSOR_CAL2_ADDR;
    return (calibrated_raw - c1) * (float)(TEMPSENSOR_CAL2_TEMP - TEMPSENSOR_CAL1_TEMP) / (c2 - c1)
           + (float)TEMPSENSOR_CAL1_TEMP;
}

void hw_iwdg_start(void)
{
    /* ~1 s at LSI 32 kHz. Frozen while a debugger halts the core. */
    __HAL_DBGMCU_FREEZE_IWDG1();
    hiwdg.Instance = IWDG1;
    hiwdg.Init.Prescaler = IWDG_PRESCALER_32;
    hiwdg.Init.Window = IWDG_WINDOW_DISABLE;
    hiwdg.Init.Reload = 1000;
    if (HAL_IWDG_Init(&hiwdg) != HAL_OK)
        Error_Handler();
}

void hw_iwdg_kick(void)
{
    HAL_IWDG_Refresh(&hiwdg);
}
