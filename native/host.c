/* NetWasm's no-WASI CoreModule backend binds the one host call using its
   scalar WIT import. This definition resolves the C SDK's undefined linker
   symbol, so there is no second native import or duplicate wire codec. */
#include <stdint.h>
#include <stddef.h>
#ifndef PERLIN_CS_HOST_SYMBOL
#define PERLIN_CS_HOST_SYMBOL perlin_call
#endif
extern int32_t pcs_managed_call(uint32_t op, uintptr_t in, uint32_t len, uintptr_t out, uint32_t cap);
int32_t PERLIN_CS_HOST_SYMBOL(uint32_t op,const void *in,uint32_t len,void *out,uint32_t cap) {
    return pcs_managed_call(op,(uintptr_t)in,len,(uintptr_t)out,cap);
}
