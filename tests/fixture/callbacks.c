/* C-only managed callback stand-in, never a compiled C# guest. */
#include "perlin_cs.h"
static uint32_t ticks;
static perlin_str str(const char *p,uint32_t n) { return (perlin_str){.data=p,.len=n}; }
#define STR(x) str(x,sizeof(x)-1)
uint32_t pcs_managed_subscriptions(void) { return 1u|4u|8u|16u; }
void pcs_managed_enable(void) { ticks=0; pc_log(STR("Hello from C#!")); pc_register_command(STR("csharphello"),STR("/csharphello"),STR("Say hello from C#")); pc_register_key(STR("hello"),STR("C# greeting"),STR("H")); }
void pcs_managed_disable(void) { pc_unregister_command(STR("csharphello")); pc_log(STR("C# plugin disabled")); }
void pcs_managed_tick(float dt,uint64_t tick) { (void)dt;(void)tick; if(++ticks==20){ int64_t now; ticks=0; if(pc_clock(&now)==0 && now>0)pc_log(STR("C# clock is working")); } }
void pcs_managed_frame(float dt,float fps,int32_t w,int32_t h) {(void)dt;(void)fps;(void)w;(void)h;}
static void greet(void) { double x,y,z; pc_message(STR("Hello from C# \xe2\x80\x94 powered by Perlin!")); if(pc_player_position(&x,&y,&z)==0 && y>100)pc_toast(STR("You're high up!"),1500); }
void pcs_managed_command(const char *p,uint32_t n,const char *args,uint32_t an,uint64_t player) {(void)args;(void)an;(void)player;if(pc_text_equals(str(p,n),STR("csharphello")))greet();}
void pcs_managed_key(const char *p,uint32_t n,uint32_t down) {if(down && pc_text_equals(str(p,n),STR("hello")))greet();}
void pcs_managed_chat(const char *s,uint32_t sn,const char *p,uint32_t n) {if(pc_text_equals(str(p,n),STR("hello c#")))pc_log(str(s,sn));}
/* Freestanding fixture only: NetWasm supplies its own libc in production. */
void *memcpy(void *dst,const void *src,size_t n) {
    unsigned char *d=dst;const unsigned char *s=src;
    for(size_t i=0;i<n;++i)d[i]=s[i];return dst;
}
void *memset(void *dst,int v,size_t n) {
    unsigned char *d=dst;for(size_t i=0;i<n;++i)d[i]=(unsigned char)v;return dst;
}
