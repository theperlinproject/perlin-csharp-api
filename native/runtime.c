#include "perlin_cs.h"

/* A bounded allocator for host-owned event payloads. Unlike a wrapping bump
   allocator it never silently overwrites a live allocation. No libc or WASI. */
#ifndef PERLIN_CS_EVENT_BYTES
#define PERLIN_CS_EVENT_BYTES (1024u * 1024u)
#endif
#define SLOT_COUNT 64
static _Alignas(8) uint8_t event_buffer[PERLIN_CS_EVENT_BYTES];
static void *slots[SLOT_COUNT];
static size_t top;
static unsigned live;
void *pc_alloc(uint32_t size) {
    size_t n = size ? (size_t)size : 1u;
    if (n > sizeof event_buffer || n > SIZE_MAX - 7u) return NULL;
    n = (n + 7u) & ~(size_t)7u;
    if (n > sizeof event_buffer - top || live == SLOT_COUNT) return NULL;
    for (unsigned i = 0; i < SLOT_COUNT; ++i) {
        if (!slots[i]) {
            slots[i] = event_buffer + top;
            top += n;
            ++live;
            return slots[i];
        }
    }
    return NULL;
}
void pc_free(void *ptr) {
    if (!ptr) return;
    for (unsigned i = 0; i < SLOT_COUNT; ++i) {
        if (slots[i] == ptr) {
            slots[i] = NULL;
            if (--live == 0) top = 0;
            return;
        }
    }
}
/* Clang may lower SDK builtins to these symbols even in a freestanding build.
   Compile this file with -fno-builtin to prevent recursive optimization. */
void *memcpy(void *dest, const void *src, size_t n) {
    unsigned char *d = dest;
    const unsigned char *s = src;
    for (size_t i = 0; i < n; ++i) d[i] = s[i];
    return dest;
}
void *memset(void *dest, int value, size_t n) {
    unsigned char *d = dest;
    for (size_t i = 0; i < n; ++i) d[i] = (unsigned char)value;
    return dest;
}
void *memmove(void *dest, const void *src, size_t n) {
    unsigned char *d = dest;
    const unsigned char *s = src;
    if ((uintptr_t)d <= (uintptr_t)s) {
        for (size_t i = 0; i < n; ++i) d[i] = s[i];
    } else {
        while (n) { --n; d[n] = s[n]; }
    }
    return dest;
}
