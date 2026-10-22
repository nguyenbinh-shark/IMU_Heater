#include "link.h"

#include <string.h>

#include "board.h"
#include "main.h"

#define TX_SIZE 4096U
#define RX_LINE 128U
#define RX_LINES 4U

static UART_HandleTypeDef huart1;

static volatile uint8_t tx_buf[TX_SIZE];
static volatile uint32_t tx_head, tx_tail, tx_dropped;

/* RX: the IRQ fills one line at a time into a small queue of complete lines. */
static volatile char rx_lines[RX_LINES][RX_LINE];
static volatile uint8_t rx_len[RX_LINES];
static volatile uint32_t rx_w, rx_r;
static char rx_cur[RX_LINE];
static uint32_t rx_cur_n;

void link_init(void)
{
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_USART1_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    g.Pin = GPIO_PIN_9 | GPIO_PIN_10;
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_PULLUP;
    g.Speed = GPIO_SPEED_FREQ_MEDIUM;
    g.Alternate = GPIO_AF7_USART1;
    HAL_GPIO_Init(GPIOA, &g);

    huart1.Instance = USART1;
    huart1.Init.BaudRate = LINK_BAUD;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart1.Init.OverSampling = UART_OVERSAMPLING_16;
    huart1.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
    huart1.Init.ClockPrescaler = UART_PRESCALER_DIV1;
    huart1.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
    if (HAL_UART_Init(&huart1) != HAL_OK)
        Error_Handler();
    (void)HAL_UARTEx_DisableFifoMode(&huart1);

    SET_BIT(USART1->CR1, USART_CR1_RXNEIE_RXFNEIE);
    HAL_NVIC_SetPriority(USART1_IRQn, 5, 0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);
}

void link_write(const char *s, uint32_t n)
{
    uint32_t primask = __get_PRIMASK();
    __disable_irq();
    for (uint32_t i = 0; i < n; i++)
    {
        uint32_t next = (tx_head + 1U) % TX_SIZE;
        if (next == tx_tail)
        {
            tx_dropped += n - i;
            break;
        }
        tx_buf[tx_head] = (uint8_t)s[i];
        tx_head = next;
    }
    SET_BIT(USART1->CR1, USART_CR1_TXEIE_TXFNFIE);
    if (!primask)
        __enable_irq();
}

void link_puts(const char *s)
{
    link_write(s, (uint32_t)strlen(s));
}

int link_get_line(char *buf, uint32_t size)
{
    if (rx_r == rx_w)
        return -1;
    uint32_t slot = rx_r % RX_LINES;
    uint32_t n = rx_len[slot];
    if (n >= size)
        n = size - 1U;
    for (uint32_t i = 0; i < n; i++)
        buf[i] = rx_lines[slot][i];
    buf[n] = '\0';
    rx_r++;
    return (int)n;
}

uint32_t link_tx_dropped(void)
{
    return tx_dropped;
}

static void rx_byte(char c)
{
    if (c == '\r')
        return;
    if (c == '\n')
    {
        if (rx_w - rx_r < RX_LINES)   /* else drop the line: main loop is stalled */
        {
            uint32_t slot = rx_w % RX_LINES;
            for (uint32_t i = 0; i < rx_cur_n; i++)
                rx_lines[slot][i] = rx_cur[i];
            rx_len[slot] = (uint8_t)rx_cur_n;
            rx_w++;
        }
        rx_cur_n = 0;
        return;
    }
    if (rx_cur_n < RX_LINE - 1U)
        rx_cur[rx_cur_n++] = c;
}

void link_irq(void)
{
    uint32_t isr = USART1->ISR;
    if (isr & (USART_ISR_ORE | USART_ISR_FE | USART_ISR_NE))
        USART1->ICR = USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NECF;
    if (isr & USART_ISR_RXNE_RXFNE)
        rx_byte((char)(USART1->RDR & 0xFF));
    if ((isr & USART_ISR_TXE_TXFNF) && (USART1->CR1 & USART_CR1_TXEIE_TXFNFIE))
    {
        if (tx_tail == tx_head)
            CLEAR_BIT(USART1->CR1, USART_CR1_TXEIE_TXFNFIE);
        else
        {
            USART1->TDR = tx_buf[tx_tail];
            tx_tail = (tx_tail + 1U) % TX_SIZE;
        }
    }
}
