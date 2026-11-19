/* Fixed native-input screening. Does not stand in for gameplay FPS.
 * Every run restores and verifies the complete native LS/GPR/control result.
 * Restore/comparison work is outside each job's cycle/QPC interval.
 */
#define DSIGN_REPLAY_MAIN_NAME replay_correctness_main
#include "replay-geometry-caller.c"
#ifndef _WIN32
#error "This cost recorder uses Windows query-only thread counters"
#endif
#ifndef DSIGN_CALLER_CACHE_TEST
#error "Use the verified generated 8770 caller source"
#endif

typedef struct { ULONG64 cycles; LONGLONG wall_ticks; } cost_record;
static spu_context cost_seed;
static char expected_control[4096];
static void (*expected_cost_trampoline)(spu_context*);
static void restore_cost_context(void)
{
    ctx=cost_seed;
    ctx.ls=ctx.ls_store;
    g_spu_trampoline_fn=NULL;
    g_spu_ls_rdiag=g_spu_ls_wdiag=0;
}
static void verify_cost_result(void)
{
    assert(!memcmp(ctx.gpr,expected_gpr,sizeof expected_gpr));
    assert(!memcmp(ctx.ls,expected_ls,SPU_LS_SIZE));
    assert(ctx.pc==number(expected_control,"pc"));
    assert(ctx.image_id==(int)number(expected_control,"image"));
    assert(ctx.status==number(expected_control,"status"));
    assert(ctx.host_depth==number(expected_control,"host_depth"));
    assert(ctx.int_enable==number(expected_control,"int_enable"));
    assert(ctx.event_status==number(expected_control,"event_status"));
    assert(ctx.event_mask==number(expected_control,"event_mask"));
    assert(ctx.srr0==number(expected_control,"srr0"));
    assert(ctx.stop_code==number(expected_control,"stop_code"));
    assert(g_spu_trampoline_fn==expected_cost_trampoline);
}
static ULONGLONG thread_cpu_100ns(HANDLE thread)
{
    FILETIME created,exited,kernel,user;
    assert(GetThreadTimes(thread,&created,&exited,&kernel,&user));
    return (((ULONGLONG)kernel.dwHighDateTime<<32)|kernel.dwLowDateTime)+
           (((ULONGLONG)user.dwHighDateTime<<32)|user.dwLowDateTime);
}
int main(int argc,char** argv)
{
    assert(argc==4);
    char* end=NULL;
    unsigned rounds=(unsigned)strtoul(argv[2],&end,10);
    assert(end && !*end && rounds>=32 && rounds<=8192);
    char* verify_args[]={argv[0],argv[1]};
    assert(replay_correctness_main(2,verify_args)==0);
    read_json(argv[1],".after.json",expected_control,sizeof expected_control);
    cost_seed=initial_ctx;
    cost_seed.ls=cost_seed.ls_store;
    cost_record* records=calloc(rounds,sizeof *records);assert(records);
    HANDLE thread=GetCurrentThread();
    LARGE_INTEGER frequency;assert(QueryPerformanceFrequency(&frequency));
    uint64_t float_outer=~0ull;
#ifdef SPU_X86_FLOAT_RZ_AVAILABLE
    if(getenv("SPU_FLOAT_RZ") && !strcmp(getenv("SPU_FLOAT_RZ"),"1")){
        float_outer=spu_x86_float_scope_enter();assert(float_outer!=~0ull);
    }
#endif
    restore_cost_context();
    dsign_geometry_capture_00008770_reference(&ctx);
    expected_cost_trampoline=g_spu_trampoline_fn;
    verify_cost_result();
    for(unsigned i=0;i<32;++i){
        restore_cost_context();
        spujob_21C3442AD039099A_56320_spu_func_00008770(&ctx);
        verify_cost_result();
    }
    ULONG64 empty_cycles[64];
    for(unsigned i=0;i<64;++i){
        ULONG64 first,last;LARGE_INTEGER tick;
        assert(QueryThreadCycleTime(thread,&first));
        assert(QueryPerformanceCounter(&tick));
        assert(QueryPerformanceCounter(&tick));
        assert(QueryThreadCycleTime(thread,&last));
        assert(last>=first);empty_cycles[i]=last-first;
    }
    const ULONGLONG cpu_begin=thread_cpu_100ns(thread);
    for(unsigned i=0;i<rounds;++i){
        restore_cost_context();
        ULONG64 first_cycle,last_cycle;LARGE_INTEGER first_tick,last_tick;
        assert(QueryThreadCycleTime(thread,&first_cycle));
        assert(QueryPerformanceCounter(&first_tick));
        spujob_21C3442AD039099A_56320_spu_func_00008770(&ctx);
        assert(QueryPerformanceCounter(&last_tick));
        assert(QueryThreadCycleTime(thread,&last_cycle));
        assert(last_cycle>=first_cycle && last_tick.QuadPart>=first_tick.QuadPart);
        records[i].cycles=last_cycle-first_cycle;
        records[i].wall_ticks=last_tick.QuadPart-first_tick.QuadPart;
        verify_cost_result();
    }
    const ULONGLONG cpu_end=thread_cpu_100ns(thread);
#ifdef SPU_X86_FLOAT_RZ_AVAILABLE
    spu_x86_float_scope_leave(float_outer);
    if(float_outer!=~0ull)assert(_mm_getcsr()==(uint32_t)float_outer);
#endif
    FILE* output=fopen(argv[3],"wb");assert(output);
    fprintf(output,"{\"kind\":\"fixed native HC8770 input, full result verified every run\",\"rounds\":%u,\"warmup_rounds\":32,\"qpc_frequency\":%lld,\"whole_loop_thread_cpu_100ns\":%llu,\"restore_and_verify_inside_job_interval\":false,\"counter_call_overhead_in_cycles\":true,\"cycles_converted_to_time\":false,\"host_trampoline_matches_reference\":true,\"empty_interval_cycles\":[",rounds,frequency.QuadPart,cpu_end-cpu_begin);
    for(unsigned i=0;i<64;++i)fprintf(output,"%s%llu",i?",":"",empty_cycles[i]);
    fputs("],\"samples\":[",output);
    for(unsigned i=0;i<rounds;++i)
        fprintf(output,"%s{\"cycles\":%llu,\"wall_ticks\":%lld}",i?",":"",records[i].cycles,records[i].wall_ticks);
    fputs("]}\n",output);assert(!fclose(output));free(records);
    return 0;
}
