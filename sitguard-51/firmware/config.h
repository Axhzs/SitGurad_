#ifndef SITGUARD_CONFIG_H
#define SITGUARD_CONFIG_H

/* STC89C52RC is an 8051-core MCU.  All code is plain C51. */
typedef unsigned char u8;
typedef unsigned int u16;

/* Board: Prechin / PuZhong 51 experiment board (A2), 11.0592 MHz crystal. */
#define FOSC_HZ 11059200UL
#define UART_BAUD 9600

/* Hardware endpoints (see README for the PuZhong board pinout). */
#define BUTTON_DEBOUNCE_MS 20
#define BEEP_SHORT_MS 120
#define BEEP_LONG_MS 400

/* Frame format: AA 55 CMD DATA XOR (XOR over header, sync, CMD and DATA). */
#define FRAME_HEAD 0xAA
#define FRAME_SYNC 0x55

/* PC -> MCU commands. */
#define CMD_SET_ALERT 0x01
#define CMD_SET_PAUSED 0x02

/* MCU -> PC events. */
#define CMD_EVT_BUTTON 0x10
#define CMD_EVT_HELLO 0x11

/* Alert bitmask carried by CMD_SET_ALERT. */
#define ALERT_DISTANCE 0x01
#define ALERT_SLOUCH 0x02
#define ALERT_TILT 0x04
#define ALERT_BREAK 0x08
#define ALERT_MASK_ALL 0x0F

/* UART RX ring buffer; size must be a power of two. */
#define UART_RX_SIZE 32

#endif
