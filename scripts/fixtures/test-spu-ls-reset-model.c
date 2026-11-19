/* Mechanism study only: actual context initializers, deterministic mock job,
 * full-byte correctness separated from timing. No SPURS/MFC execution or FPS. */
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <psapi.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "spu_context.h"
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);exit(1);}}while(0)
enum { BASELINE,DISCARD,MEMSET,MODES=3 };
typedef struct model {
    spu_context* ctx;
    uint8_t *buffers[3],*snapshot;
    unsigned next;
    uint64_t discards,fallbacks;
} model;
static uint8_t payload[SPU_LS_SIZE];static volatile uint64_t sink;
static void* alloc_bytes(size_t bytes){void* p=VirtualAlloc(NULL,bytes,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);CHECK(p);return p;}
static void init_model(model* m) {
    memset(m,0,sizeof *m);m->ctx=alloc_bytes(sizeof *m->ctx);memset(m->ctx,0xa5,sizeof *m->ctx);
    for(unsigned i=0;i<3;++i)m->buffers[i]=alloc_bytes(SPU_LS_SIZE);
}
static void free_model(model* m) {
    for(unsigned i=0;i<3;++i)CHECK(VirtualFree(m->buffers[i],0,MEM_RELEASE));
    CHECK(VirtualFree(m->ctx,0,MEM_RELEASE));
}
static void prepare(model* m,unsigned mode) {
    if(mode==BASELINE){spu_context_init(m->ctx,7);return;}
    uint8_t* ls=m->buffers[m->next++%3];CHECK(ls!=m->snapshot);
    if(mode==DISCARD) {
        ++m->discards;if(DiscardVirtualMemory(ls,SPU_LS_SIZE)){++m->fallbacks;memset(ls,0,SPU_LS_SIZE);}
    } else memset(ls,0,SPU_LS_SIZE);
    spu_context_init_external_ls(m->ctx,7,ls);
}
static void mock_job(model* m,unsigned bytes,unsigned seed) {
    /* Controlled staging footprint: does not model geometry computation. */
    memcpy(m->ctx->ls,payload,bytes);
    m->ctx->gpr[3]._u32[0]=seed;m->ctx->gpr[6]._u32[2]=seed^0xcafef00du;
    m->ctx->pc=(seed*4)&SPU_LS_MASK;
    m->ctx->ls[0x3500]=(uint8_t)seed;m->ctx->ls[bytes-1]^=(uint8_t)(seed>>3);
}
static void publish(model* m,unsigned mode) {
    if(mode==BASELINE){memcpy(m->buffers[0],m->ctx->ls,SPU_LS_SIZE);m->snapshot=m->buffers[0];}
    else m->snapshot=m->ctx->ls;
    sink+=m->snapshot[0x3500]+m->snapshot[123]+m->ctx->gpr[3]._u32[0];
}
static void equal_state(const model* a,const model* b) {
    const size_t prefix=offsetof(spu_context,ls_store),suffix=offsetof(spu_context,ls)+sizeof a->ctx->ls;
    CHECK(!memcmp(a->ctx,b->ctx,prefix));
    CHECK(!memcmp((uint8_t*)a->ctx+suffix,(uint8_t*)b->ctx+suffix,sizeof *a->ctx-suffix));
    CHECK(!memcmp(a->ctx->ls,b->ctx->ls,SPU_LS_SIZE));
}
static void correctness(void) {
    model m[MODES];for(unsigned i=0;i<MODES;++i)init_model(&m[i]);
    uint8_t* previous=alloc_bytes(SPU_LS_SIZE);
    for(unsigned step=0;step<256;++step) {
        const unsigned bytes=(step&1)?192*1024:64*1024;
        if(step)memcpy(previous,m[0].snapshot,SPU_LS_SIZE);
        for(unsigned i=0;i<MODES;++i) {
            prepare(&m[i],i);
            if(step)CHECK(!memcmp(previous,m[i].snapshot,SPU_LS_SIZE));
            /* Both reset mechanisms must clear EVERY byte before staging. */
            for(unsigned k=0;k<SPU_LS_SIZE;++k)CHECK(m[i].ctx->ls[k]==0);
            mock_job(&m[i],bytes,step+1);
            if(step)CHECK(!memcmp(previous,m[i].snapshot,SPU_LS_SIZE));
        }
        equal_state(&m[0],&m[1]);equal_state(&m[0],&m[2]);
        for(unsigned i=0;i<MODES;++i)publish(&m[i],i);
        CHECK(!memcmp(m[0].snapshot,m[1].snapshot,SPU_LS_SIZE));CHECK(!memcmp(m[0].snapshot,m[2].snapshot,SPU_LS_SIZE));
    }
    /* External initialization must not silently use/clear embedded LS. */
    for(unsigned i=1;i<MODES;++i)for(unsigned k=0;k<SPU_LS_SIZE;++k)CHECK(m[i].ctx->ls_store[k]==0xa5);
    CHECK(VirtualFree(previous,0,MEM_RELEASE));for(unsigned i=0;i<MODES;++i)free_model(&m[i]);
    puts("{\"correctness\":true,\"generations\":256,\"full_ls_and_arch_state\":true,\"previous_snapshot_lifetime\":true,\"external_embedded_ls_untouched\":true}");
}
static uint64_t cycles(void){ULONG64 n=0;CHECK(QueryThreadCycleTime(GetCurrentThread(),&n));return n;}
static uint64_t cpu_ticks(void){FILETIME a,b,k,u;CHECK(GetThreadTimes(GetCurrentThread(),&a,&b,&k,&u));ULARGE_INTEGER x,y;x.LowPart=k.dwLowDateTime;x.HighPart=k.dwHighDateTime;y.LowPart=u.dwLowDateTime;y.HighPart=u.dwHighDateTime;return x.QuadPart+y.QuadPart;}
static DWORD faults(void){PROCESS_MEMORY_COUNTERS c;memset(&c,0,sizeof c);CHECK(GetProcessMemoryInfo(GetCurrentProcess(),&c,sizeof c));return c.PageFaultCount;}
static void timing(unsigned mode,unsigned footprint,unsigned iterations,unsigned round) {
    model m;init_model(&m);
    for(unsigned j=0;j<16;++j){prepare(&m,mode);mock_job(&m,footprint,j);publish(&m,mode);}
    LARGE_INTEGER frequency,a,b;CHECK(QueryPerformanceFrequency(&frequency));
    DWORD pf=faults();uint64_t c=cycles(),cpu=cpu_ticks();CHECK(QueryPerformanceCounter(&a));
    for(unsigned j=0;j<iterations;++j){prepare(&m,mode);mock_job(&m,footprint,j);publish(&m,mode);}
    CHECK(QueryPerformanceCounter(&b));cpu=cpu_ticks()-cpu;c=cycles()-c;pf=faults()-pf;
    const char* names[]={"baseline_clear_and_snapshot","reuse_discard","reuse_memset"};
    printf("{\"mode\":\"%s\",\"footprint\":%u,\"iterations\":%u,\"round\":%u,\"context_bytes\":%zu,\"wall_ms\":%.3f,\"thread_cpu_ms\":%.3f,\"thread_cycles\":%llu,\"page_faults\":%lu,\"discard_calls\":%llu,\"discard_fallbacks\":%llu,\"performance_validated\":false}\n",
        names[mode],footprint,iterations,round,sizeof(spu_context),(b.QuadPart-a.QuadPart)*1000.0/frequency.QuadPart,cpu/10000.0,(unsigned long long)c,(unsigned long)pf,(unsigned long long)m.discards,(unsigned long long)m.fallbacks);
    free_model(&m);
}
int main(void) {
    for(unsigned k=0;k<SPU_LS_SIZE;++k)payload[k]=(uint8_t)(k*13+7);
    correctness();
    const unsigned order[2][3]={{BASELINE,DISCARD,MEMSET},{MEMSET,DISCARD,BASELINE}};
    for(unsigned f=0;f<2;++f)for(unsigned r=0;r<2;++r)for(unsigned i=0;i<3;++i)timing(order[r][i],f?192*1024:64*1024,3000,r);
    return 0;
}
