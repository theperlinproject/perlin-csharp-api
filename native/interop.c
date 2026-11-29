/* Physical C ABI: pointer-sized addresses, fixed-width lengths and statuses.
   All actual requests and event decoding stay in the upstream generated SDK. */
#include "perlin_cs.h"
static perlin_str str(const char *p, uint32_t n) { return (perlin_str){ .data=p, .len=n }; }
int32_t pcs_log(const char *p, uint32_t n) { return pc_log(str(p,n)); }
int32_t pcs_message(const char *p, uint32_t n) { return pc_message(str(p,n)); }
int32_t pcs_toast(const char *p, uint32_t n, int32_t ms) { return pc_toast(str(p,n),ms); }
int32_t pcs_register_command(const char *a, uint32_t an, const char *b, uint32_t bn, const char *c, uint32_t cn) {
    return pc_register_command(str(a,an),str(b,bn),str(c,cn));
}
int32_t pcs_unregister_command(const char *p, uint32_t n) { return pc_unregister_command(str(p,n)); }
int32_t pcs_register_key(const char *a, uint32_t an, const char *b, uint32_t bn, const char *c, uint32_t cn) {
    return pc_register_key(str(a,an),str(b,bn),str(c,cn));
}
uint32_t pcs_revision(void) { return PERLIN_API_REVISION; }
#ifdef PERLIN_API_VERSION
uint32_t pcs_version(void) { return PERLIN_API_VERSION; }
#endif
