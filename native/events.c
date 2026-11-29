#include "perlin_cs.h"
/* Managed callbacks are synchronous; all string pointers are borrowed only
   for the callback. C# copies the UTF-8 into managed strings immediately. */
extern uint32_t pcs_managed_subscriptions(void);
extern void pcs_managed_enable(void);
extern void pcs_managed_disable(void);
extern void pcs_managed_tick(float dt, uint64_t tick);
extern void pcs_managed_frame(float dt, float fps, int32_t w, int32_t h);
extern void pcs_managed_chat(const char *sender, uint32_t sn, const char *msg, uint32_t mn);
extern void pcs_managed_key(const char *id, uint32_t n, uint32_t down);
extern void pcs_managed_command(const char *name, uint32_t nn, const char *args, uint32_t an, uint64_t player);

/* The managed flag values are not wire event IDs. Map through the C SDK. */
enum { TICK=1u, FRAME=2u, CHAT=4u, KEY=8u, COMMAND=16u };
static bool enabled, dispatching;
static _Alignas(8) uint8_t scratch[65536];
void pc_enable(void) {
    if (enabled) return;
    enabled=true;
    pcs_managed_enable();
}
void pc_disable(void) {
    if (!enabled) return;
    enabled=false;
    pcs_managed_disable();
}
uint32_t pc_subscriptions_word(uint32_t word) {
    uint32_t mask=pcs_managed_subscriptions(), bits=0;
#define ADD(id) do { if (word == (uint32_t)(id)/32u) bits |= UINT32_C(1) << ((uint32_t)(id)%32u); } while(0)
    ADD(PERLIN_EVENT_LOAD); ADD(PERLIN_EVENT_UNLOAD);
    if (mask&TICK) ADD(PERLIN_EVENT_TICK);
    if (mask&FRAME) ADD(PERLIN_EVENT_FRAME);
    if (mask&CHAT) ADD(PERLIN_EVENT_CHAT_RECEIVED);
    if (mask&KEY) ADD(PERLIN_EVENT_KEY);
    if (mask&COMMAND) ADD(PERLIN_EVENT_COMMAND);
#undef ADD
    return bits;
}
uint32_t pc_dispatch(uint32_t event, const void *data, uint32_t len) {
    if (dispatching) return 0; /* Perlin callbacks are serialized. */
    dispatching=true;
    if (event==PERLIN_EVENT_LOAD) { pc_enable(); goto done; }
    if (event==PERLIN_EVENT_UNLOAD) { pc_disable(); goto done; }
    if (!enabled || (!data && len) || !(pc_subscriptions_word(event/32u) & (UINT32_C(1) << (event%32u)))) goto done;
    if (!data) data="";
    perlin_arena a=perlin_arena_make(scratch,sizeof scratch);
    switch (event) {
        case PERLIN_EVENT_TICK: { PerlinEventTick e={0};
            if (!perlin_decode_event_tick(data,len,&e,&a)) pcs_managed_tick(e.dt,e.tick); break; }
        case PERLIN_EVENT_FRAME: { PerlinEventFrame e={0};
            if (!perlin_decode_event_frame(data,len,&e,&a)) pcs_managed_frame(e.dt,e.fps,e.guiWidth,e.guiHeight); break; }
        case PERLIN_EVENT_CHAT_RECEIVED: { PerlinEventChat e={0};
            if (!perlin_decode_event_chat_received(data,len,&e,&a)) pcs_managed_chat(e.sender.data,e.sender.len,e.message.data,e.message.len); break; }
        case PERLIN_EVENT_KEY: { PerlinEventKey e={0};
            if (!perlin_decode_event_key(data,len,&e,&a)) pcs_managed_key(e.id.data,e.id.len,e.down?1u:0u); break; }
        case PERLIN_EVENT_COMMAND: { PerlinEventCommand e={0};
            if (!perlin_decode_event_command(data,len,&e,&a)) pcs_managed_command(e.name.data,e.name.len,e.args.data,e.args.len,e.player); break; }
        default: break;
    }
done:
    dispatching=false; return 0;
}
