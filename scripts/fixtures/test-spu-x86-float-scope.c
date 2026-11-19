/* Link the actual SPU runtime, never a replacement scope implementation. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include "spu_helpers.h"
#include "spu_interp.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef SPU_X86_FLOAT_RZ_AVAILABLE
#error "The scoped AVX2/FMA implementation must actually be compiled"
#endif

uint8_t* vm_base;
uint32_t ppu_vm_size;
extern int spu_run_with_halt(void (*)(spu_context*), spu_context*);
extern void spu_halt(spu_context*);
static SPU_THREAD_LOCAL spu_context ctx, inner;
static SPU_THREAD_LOCAL uint32_t seen, nested_seen;
static SPU_THREAD_LOCAL unsigned seen_active, nested_active;
static unsigned checks;
static int enabled;

static void require(int ok, const char* what) {
    __atomic_fetch_add(&checks, 1, __ATOMIC_RELAXED);
    if (!ok) { fprintf(stderr,"FAIL %s thread=%lu mxcsr=%08X active=%u\n",what,GetCurrentThreadId(),_mm_getcsr(),g_spu_x86_float_rz_active); exit(1); }
}
static void record(void) { seen=_mm_getcsr(); seen_active=g_spu_x86_float_rz_active; }
static void leaf_return(spu_context* c) { (void)c; record(); }
static void leaf_halt(spu_context* c) { record(); c->status=SPU_STATUS_STOPPED_BY_STOP; spu_halt(c); }
static void leaf_constants(spu_context* c) {
    (void)c; record();
    if (enabled) {
        u128 x,y,z; memset(&x,0,sizeof x);memset(&y,0,sizeof y);memset(&z,0,sizeof z);
        for(int k=0;k<4;k++){x._u32[k]=0x3F800000u;y._u32[k]=0x3F800000u;z._u32[k]=0xA1800000u;}
        const u128 r=spu_fma(x,y,z), ref=spu_fma_ref(x,y,z);
        require(!memcmp(&r,&ref,16) && r._u32[0]==0x3F7FFFFFu,"constant FMA must truncate below1");
        /* Prove status flags are restored by the enclosing SPU run too. */
        _mm_setcsr(SPU_X86_MXCSR_RZFZ|0x20u);
    }
}
static void leaf_double(spu_context* c) {
    (void)c; record();
    u128 a,b; memset(&a,0,sizeof a);memset(&b,0,sizeof b);
    a._u32[0]=0x3FF00000u; b._u32[0]=0x3CA02000u;
    const uint32_t before=_mm_getcsr();const unsigned active=g_spu_x86_float_rz_active;
    u128 d=spu_dfa(a,b);
    require(d._u32[0]==0x3FF00000u && d._u32[1]==1u,"double must retain round-nearest");
    require((_mm_getcsr()&~0x3Fu)==(before&~0x3Fu) && g_spu_x86_float_rz_active==active,"double must restore control and scope marker");
    if(enabled)require(_mm_getcsr()==before,"double must restore SPU sticky flags");
    _mm_setcsr(before);
    /* SPU double denormal operands read as zero. A denormal RESULT from
     * normal operands must still survive the singles' scoped FTZ/DAZ mode. */
    memset(&a,0,sizeof a);memset(&b,0,sizeof b);a._u32[0]=0x00100000u;b._u32[0]=0x3FE00000u;
    d=spu_dfm(a,b);
    require(d._u32[0]==0x00080000u && d._u32[1]==0,"double denormal result must survive");
    _mm_setcsr(before);
}
static void outer_nested(spu_context* c) {
    (void)c;
    spu_context_init(&inner,0);
    require(spu_run_with_halt(leaf_halt,&inner)==1,"inner halt result");
    nested_seen=_mm_getcsr();nested_active=g_spu_x86_float_rz_active;
}
static void run(void (*entry)(spu_context*),uint32_t caller) {
    _mm_setcsr(caller);g_spu_x86_float_rz_active=0;
    seen=nested_seen=~0u;seen_active=nested_active=~0u;
    spu_context_init(&ctx,0);
    const int halted=spu_run_with_halt(entry,&ctx);
    const uint32_t after=_mm_getcsr();const unsigned after_active=g_spu_x86_float_rz_active;
    _mm_setcsr(SPU_X86_MXCSR_RN);g_spu_x86_float_rz_active=0;
    require(after==caller && !after_active,"caller control/status and active marker restored");
    const uint32_t want=enabled?SPU_X86_MXCSR_RZFZ:caller;
    require(seen==want && seen_active==(unsigned)enabled,"inside SPU scope");
    require(halted==(entry==leaf_halt),"normal/halt return result");
    if(entry==outer_nested)require(nested_seen==want && nested_active==(unsigned)enabled,"nested scope restored");
}
static void matrix(void) {
    const uint32_t callers[]={0x1F80u,0x3F80u,0x5F80u,0x7F80u,0x9F80u,0x1FC0u,0x1FA0u,SPU_X86_MXCSR_RZFZ|0x21u};
    for(unsigned k=0;k<sizeof(callers)/sizeof(callers[0]);k++){
        run(leaf_return,callers[k]);run(leaf_halt,callers[k]);run(outer_nested,callers[k]);
        run(leaf_constants,callers[k]);run(leaf_double,callers[k]);
    }
}
static DWORD WINAPI worker(void* opaque) {
    (void)opaque;matrix();return 0;
}
int main(void) {
    enabled=getenv("SPU_FLOAT_RZ") && !strcmp(getenv("SPU_FLOAT_RZ"),"1");
    require(spu_x86_float_mode_supported(),"required MXCSR controls supported");
    matrix();
    HANDLE threads[2]={CreateThread(NULL,0,worker,NULL,0,NULL),CreateThread(NULL,0,worker,NULL,0,NULL)};
    require(threads[0] && threads[1],"create independent test threads");
    require(WaitForMultipleObjects(2,threads,TRUE,5000)==WAIT_OBJECT_0,"independent scope threads finished");
    CloseHandle(threads[0]);CloseHandle(threads[1]);
    printf("PASS checks=%u enabled=%d caller_modes=8 paths=5 threads=3 host_state_restored=1 constants_rz=1 double_rn=1\n",checks,enabled);
    return 0;
}

/* Link-only boundaries: any uncaptured external service must fail. */
void spu_thread_publish_ctx(uint32_t tid,void* c){(void)tid;(void)c;abort();}
void ppu_resv_break_store(uint64_t ea){(void)ea;abort();}
void ps3_ww_report_inline(uint32_t a,uint64_t v,int w){(void)a;(void)v;(void)w;abort();}
unsigned long long ps3_ms_now(void){abort();}
uint32_t g_ww_lo=0xFFFFFFFFu,g_ww_hi;
int g_resv_store_active;
uint32_t g_barrier_sync_watch;
uint32_t g_ydkj_real_spurs_ea,g_ydkj_real_taskset_ea,g_ydkj_real_taskid;
void spurs_ef_set_from_spu(uint32_t ea,uint16_t bits){(void)ea;(void)bits;abort();}
void ydkj_wake_all_event_flags(void){abort();}
void spurs_pm_build_context(spu_context* c,uint32_t a,uint32_t b,uint32_t d){(void)c;(void)a;(void)b;(void)d;abort();}
uint32_t g_spu_image_src_ea,g_spu_image_ls_start,g_spu_image_span;
