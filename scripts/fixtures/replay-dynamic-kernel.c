/* Replay a real reference-interpreter entry/return pair, with NO fake DMA. */
#define main unused_sdk_handoff_main
#include "test_spu_interpreter_handoff.c"
#undef main
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#undef assert
#define assert(c) do { if (!(c)) { fprintf(stderr,"CHECK failed: %s at %d\n",#c,__LINE__); exit(2); } } while (0)
#endif
#include "dynamic_kernel_bytes.h"
#include "spu_recomp.h"
#ifdef DSIGN_REPLAY_INLINE
extern int spu_interp_step_hook(spu_context*);
#endif
static uint8_t expected_ls[SPU_LS_SIZE];
static u128 expected_gpr[128];
static _Noreturn void external(const char* name,uint32_t channel) {
    fprintf(stderr,"BLOCKED uncaptured channel %s %u pc=%05X\n",name,channel,ctx.pc);exit(73);
}
u128 spu_rdch(spu_context* c,uint32_t ch){(void)c;external("read",ch);}
void spu_wrch(spu_context* c,uint32_t ch,u128 value){(void)c;(void)value;external("write",ch);}
uint32_t spu_rchcnt(spu_context* c,uint32_t ch){(void)c;external("count",ch);}
static void binary(const char* prefix,const char* suffix,void* data,size_t size){
    char path[4096];assert(snprintf(path,sizeof path,"%s%s",prefix,suffix)<sizeof path);
    FILE* f=fopen(path,"rb");assert(f && fread(data,1,size,f)==size && fgetc(f)==EOF);fclose(f);
}
static void metadata(const char* prefix,const char* suffix,char* data,size_t size){
    char path[4096];assert(snprintf(path,sizeof path,"%s%s",prefix,suffix)<sizeof path);
    FILE* f=fopen(path,"rb");assert(f);size_t n=fread(data,1,size-1,f);assert(fgetc(f)==EOF);data[n]=0;fclose(f);
}
static uint32_t number(const char* json,const char* name){
    char key[80];assert(snprintf(key,sizeof key,"\"%s\":",name)<sizeof key);
    const char* at=strstr(json,key);assert(at);at+=strlen(key);char* end;
    unsigned long n=strtoul(at,&end,10);assert(end!=at);return (uint32_t)n;
}
static unsigned diff(const void* a,const void* b,size_t n){
    unsigned count=0;const uint8_t* x=a;const uint8_t* y=b;
    for(size_t i=0;i<n;++i)count+=x[i]!=y[i];return count;
}
static void dump_state_if_requested(const char* variant, const spu_context* c) {
    const char* prefix = getenv("REPLAY_DUMP_PREFIX");
    if (!prefix || !*prefix) return;
    char path[4096];
    if (snprintf(path,sizeof path,"%s-%s.gpr.bin",prefix,variant) >= (int)sizeof path) return;
    FILE* f=fopen(path,"wb"); if (f) { fwrite(c->gpr,1,sizeof c->gpr,f); fclose(f); }
    if (snprintf(path,sizeof path,"%s-%s.ls.bin",prefix,variant) >= (int)sizeof path) return;
    f=fopen(path,"wb"); if (f) { fwrite(c->ls,1,SPU_LS_SIZE,f); fclose(f); }
}
int main(int argc,char** argv){
#ifdef _WIN32
    _set_error_mode(_OUT_TO_STDERR);_set_abort_behavior(0,_WRITE_ABORT_MSG|_CALL_REPORTFAULT);
    SetErrorMode(SEM_FAILCRITICALERRORS|SEM_NOGPFAULTERRORBOX);
#endif
    assert(argc==3);const int compiled=!strcmp(argv[2],"compiled");
    assert(compiled || !strcmp(argv[2],"reference"));char before[4096],after[4096];
    metadata(argv[1],".json",before,sizeof before);metadata(argv[1],".after.json",after,sizeof after);
    assert(number(before,"entry")==DSIGN_REPLAY_ENTRY && number(before,"image")==DSIGN_REPLAY_IMAGE && !number(before,"int_enable"));
    spu_context_init(&ctx,0);binary(argv[1],".ls.bin",ctx.ls,SPU_LS_SIZE);binary(argv[1],".gpr.bin",ctx.gpr,sizeof ctx.gpr);
    binary(argv[1],".after.ls.bin",expected_ls,SPU_LS_SIZE);binary(argv[1],".after.gpr.bin",expected_gpr,sizeof expected_gpr);
#define LOAD(field) ctx.field=number(before,#field)
    ctx.image_id=DSIGN_REPLAY_IMAGE;LOAD(pc);LOAD(status);LOAD(host_depth);LOAD(int_enable);LOAD(event_status);LOAD(event_mask);LOAD(srr0);LOAD(stop_code);LOAD(drain_ret_pc);
#undef LOAD
    assert(!number(before,"trampoline_pending"));g_spu_trampoline_fn=NULL;g_spu_ls_rdiag=g_spu_ls_wdiag=0;
#ifdef DSIGN_REPLAY_INLINE
#ifdef _WIN32
    assert(!_putenv_s("DSIGN_DYNAMIC_KERNEL",compiled?"2":"1"));
#else
    assert(!setenv("DSIGN_DYNAMIC_KERNEL",compiled?"2":"1",1));
#endif
    assert(spu_interp_step_hook(&ctx));
#else
    if(compiled){
        if(DSIGN_REPLAY_ENTRY==DSIGN_KERNEL_ENTRY)DSIGN_KERNEL_ENTRY_FN(&ctx);
#ifdef DSIGN_KERNEL_SECONDARY_ENTRY
        else if(DSIGN_REPLAY_ENTRY==DSIGN_KERNEL_SECONDARY_ENTRY)DSIGN_KERNEL_SECONDARY_ENTRY_FN(&ctx);
#endif
        else { fprintf(stderr,"BLOCKED unknown replay entry 0x%X\n",DSIGN_REPLAY_ENTRY); exit(74); }
    } else {uint32_t ret=ctx.gpr[0]._u32[0] & SPU_LS_MASK;assert(spu_interp_run_until(&ctx,DSIGN_REPLAY_ENTRY,ret)==ret);if(ctx.host_depth==0)g_spu_trampoline_fn=spu_indirect_branch;}
#endif
    unsigned controls=ctx.image_id!=(int)number(after,"image");
#define COMPARE(field) controls+=(ctx.field!=number(after,#field))
    COMPARE(pc);COMPARE(status);COMPARE(host_depth);COMPARE(int_enable);COMPARE(event_status);COMPARE(event_mask);COMPARE(srr0);COMPARE(stop_code);COMPARE(drain_ret_pc);
#undef COMPARE
    controls+=(!!g_spu_trampoline_fn!=number(after,"trampoline_pending"));
    dump_state_if_requested(argv[2], &ctx);
    unsigned regs=diff(ctx.gpr,expected_gpr,sizeof ctx.gpr),ls=diff(ctx.ls,expected_ls,SPU_LS_SIZE);
    printf("{\"variant\":\"%s\",\"register_byte_differences\":%u,\"local_store_byte_differences\":%u,\"control_field_differences\":%u,\"return_pc\":%u,\"external_channels_allowed\":false}\n",argv[2],regs,ls,controls,ctx.pc);
    return regs||ls||controls ? 1 : 0;
}
