/* Differential test against the unchanged public per-attribute fetch path. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <fenv.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
#include "rsx_vertex_fetch.h"

static u8 memory[2*262144+32],inline_memory[2080];
u8* vm_base=memory;
static u32 mapping_salt;
u32 cellGcmResolveOffset(u32 offset){return cellGcmResolveLocated(0,offset);}
u32 cellGcmResolveLocated(int local,u32 offset){return (local?0:262144)+((offset^mapping_salt)&262143);}
static uint64_t random_state=0x8528d790acdf391bull;
static u32 random32(void){random_state^=random_state<<13;random_state^=random_state>>7;random_state^=random_state<<17;return (u32)random_state;}
static rsx_state state;
static unsigned long long checks;
#define CHECK(c) do {if(!(c)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#c);return 1;}}while(0)

static void reference(const rsx_state* st,u32 vi,u32 mask,float out[16][4])
{
    if((mask&0xffffu)!=0xffffu)memcpy(out,st->vertex_data4f,sizeof st->vertex_data4f);
    for(int i=0;i<16;i++)if(mask&(1u<<i))rsx_fetch_attrib(st,i,vi,out[i]);
}
static int compare(u32 mask,u32 vi,const rsx_vertex_prepared* plan)
{
    struct {u32 before[4];float values[16][4];u32 after[4];} actual;
    memset(&actual,0xa5,sizeof actual);
    float expected[16][4];reference(&state,vi,mask,expected);
    rsx_vertex_fetch_prepared(plan,vi,actual.values);
    if(memcmp(expected,actual.values,sizeof expected)){
        fprintf(stderr,"DIFF mask=%x vi=%u inline=%d enabled=%u\n",mask,vi,state.inline_active,plan->count);
        for(unsigned i=0;i<16;i++)if(memcmp(expected[i],actual.values[i],16))fprintf(stderr," attr=%u type=%u size=%u stride=%u freq=%u\n",i,state.vertex_attribs[i].type,state.vertex_attribs[i].size,state.vertex_attribs[i].stride,state.vertex_attribs[i].frequency);
        return 1;
    }
    for(unsigned i=0;i<4;i++)CHECK(actual.before[i]==0xa5a5a5a5 && actual.after[i]==0xa5a5a5a5);
    ++checks;return 0;
}
static int differential(void)
{
    const int rounding[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    const u32 frequencies[]={0,1,2,3,7,31,65535};
    for(unsigned mode=0;mode<4;mode++){
        CHECK(!fesetround(rounding[mode]));
        for(unsigned draw=0;draw<12000;draw++){
            memset(&state,0,sizeof state);
            for(unsigned i=0;i<16;i++){
                u32 words[4]={random32(),random32(),random32(),random32()};
                memcpy(state.vertex_data4f[i],words,16);
                state.vertex_attribs[i].enabled=(random32()&3)!=0;
                state.vertex_attribs[i].type=random32()%10;
                state.vertex_attribs[i].size=random32()%8;
                state.vertex_attribs[i].stride=draw&1?random32():random32()%65;
                state.vertex_attribs[i].offset=random32();
                state.vertex_attribs[i].frequency=frequencies[random32()%7];
                state.inline_attrib_offset[i]=random32()%97;
            }
            state.frequency_divider_op=random32();
            state.inline_active=(draw%4)==0;state.inline_vertex_data=inline_memory;
            state.inline_word_count=512;state.inline_stride=random32()%257;
            vm_base=draw%11 ? memory : NULL;
            const u32 edge_masks[]={0,1,0x8000,0x5555,0xaaaa,0xffff};
            u32 mask=draw%7<6 ? edge_masks[draw%7] : random32();
            rsx_vertex_prepared plan;CHECK(rsx_vertex_prepare(&plan,&state,mask));
            const u32 indices[]={0,1,2,3,17,8191,0xffffffffu,0x100003u};
            for(unsigned j=0;j<8;j++){
                mapping_salt=random32(); /* Mappings remain live after preparation. */
                CHECK(!compare(mask,indices[j],&plan));
            }
        }
    }
    CHECK(!fesetround(FE_TONEAREST));
    return 0;
}
static double now(void)
{
#ifdef _WIN32
    LARGE_INTEGER c,f;QueryPerformanceCounter(&c);QueryPerformanceFrequency(&f);return (double)c.QuadPart/f.QuadPart;
#else
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec*1e-9;
#endif
}
static volatile u32 sink;
static double benchmark(unsigned vertices,int prepared)
{
    float out[16][4];const unsigned draws=400000/vertices;
    double start=now();
    for(unsigned d=0;d<draws;d++){
        rsx_vertex_prepared plan;
        if(prepared)rsx_vertex_prepare(&plan,&state,0xffff);
        for(unsigned v=0;v<vertices;v++){
            if(prepared)rsx_vertex_fetch_prepared(&plan,(d*vertices+v)&2047,out);
            else reference(&state,(d*vertices+v)&2047,0xffff,out);
            u32 bits;memcpy(&bits,&out[0][0],4);sink^=bits;
        }
    }
    return now()-start;
}
int main(void)
{
    for(unsigned i=0;i<sizeof memory;i++)memory[i]=(u8)random32();
    for(unsigned i=0;i<sizeof inline_memory;i++)inline_memory[i]=(u8)random32();
    CHECK(!differential());
    memset(&state,0,sizeof state);vm_base=memory;mapping_salt=0;
    for(unsigned i=0;i<16;i++)state.vertex_data4f[i][3]=1;
    const unsigned slots[]={0,3,8};
    for(unsigned k=0;k<3;k++){
        rsx_vertex_attrib* a=&state.vertex_attribs[slots[k]];
        a->enabled=1;a->stride=32;a->size=k==2?2:4;a->type=k==1?4:2;
        a->offset=0x80000000u+(k*65536);a->frequency=1;
    }
    for(unsigned batch=4;batch<=64;batch*=4){
        double old=benchmark(batch,0),fast=benchmark(batch,1);
        fast+=benchmark(batch,1);old+=benchmark(batch,0);
        printf("BENCH vertices_per_draw=%u legacy_ms=%.3f prepared_ms=%.3f ratio=%.3f\n",batch,old*1000,fast*1000,old/fast);
    }
    printf("PASS vertices=%llu float_components=%llu formats=all masks=edge-and-random inline=1 mapping_changes=1 rounding_modes=4\n",checks,checks*64);
    return 0;
}
