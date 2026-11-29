#include "perlin_cs.h"

_Static_assert(PERLIN_STATUS_OK == 0 && PERLIN_STATUS_UNKNOWN_OP == -1 &&
               PERLIN_STATUS_DENIED == -2 && PERLIN_STATUS_BAD_ARGUMENTS == -3 &&
               PERLIN_STATUS_UNAVAILABLE == -4 && PERLIN_STATUS_NOT_FOUND == -5 &&
               PERLIN_STATUS_FAILED == -6, "Update the C# Status facade for upstream ABI changes");

#ifndef PERLIN_CS_SCRATCH_BYTES
#define PERLIN_CS_SCRATCH_BYTES (128u * 1024u)
#endif
/* Calls and events are serialized by the Perlin host. No arena-owned value escapes. */
static _Alignas(8) uint8_t scratch[PERLIN_CS_SCRATCH_BYTES];
static perlin_arena frame(void) { return perlin_arena_make(scratch, sizeof scratch); }

int32_t pc_log(perlin_str text) {
    perlin_arena a = frame();
    PerlinLogRequest req = { .level = PERLIN_LOG_LEVEL_INFO, .text = text };
    return perlin_log(&req, &a);
}
int32_t pc_message(perlin_str text) {
    perlin_arena a = frame();
    PerlinLocalMessageRequest req = { .text = text };
    return perlin_local_message(&req, &a);
}
int32_t pc_toast(perlin_str text, int32_t milliseconds) {
    perlin_arena a = frame();
    PerlinToastRequest req = { .text = text, .ms = milliseconds };
    return perlin_toast(&req, &a);
}
int32_t pc_clock(int64_t *value) {
    perlin_arena a = frame();
    int64_t result = 0;
    int32_t status = perlin_clock(&result, &a);
    *value = status == PERLIN_STATUS_OK ? result : 0;
    return status;
}
int32_t pc_player_position(double *x, double *y, double *z) {
    perlin_arena a = frame();
    PerlinPlayerState result = {0};
    int32_t status = perlin_player_state(&result, &a);
    *x = status == PERLIN_STATUS_OK ? result.x : 0.0;
    *y = status == PERLIN_STATUS_OK ? result.y : 0.0;
    *z = status == PERLIN_STATUS_OK ? result.z : 0.0;
    return status;
}
int32_t pc_register_command(perlin_str name, perlin_str usage, perlin_str description) {
    perlin_arena a = frame();
    PerlinCommandRegisterRequest req = { .name = name, .usage = usage, .description = description };
    return perlin_command_register(&req, &a);
}
int32_t pc_unregister_command(perlin_str name) {
    perlin_arena a = frame();
    PerlinCommandUnregisterRequest req = { .name = name };
    return perlin_command_unregister(&req, &a);
}
int32_t pc_register_key(perlin_str id, perlin_str label, perlin_str fallback) {
    perlin_arena a = frame();
    PerlinKeyRegisterRequest req = { .id = id, .label = label, .fallback = fallback };
    return perlin_key_register(&req, &a);
}
bool pc_text_equals(perlin_str left, perlin_str right) {
    if (left.len != right.len) return false;
    for (uint32_t i = 0; i < left.len; ++i)
        if (left.data[i] != right.data[i]) return false;
    return true;
}
