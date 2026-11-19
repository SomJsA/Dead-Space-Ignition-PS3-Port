/* Re-run the selected public 8770 wrapper against actual native snapshots. */
#define main unused_sdk_handoff_main
#include "test_spu_interpreter_handoff.c"
#undef main
#include "spu_helpers.h"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#undef assert
#define assert(c) do { if (!(c)) { fprintf(stderr,"CHECK failed: %s at %d\n",#c,__LINE__); exit(2); } } while (0)
#endif

extern void spujob_21C3442AD039099A_56320_spu_func_00008770(spu_context*);
#ifdef DSIGN_CALLER_CACHE_TEST
extern void dsign_geometry_capture_00008770_reference(spu_context*);
static spu_context initial_ctx, reference_ctx;
#endif
extern void spujob_21C3442AD039099A_56320_spu_recomp_register(void);
static unsigned char expected_ls[SPU_LS_SIZE];
static u128 expected_gpr[128];

static _Noreturn void external_channel(const char* name, uint32_t channel) {
    fprintf(stderr,"BLOCKED uncaptured external channel %s %u at pc %05X\n",name,channel,ctx.pc);
    exit(73);
}
u128 spu_rdch(spu_context* c, uint32_t channel) { (void)c; external_channel("read",channel); }
void spu_wrch(spu_context* c, uint32_t channel, u128 value) { (void)c;(void)value;external_channel("write",channel); }
uint32_t spu_rchcnt(spu_context* c, uint32_t channel) { (void)c;external_channel("count",channel); }

