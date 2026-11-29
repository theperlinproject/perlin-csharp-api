/* TEST DOUBLE ONLY. An independently implemented subset for offline tests;
   it is not the upstream SDK and must never be shipped as a plugin dependency. */
#ifndef PERLIN_FIXTURE_ABI_H
#define PERLIN_FIXTURE_ABI_H
#include <stdint.h>
#include <stddef.h>
#define PERLIN_API_REVISION 3u
#define PERLIN_API_VERSION 1u
#define PERLIN_STATUS_OK 0
#define PERLIN_STATUS_UNKNOWN_OP -1
#define PERLIN_STATUS_DENIED -2
#define PERLIN_STATUS_BAD_ARGUMENTS -3
#define PERLIN_STATUS_UNAVAILABLE -4
#define PERLIN_STATUS_NOT_FOUND -5
#define PERLIN_STATUS_FAILED -6
#define PERLIN_LOG_LEVEL_INFO 1
#define PERLIN_EVENT_LOAD 1
#define PERLIN_EVENT_UNLOAD 2
#define PERLIN_EVENT_TICK 3
#define PERLIN_EVENT_FRAME 4
#define PERLIN_EVENT_CHAT_RECEIVED 5
#define PERLIN_EVENT_KEY 9
#define PERLIN_EVENT_COMMAND 10

typedef struct {const char *data; uint32_t len;} perlin_str;
typedef struct {uint8_t *base; size_t cap; size_t used;} perlin_arena;
static inline perlin_arena perlin_arena_make(void *p,size_t n) {return (perlin_arena){p,n,0};}
__attribute__((import_module("perlin"), import_name("call")))
int32_t perlin_call(uint32_t op,const void *in,uint32_t len,void *out,uint32_t cap);

typedef struct {int32_t level; perlin_str text;} PerlinLogRequest;
typedef struct {perlin_str text;} PerlinLocalMessageRequest;
typedef struct {perlin_str text; int32_t ms;} PerlinToastRequest;
typedef struct {double x,y,z;} PerlinPlayerState;
typedef struct {perlin_str name,usage,description;} PerlinCommandRegisterRequest;
typedef struct {perlin_str name;} PerlinCommandUnregisterRequest;
typedef struct {perlin_str id,label,fallback;} PerlinKeyRegisterRequest;
/* Small test-specific writer/reader. All actual bindings call the real C SDK. */
typedef struct {uint8_t *p; size_t cap,len; int bad;} FWrite;
static inline void fw_raw(FWrite *w,const void *v,size_t n) {
    if (n>w->cap-w->len) {w->bad=1;return;}
    __builtin_memcpy(w->p+w->len,v,n); w->len+=n;
}
static inline void fw_str(FWrite *w,perlin_str s) {fw_raw(w,&s.len,4);fw_raw(w,s.data,s.len);}
static inline FWrite fw(perlin_arena *a) {return (FWrite){a->base,a->cap/2,0,0};}
static inline int32_t fw_call(FWrite *w,uint32_t op,perlin_arena *a) {
    if(w->bad)return -3;
    int32_t rc=perlin_call(op,w->p,(uint32_t)w->len,a->base+a->cap/2,(uint32_t)(a->cap/2));
    return rc<0?rc:0;
}
static inline int32_t perlin_log(const PerlinLogRequest *v,perlin_arena *a) {FWrite w=fw(a);fw_raw(&w,&v->level,4);fw_str(&w,v->text);return fw_call(&w,1,a);}
static inline int32_t perlin_local_message(const PerlinLocalMessageRequest *v,perlin_arena *a) {FWrite w=fw(a);fw_str(&w,v->text);return fw_call(&w,0x702,a);}
static inline int32_t perlin_toast(const PerlinToastRequest *v,perlin_arena *a) {FWrite w=fw(a);fw_str(&w,v->text);fw_raw(&w,&v->ms,4);return fw_call(&w,0x706,a);}
static inline int32_t perlin_command_register(const PerlinCommandRegisterRequest *v,perlin_arena *a) {FWrite w=fw(a);fw_str(&w,v->name);fw_str(&w,v->usage);fw_str(&w,v->description);return fw_call(&w,0x703,a);}
static inline int32_t perlin_command_unregister(const PerlinCommandUnregisterRequest *v,perlin_arena *a) {FWrite w=fw(a);fw_str(&w,v->name);return fw_call(&w,0x704,a);}
static inline int32_t perlin_key_register(const PerlinKeyRegisterRequest *v,perlin_arena *a) {FWrite w=fw(a);fw_str(&w,v->id);fw_str(&w,v->label);fw_str(&w,v->fallback);return fw_call(&w,0x602,a);}
static inline int32_t perlin_clock(int64_t *v,perlin_arena *a) {int32_t rc=perlin_call(3,0,0,a->base,8);if(rc<0)return rc;if(rc!=8)return -6;__builtin_memcpy(v,a->base,8);return 0;}
/* Offline smoke only tests the unavailable path for player state. */
static inline int32_t perlin_player_state(PerlinPlayerState *v,perlin_arena *a) {(void)v;int32_t rc=perlin_call(0x100,0,0,a->base,1024);return rc<0?rc:-6;}

