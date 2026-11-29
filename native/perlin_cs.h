#ifndef PERLIN_CS_H
#define PERLIN_CS_H
#include "perlin.h"
#include <stdbool.h>

/* All host operations use the generated C SDK; there is no second wire codec. */
int32_t pc_log(perlin_str text);
int32_t pc_message(perlin_str text);
int32_t pc_toast(perlin_str text, int32_t milliseconds);
int32_t pc_clock(int64_t *value);
int32_t pc_player_position(double *x, double *y, double *z);
int32_t pc_register_command(perlin_str name, perlin_str usage, perlin_str description);
int32_t pc_unregister_command(perlin_str name);
int32_t pc_register_key(perlin_str id, perlin_str label, perlin_str fallback);
bool pc_text_equals(perlin_str left, perlin_str right);

/* Called by the ABI adapter generated from an upstream reference module. */
void pc_enable(void);
void pc_disable(void);
uint32_t pc_dispatch(uint32_t event, const void *data, uint32_t len);
uint32_t pc_subscriptions_word(uint32_t word);
void *pc_alloc(uint32_t size);
void pc_free(void *ptr);
#endif
