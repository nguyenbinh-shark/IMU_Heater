/* USART1 line link: interrupt-driven TX ring and line-buffered RX.
 * No DMA, so no D-cache or DTCM placement concerns. */
#ifndef LINK_H
#define LINK_H

#include <stdint.h>

void link_init(void);
/* Queue bytes; drops (and counts) what does not fit, never blocks. */
void link_write(const char *s, uint32_t n);
void link_puts(const char *s);
/* Copies the next complete line (without \r\n) into buf; returns its length or -1. */
int link_get_line(char *buf, uint32_t size);
uint32_t link_tx_dropped(void);
void link_irq(void);

#endif