typedef struct {const uint8_t *p; size_t left; int bad;} FRead;
static inline void fr_raw(FRead *r,void *out,size_t n) {
    if(r->bad||r->left<n){r->bad=1;__builtin_memset(out,0,n);return;}
    __builtin_memcpy(out,r->p,n);r->p+=n;r->left-=n;
}
static inline perlin_str fr_str(FRead *r) {uint32_t n=0;fr_raw(r,&n,4);if(r->bad||n>r->left){r->bad=1;return (perlin_str){0,0};}perlin_str s={(const char*)r->p,n};r->p+=n;r->left-=n;return s;}
typedef struct {float dt;uint64_t tick;} PerlinEventTick;
typedef struct {float dt,fps;int32_t guiWidth,guiHeight;} PerlinEventFrame;
typedef struct {int32_t type;perlin_str sender,message,raw;} PerlinEventChat;
typedef struct {perlin_str id;uint8_t down;} PerlinEventKey;
typedef struct {perlin_str name,args;uint64_t player;} PerlinEventCommand;
static inline int perlin_decode_event_tick(const void *d,uint32_t n,PerlinEventTick *v,perlin_arena *a){(void)a;FRead r={d,n,0};fr_raw(&r,&v->dt,4);fr_raw(&r,&v->tick,8);return r.bad?-3:0;}
static inline int perlin_decode_event_frame(const void *d,uint32_t n,PerlinEventFrame *v,perlin_arena *a){(void)a;FRead r={d,n,0};fr_raw(&r,&v->dt,4);fr_raw(&r,&v->fps,4);fr_raw(&r,&v->guiWidth,4);fr_raw(&r,&v->guiHeight,4);return r.bad?-3:0;}
static inline int perlin_decode_event_chat_received(const void *d,uint32_t n,PerlinEventChat *v,perlin_arena *a){(void)a;FRead r={d,n,0};fr_raw(&r,&v->type,4);v->sender=fr_str(&r);v->message=fr_str(&r);v->raw=fr_str(&r);return r.bad?-3:0;}
static inline int perlin_decode_event_key(const void *d,uint32_t n,PerlinEventKey *v,perlin_arena *a){(void)a;FRead r={d,n,0};v->id=fr_str(&r);fr_raw(&r,&v->down,1);return r.bad?-3:0;}
static inline int perlin_decode_event_command(const void *d,uint32_t n,PerlinEventCommand *v,perlin_arena *a){(void)a;FRead r={d,n,0};v->name=fr_str(&r);v->args=fr_str(&r);fr_raw(&r,&v->player,8);return r.bad?-3:0;}
#endif
