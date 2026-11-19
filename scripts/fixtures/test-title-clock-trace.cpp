/* Exercise the actual clock HLE with and without the research definition. */
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "ppu_recomp.h"
#include "../../tools/ps3recomp/runtime/platform/guest_clock.h"
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
#include "rsx_title_clock_trace.h"
#endif
extern "C" {
uint8_t* vm_base;
uint32_t ppu_vm_size;
}
#include "title-clock-function.h"
static uint64_t test_nanoseconds;
extern "C" uint64_t guest_clock_now_ns(void) { return test_nanoseconds; }
struct TraceEvent { unsigned kind; uint64_t a,b,c,d; };
static TraceEvent captured[32];
static volatile LONG captured_count;
static int test_enabled;
extern "C" int rsx_frame_lineage_enabled(void) { return test_enabled; }
extern "C" void rsx_frame_lineage_event(unsigned kind,uint64_t a,uint64_t b,uint64_t c,uint64_t d)
{
    if(!test_enabled)return;
    LONG slot=InterlockedIncrement(&captured_count)-1;
    if(slot>=32)abort();
    captured[slot]={kind,a,b,c,d};
}
static void ensure(int okay,const char* why) { if(!okay){fprintf(stderr,"FAIL %s\n",why);exit(1);} }
static DWORD WINAPI test_worker(void* arg)
{
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
    ensure(rsx_title_clock_context_counter==0,"clock context counter starts independently in worker TLS");
    const uint32_t tid=(uint32_t)(uintptr_t)arg;
    for(unsigned i=0;i<512;i++)rsx_title_wait_observe(tid,0x14134,0x18000+tid,0x19000,30);
#else
    (void)arg;
#endif
    return 0;
}
int main(void)
{
    const size_t allocated=0x40000;
    uint8_t* bytes=(uint8_t*)malloc(allocated);
    uint8_t* before=(uint8_t*)malloc(allocated);
    ensure(bytes&&before,"guest fixture allocation");
    const uint64_t times[]={0,999,1000,12345678901234ull,UINT64_MAX};
    unsigned rows=0;
    for(unsigned enabled=0;enabled<2;enabled++)for(unsigned shape=0;shape<11;shape++)for(uint64_t time:times){
        ppu_context ctx;memset(&ctx,0xA5,sizeof ctx);
        vm_base=bytes;ppu_vm_size=(uint32_t)allocated;memset(bytes,0x3C,allocated);
        ctx.thread_id=0x12345;ctx.lr=0x12ECC;ctx.gpr[1]=0x18000;ctx.gpr[3]=0x1A000;
        uint64_t expected_caller=0x1234000000040C10ull;
        if(shape==1){ctx.lr=0x10448;expected_caller=0;}
        if(shape==2){ctx.gpr[1]=0xffff;expected_caller=0;}
        if(shape==3){ctx.gpr[1]=UINT64_MAX-64;expected_caller=0;}
        if(shape==4){ctx.gpr[1]=0x20000000;expected_caller=0;}
        if(shape==5){ppu_vm_size=0x10000;expected_caller=0;}
        if(shape==6){vm_base=nullptr;expected_caller=0;}
        if(shape==7)ctx.gpr[1]=allocated-0x88;
        if(shape==8){ctx.gpr[1]=allocated-0x87;expected_caller=0;}
        if(shape==9 && !enabled){vm_base=(uint8_t*)1;expected_caller=0;}
        if(shape==10)ppu_vm_size=0; /* Actual port's full-mapped arena contract. */
        if(expected_caller){
            for(unsigned i=0;i<8;i++)bytes[ctx.gpr[1]+0x80+i]=(uint8_t)(expected_caller>>(56-8*i));
        }
        memcpy(before,bytes,allocated);
        ppu_context expected;memcpy(&expected,&ctx,sizeof ctx);
        test_nanoseconds=time;test_enabled=enabled;captured_count=0;
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
        rsx_title_clock_context_counter=0;
#endif
        const uint64_t argument=ctx.gpr[3];
        sys_time_get_system_time(&ctx);
        expected.gpr[3]=time/1000;
        ensure(!memcmp(&ctx,&expected,sizeof ctx),"entire PPU context excluding expected r3 result");
        ensure(!memcmp(bytes,before,allocated),"no guest memory writes");
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
        ensure(captured_count==(LONG)(enabled*(ctx.lr==0x12ECC?2:1)),"observer enable/disable and bounded context sample");
        if(enabled){
            const TraceEvent& e=captured[0];
            ensure(e.kind==RSX_LINEAGE_TITLE_CLOCK_READ && e.a==((0x12345ull<<32)|(uint32_t)ctx.lr) &&
                e.b==expected_caller && e.c==argument && e.d==time/1000,"clock fields and guarded saved LR");
            if(ctx.lr==0x12ECC){
                const TraceEvent& context=captured[1];
                const unsigned flags=(vm_base?1u:0u)|(expected_caller?2u:0u)|(!ppu_vm_size?4u:0u)|(expected_caller?8u:0u);
                ensure(context.kind==RSX_LINEAGE_TITLE_CLOCK_CONTEXT && context.a==e.a && context.b==ctx.gpr[1] && context.c==ppu_vm_size && context.d==flags,"raw stack/bound flags observed without register writes");
            }
        }
#else
        ensure(captured_count==0,"default-off HLE has no observer call");
#endif
        rows++;
    }
    unsigned sampled_waits=0;
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
    test_enabled=1;captured_count=0;
    for(unsigned i=0;i<1000;i++)rsx_title_wait_observe(7,0x14138,0x18000,0x19000,30);
    ensure(!captured_count,"other wait PCs omitted");
    for(unsigned i=0;i<512;i++)rsx_title_wait_observe(7,0x14134,0x18000,0x19000,30);
    ensure(captured_count==2,"selected wait rate is one per 256");sampled_waits+=captured_count;
    captured_count=0;
    HANDLE a=CreateThread(nullptr,0,test_worker,(void*)8,0,nullptr),b=CreateThread(nullptr,0,test_worker,(void*)9,0,nullptr);
    ensure(a&&b,"worker creation");WaitForSingleObject(a,INFINITE);WaitForSingleObject(b,INFINITE);CloseHandle(a);CloseHandle(b);
    ensure(captured_count==4,"two independent thread-local wait counters");sampled_waits+=captured_count;
    captured_count=0;rsx_title_wait_counter=UINT32_MAX-255;
    for(unsigned i=0;i<512;i++)rsx_title_wait_observe(7,0x14134,0x18000,0x19000,30);
    ensure(captured_count==2,"defined unsigned wrap preserves sample interval");sampled_waits+=captured_count;
#endif
    free(bytes);free(before);vm_base=nullptr;
    printf("{\"clock_context_cases\":%u,\"sampled_wait_checks\":%u,\"guest_memory_changed\":false}\n",rows,sampled_waits);
    return 0;
}
