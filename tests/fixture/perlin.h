/* TEST DOUBLE ONLY. Production builds must use the upstream perlin.h. */
#ifndef PERLIN_FIXTURE_H
#define PERLIN_FIXTURE_H
#include "perlin_abi.h"
#define PERLIN_EXPORT(name) __attribute__((export_name(#name)))
#endif
