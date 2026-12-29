#ifndef SITGUARD_BOARD_H
#define SITGUARD_BOARD_H

#include "config.h"

void board_init(void);
void board_set_leds(u8 mask);
void board_buzzer_start(u16 ms);
void board_buzzer_stop(void);
u8 board_key_raw(void);
u16 board_millis(void);
void board_delay_ms(u16 ms);

#endif