static void path_for(char* path, size_t size, const char* prefix, const char* suffix) {
    assert(snprintf(path,size,"%s%s",prefix,suffix)<(int)size);
}
static void read_binary(const char* prefix,const char* suffix,void* data,size_t size) {
    char path[4096];path_for(path,sizeof path,prefix,suffix);FILE* f=fopen(path,"rb");
    assert(f && fread(data,1,size,f)==size && fgetc(f)==EOF);fclose(f);
}
static void read_json(const char* prefix,const char* suffix,char* json,size_t size) {
    char path[4096];path_for(path,sizeof path,prefix,suffix);FILE* f=fopen(path,"rb");assert(f);
    size_t bytes=fread(json,1,size-1,f);assert(fgetc(f)==EOF);json[bytes]=0;fclose(f);
}
static uint32_t number(const char* json,const char* name) {
    char key[80];assert(snprintf(key,sizeof key,"\"%s\":",name)<(int)sizeof key);
    const char* at=strstr(json,key);assert(at);at+=strlen(key);
    char* end;unsigned long value=strtoul(at,&end,10);assert(end!=at);return (uint32_t)value;
}
static unsigned differences(const void* a,const void* b,size_t size) {
    const unsigned char* x=a;const unsigned char* y=b;unsigned n=0;
    for(size_t i=0;i<size;++i)n+=x[i]!=y[i];return n;
}
#ifndef DSIGN_REPLAY_MAIN_NAME
#define DSIGN_REPLAY_MAIN_NAME main
#endif
int DSIGN_REPLAY_MAIN_NAME(int argc,char** argv) {
#ifdef _WIN32
    _set_error_mode(_OUT_TO_STDERR);_set_abort_behavior(0,_WRITE_ABORT_MSG|_CALL_REPORTFAULT);
    SetErrorMode(SEM_FAILCRITICALERRORS|SEM_NOGPFAULTERRORBOX);
#endif
    assert(argc==2);char before[4096],after[4096];
    read_json(argv[1],".json",before,sizeof before);read_json(argv[1],".after.json",after,sizeof after);
    assert(number(before,"entry")==0x8770 && number(before,"image")==202);
    spu_context_init(&ctx,0);read_binary(argv[1],".ls.bin",ctx.ls,SPU_LS_SIZE);
    read_binary(argv[1],".gpr.bin",ctx.gpr,sizeof ctx.gpr);
    read_binary(argv[1],".after.ls.bin",expected_ls,sizeof expected_ls);
    read_binary(argv[1],".after.gpr.bin",expected_gpr,sizeof expected_gpr);
    ctx.image_id=202;ctx.pc=number(before,"pc");ctx.status=number(before,"status");
    ctx.host_depth=number(before,"host_depth");ctx.int_enable=number(before,"int_enable");
    ctx.event_status=number(before,"event_status");ctx.event_mask=number(before,"event_mask");
    ctx.srr0=number(before,"srr0");ctx.stop_code=number(before,"stop_code");
    g_spu_ls_rdiag=g_spu_ls_wdiag=0;g_spu_trampoline_fn=NULL;
#ifdef DSIGN_CALLER_CACHE_TEST
    initial_ctx=ctx;
#endif
    unsigned scoped_float=0,host_restored=1;
#ifdef SPU_X86_FLOAT_RZ_AVAILABLE
    uint64_t float_outer=~0ull;
    const char* float_request=getenv("SPU_FLOAT_RZ");
    if(float_request && !strcmp(float_request,"1")){
        float_outer=spu_x86_float_scope_enter();
        assert(float_outer!=~0ull && spu_x86_float_rz_active());
        scoped_float=1;
        fprintf(stderr,"[geometry-replay-rz] active=1 mxcsr=%08X\n",_mm_getcsr());
    }
#endif
    spu_begin_image(202);spujob_21C3442AD039099A_56320_spu_recomp_register();
    spujob_21C3442AD039099A_56320_spu_func_00008770(&ctx);
    const unsigned regs=differences(ctx.gpr,expected_gpr,sizeof ctx.gpr);
    const unsigned local=differences(ctx.ls,expected_ls,SPU_LS_SIZE);
    const unsigned controls=(ctx.pc!=number(after,"pc"))+(ctx.image_id!=(int)number(after,"image"))+
        (ctx.status!=number(after,"status"))+(ctx.host_depth!=number(after,"host_depth"))+
        (ctx.int_enable!=number(after,"int_enable"))+(ctx.event_status!=number(after,"event_status"))+
        (ctx.event_mask!=number(after,"event_mask"))+(ctx.srr0!=number(after,"srr0"))+
        (ctx.stop_code!=number(after,"stop_code"));
    const uint32_t native_pc=ctx.pc;
    unsigned additional=0,cases=0;
#ifdef DSIGN_CALLER_CACHE_TEST
    /* Real reference-equivalence controls for cached IRQ exits, nested calls
     * and diagnostic fallback. Compare the whole context plus scheduling. */
    for(unsigned test=0;test<3;++test){
        ctx=initial_ctx;g_spu_trampoline_fn=NULL;g_spu_ls_rdiag=(test==2);
        if(test==0){ctx.int_enable=1;ctx.event_status=ctx.event_mask=1;}
        if(test==1)ctx.host_depth=1;
        dsign_geometry_capture_00008770_reference(&ctx);reference_ctx=ctx;
        void (*pending)(spu_context*)=g_spu_trampoline_fn;
        ctx=initial_ctx;g_spu_trampoline_fn=NULL;g_spu_ls_rdiag=(test==2);
        if(test==0){ctx.int_enable=1;ctx.event_status=ctx.event_mask=1;}
        if(test==1)ctx.host_depth=1;
        spujob_21C3442AD039099A_56320_spu_func_00008770(&ctx);
        additional+=differences(&ctx,&reference_ctx,sizeof ctx)+(g_spu_trampoline_fn!=pending);
        ++cases;
    }
#endif
#ifdef SPU_X86_FLOAT_RZ_AVAILABLE
    spu_x86_float_scope_leave(float_outer);
    if(float_outer!=~0ull)host_restored=_mm_getcsr()==(uint32_t)float_outer && g_spu_x86_float_rz_active==((float_outer>>32)&1u);
    assert(host_restored);
#endif
    printf("{\"register_byte_differences\":%u,\"local_store_byte_differences\":%u,\"control_field_differences\":%u,\"return_pc\":%u,\"additional_reference_cases\":%u,\"additional_case_byte_differences\":%u,\"external_channels_allowed\":false,\"scoped_float_rz\":%u,\"host_float_state_restored\":%u}\n",regs,local,controls,native_pc,cases,additional,scoped_float,host_restored);
    return regs||local||controls||additional ? 1 : 0;
}
