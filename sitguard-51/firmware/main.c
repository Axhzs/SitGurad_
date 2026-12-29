#include <reg52.h>
#include "config.h"
#include "board.h"
#include "uart.h"

static u8 g_paused = 0;
static u8 g_alert_mask = 0;
static u8 g_last_mask = 0;

static u8 g_parser_state = 0;
static u8 g_parser_cmd = 0;
static u8 g_parser_data = 0;

static void send_frame(u8 cmd, u8 payload)
{
    u8 checksum = (u8)(FRAME_HEAD ^ FRAME_SYNC ^ cmd ^ payload);

    uart_send_byte(FRAME_HEAD);
    uart_send_byte(FRAME_SYNC);
    uart_send_byte(cmd);
    uart_send_byte(payload);
    uart_send_byte(checksum);
}

static void apply_outputs(void)
{
    if (g_paused) {
        board_set_leds(0);
    } else {
        board_set_leds(g_alert_mask);
    }
}

static void set_paused(u8 paused)
{
    g_paused = paused ? 1 : 0;
    if (g_paused) {
        board_buzzer_stop();
    }
    apply_outputs();
}

static void set_alert_mask(u8 mask)
{
    u8 new_bits;

    mask &= ALERT_MASK_ALL;
    g_alert_mask = mask;

    if (!g_paused) {
        board_set_leds(g_alert_mask);
        new_bits = (u8)(g_alert_mask & (u8)(~g_last_mask));
        if (new_bits != 0) {
            if (new_bits & ALERT_BREAK) {
                board_buzzer_start(BEEP_LONG_MS);
            } else {
                board_buzzer_start(BEEP_SHORT_MS);
            }
        }
    } else {
        board_set_leds(0);
    }
    g_last_mask = g_alert_mask;
}

static void toggle_pause(void)
{
    g_paused = !g_paused;
    if (g_paused) {
        board_buzzer_stop();
    }
    apply_outputs();
    send_frame(CMD_EVT_BUTTON, g_paused);
}

static void parser_feed(u8 value)
{
    switch (g_parser_state) {
    case 0:
        if (value == FRAME_HEAD) {
            g_parser_state = 1;
        }
        break;

    case 1:
        if (value == FRAME_SYNC) {
            g_parser_state = 2;
        } else if (value == FRAME_HEAD) {
            g_parser_state = 1;
        } else {
            g_parser_state = 0;
        }
        break;

    case 2:
        g_parser_cmd = value;
        g_parser_state = 3;
        break;

    case 3:
        g_parser_data = value;
        g_parser_state = 4;
        break;

    case 4:
        if (value == (u8)(FRAME_HEAD ^ FRAME_SYNC ^ g_parser_cmd ^ g_parser_data)) {
            if (g_parser_cmd == CMD_SET_ALERT) {
                set_alert_mask(g_parser_data);
            } else if (g_parser_cmd == CMD_SET_PAUSED) {
                set_paused(g_parser_data & 0x01);
            }
        }
        g_parser_state = 0;
        break;

    default:
        g_parser_state = 0;
        break;
    }
}

static void key_task(void)
{
    static u8 key_stable = 1;
    static u8 key_last = 1;
    static u16 key_change_ms = 0;
    u8 raw = board_key_raw();
    u16 now = board_millis();

    if (raw != key_last) {
        key_last = raw;
        key_change_ms = now;
    }

    if ((u16)(now - key_change_ms) >= BUTTON_DEBOUNCE_MS) {
        if (raw != key_stable) {
            key_stable = raw;
            if (key_stable == 0) {
                toggle_pause();
            }
        }
    }
}

static void self_test(void)
{
    board_set_leds(ALERT_MASK_ALL);
    board_buzzer_start(300);
    board_delay_ms(1000);
    board_set_leds(0);
    board_buzzer_stop();
    board_delay_ms(200);
}

void main(void)
{
    u8 value;

    board_init();
    uart_init();
    EA = 1;

    self_test();
    send_frame(CMD_EVT_HELLO, 0x01);

    while (1) {
        while (uart_available()) {
            value = uart_read();
            parser_feed(value);
        }
        key_task();
    }
}
