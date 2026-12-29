#ifndef SITGUARD_UART_H
#define SITGUARD_UART_H

#include "config.h"

void uart_init(void);
void uart_send_byte(u8 value);
u8 uart_available(void);
u8 uart_read(void);

#endif
