#include <reg52.h>
#include "config.h"
#include "board.h"

/* PuZhong 51 experiment board (A2) wiring. */
sbit LED_DISTANCE = P2 ^ 0;   /* D1 */
sbit LED_SLOUCH   = P2 ^ 1;   /* D2 */
sbit LED_TILT     = P2 ^ 2;   /* D3 */
sbit LED_BREAK    = P2 ^ 3;   /* D4 */
sbit BUZZER       = P2 ^ 5;   /* passive buzzer; also LCD WR / D6 */
sbit KEY_PAUSE    = P3 ^ 2;   /* K3, independent key (active low) */

/* Timer0 runs every 0.5 ms: 1 kHz passive-buzzer square wave and time base. */
static volatile u16 g_buzzer_ticks = 0;
static volatile u8 g_half_ticks = 0;
static volatile u16 g_millis = 0;

void timer0_isr(void) interrupt 1
{
    TH0 = 0xFE;
    TL0 = 0x33;

    if (g_buzzer_ticks != 0) {
        BUZZER = !BUZZER;
        g_buzzer_ticks--;
        if (g_buzzer_ticks == 0) {
            BUZZER = 1;             /* idle level: buzzer off */
        }
    }

    g_half_ticks++;
    if (g_half_ticks >= 2) {
        g_half_ticks = 0;
        g_millis++;
    }
}

void board_init(void)
{
    /* Blank the multiplexed 7-segment display data bus. */
    P0 = 0x00;

    LED_DISTANCE = 1;
    LED_SLOUCH = 1;
    LED_TILT = 1;
    LED_BREAK = 1;
    BUZZER = 1;                     /* passive buzzer idle (no oscillation) */

    /* Timer0 mode 1, 0.5 ms reload at 11.0592 MHz / 12 clocks. */
    TMOD = (TMOD & 0xF0) | 0x01;
    TH0 = 0xFE;
    TL0 = 0x33;
    ET0 = 1;
    TR0 = 1;
}

void board_set_leds(u8 mask)
{
    /* LEDs are active-low on the PuZhong board. */
    LED_DISTANCE = (mask & ALERT_DISTANCE) ? 0 : 1;
    LED_SLOUCH   = (mask & ALERT_SLOUCH)   ? 0 : 1;
    LED_TILT     = (mask & ALERT_TILT)     ? 0 : 1;
    LED_BREAK    = (mask & ALERT_BREAK)    ? 0 : 1;
}

void board_buzzer_start(u16 ms)
{
    ET0 = 0;
    g_buzzer_ticks = (u16)(ms * 2);
    if (g_buzzer_ticks != 0) {
        BUZZER = 0;                 /* Timer0 ISR toggles it at 1 kHz */
    } else {
        BUZZER = 1;
    }
    ET0 = 1;
}

void board_buzzer_stop(void)
{
    ET0 = 0;
    g_buzzer_ticks = 0;
    BUZZER = 1;
    ET0 = 1;
}

u8 board_key_raw(void)
{
    return (u8)KEY_PAUSE;           /* 0 while pressed */
}

u16 board_millis(void)
{
    u16 value;
    ET0 = 0;
    value = g_millis;
    ET0 = 1;
    return value;
}

void board_delay_ms(u16 ms)
{
    u16 start = board_millis();
    while ((u16)(board_millis() - start) < ms) {
        ;
    }
}
