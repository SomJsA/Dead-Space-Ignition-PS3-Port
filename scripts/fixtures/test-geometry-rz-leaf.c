/* Test the real generated dispatch, including the inactive/diagnostic guards.
 * The 8770 oracle remains the captured real-game return, not a new prediction. */
#define DSIGN_REPLAY_MAIN_NAME replay_native_8770_main
#include "replay-geometry-caller.c"
#ifndef DSIGN_GEOMETRY_RZ_HOIST_TEST
#error "Require test-only guard counters in the generated translation unit"
#endif
extern void dsign_geometry_leaf_reference(spu_context*);
extern void dsign_geometry_leaf_rz_dispatch(spu_context*);
extern SPU_THREAD_LOCAL unsigned dsign_rz_leaf_guard_calls;
extern SPU_THREAD_LOCAL unsigned dsign_rz_leaf_fast_calls;
extern SPU_THREAD_LOCAL unsigned dsign_rz_leaf_fallback_calls;
static spu_context leaf_seed;
static unsigned comparisons;

static void restore_leaf(unsigned mode) {
    ctx=leaf_seed;ctx.ls=ctx.ls_store;g_spu_trampoline_fn=NULL;
    g_spu_ls_rdiag=(mode==3);g_spu_ls_wdiag=(mode==4);
    if(mode==1){ctx.int_enable=1;ctx.event_status=ctx.event_mask=1;}
    if(mode==2)ctx.host_depth=0;
}
static void one(unsigned active,uint32_t caller,unsigned mode) {
    _mm_setcsr(caller);g_spu_x86_float_rz_active=0;
    uint64_t saved=active?spu_x86_float_scope_enter():~0ull;
    assert(!active || saved!=~0ull);
    restore_leaf(mode);
    dsign_geometry_leaf_reference(&ctx);reference_ctx=ctx;
    void (*pending)(spu_context*)=g_spu_trampoline_fn;
    uint32_t reference_csr=_mm_getcsr();
    spu_x86_float_scope_leave(saved);
    assert(!g_spu_x86_float_rz_active);
    _mm_setcsr(caller);
    saved=active?spu_x86_float_scope_enter():~0ull;
    restore_leaf(mode);
    dsign_rz_leaf_guard_calls=dsign_rz_leaf_fast_calls=dsign_rz_leaf_fallback_calls=0;
    dsign_geometry_leaf_rz_dispatch(&ctx);
    assert(!memcmp(&ctx,&reference_ctx,sizeof ctx));
    assert(g_spu_trampoline_fn==pending && _mm_getcsr()==reference_csr);
    const unsigned fast=active && mode!=3 && mode!=4;
    assert(dsign_rz_leaf_guard_calls==1);
    assert(dsign_rz_leaf_fast_calls==fast && dsign_rz_leaf_fallback_calls==!fast);
    assert(g_spu_x86_float_rz_active==active);
    spu_x86_float_scope_leave(saved);
    if(active)assert(_mm_getcsr()==caller);
    assert(!g_spu_x86_float_rz_active);
    _mm_setcsr(SPU_X86_MXCSR_RN);
    ++comparisons;
}
int main(int argc,char** argv) {
    assert(argc==3);
    char* native_args[]={argv[0],argv[1]};
    assert(replay_native_8770_main(2,native_args)==0);
    char meta[4096];read_json(argv[2],".json",meta,sizeof meta);
    assert(number(meta,"entry")==0x8318 && number(meta,"image")==202);
    spu_context_init(&ctx,0);
    read_binary(argv[2],".ls.bin",ctx.ls,SPU_LS_SIZE);
    read_binary(argv[2],".gpr.bin",ctx.gpr,sizeof ctx.gpr);
    ctx.image_id=202;ctx.pc=number(meta,"pc");ctx.status=number(meta,"status");
    ctx.host_depth=number(meta,"host_depth");ctx.int_enable=number(meta,"int_enable");
    ctx.event_status=number(meta,"event_status");ctx.event_mask=number(meta,"event_mask");
    leaf_seed=ctx;
    const uint32_t caller[]={0x1F80,0x3F80,0x5F80,0x7F80,0x9F80,0x1FC0,0x1FA0,SPU_X86_MXCSR_RZFZ|0x21};
    const uint32_t outer=_mm_getcsr();const unsigned active=g_spu_x86_float_rz_active;
    for(unsigned scope=0;scope<2;scope++)for(unsigned c=0;c<8;c++)for(unsigned mode=0;mode<5;mode++)one(scope,caller[c],mode);
    _mm_setcsr(outer);g_spu_x86_float_rz_active=active;
    printf("{\"leaf_full_context_comparisons\":%u,\"scope_modes\":2,\"caller_mxcsr_modes\":8,\"control_cases\":5,\"guard_once\":true,\"inactive_and_diagnostic_fallback\":true,\"trampoline_and_mxcsr_equal\":true,\"failures\":0}\n",comparisons);
    return 0;
}
