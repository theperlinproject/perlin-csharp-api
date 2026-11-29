/* Offline ABI-shape fixture, NOT a confirmed upstream runtime. */
#include "perlin.h"
PERLIN_EXPORT(perlin_alloc) void *perlin_alloc(uint32_t n) {(void)n;return 0;}
PERLIN_EXPORT(perlin_free) void perlin_free(void *p) {(void)p;}
PERLIN_EXPORT(perlin_api_revision) uint32_t perlin_api_revision(void) {return 3;}
#ifndef TEST_SPLIT_ONLY
PERLIN_EXPORT(perlin_subscriptions) uint32_t perlin_subscriptions(void) {return 0;}
#endif
PERLIN_EXPORT(perlin_subscriptions_hi) uint32_t perlin_subscriptions_hi(void) {return 0;}
PERLIN_EXPORT(perlin_subscriptions_lo) uint32_t perlin_subscriptions_lo(void) {return 0;}
#ifndef TEST_SPLIT_ONLY
PERLIN_EXPORT(perlin_subscriptions_word) uint32_t perlin_subscriptions_word(uint32_t word) {(void)word;return 0;}
#endif
PERLIN_EXPORT(perlin_event) uint32_t perlin_event(uint32_t event,const void *data,uint32_t len) {return (uint32_t)perlin_call(event,data,len,0,0);}
