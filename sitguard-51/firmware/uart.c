#include <reg52.h>
#include "config.h"
#include "uart.h"

#define UART_RX_MASK (UART_RX_SIZE - 1)

static volatile u8 g_rx_buf[UART_RX_SIZE];
static volatile u8 g_rx_head = 0;
static volatile u8 g_rx_tail = 0;

void uart_isr(void) interrupt 4
{
    u8 value;

    if (RI) {
        value = SBUF;
        RI = 0;

        if (((u8)(g_rx_head + 1) & UART_RX_MASK) != g_rx_tail) {
            g_rx_buf[g_rx_head] = value;
            g_rx_head = (u8)((g_rx_head + 1) & UART_RX_MASK);
        }
    }
}

void uart_init(void)
{
    SCON = 0x50;                    /* 8-bit UART, receiver enabled */
    TMOD = (TMOD & 0x0F) | 0x20;    /* Timer1 mode 2, baud generator */
    TH1 = 0xFD;                     /* 9600 baud at 11.0592 MHz */
    TL1 = 0xFD;
    PCON &= 0x7F;                   /* SMOD = 0 */
    TI = 0;
    RI = 0;
    TR1 = 1;
    ES = 1;
}

void uart_send_byte(u8 value)
{
    /* Polled TX; ES is disabled briefly so a TI flag cannot race with us. */
    ES = 0;
    SBUF = value;
    while (!TI) {
        ;
    }
    TI = 0;
    ES = 1;
}

u8 uart_available(void)
{
    return (u8)(g_rx_head != g_rx_tail);
}

u8 uart_read(void)
{
    u8 value;

    if (g_rx_head == g_rx_tail) {
        return 0;
    }
    value = g_rx_buf[g_rx_tail];
    g_rx_tail = (u8)((g_rx_tail + 1) & UART_RX_MASK);
    return value;
}
