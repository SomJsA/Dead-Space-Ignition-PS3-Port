#include "geometry-leaf-rz-known-active.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
SPU_THREAD_LOCAL unsigned g_spu_x86_float_rz_active;
static unsigned checks;
static uint32_t rng=0x19860426u;
static uint32_t next(void) { rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng; }
static void same(u128 actual,u128 expected,const char* name) {
    ++checks;
    if(memcmp(&actual,&expected,sizeof actual)){
        fprintf(stderr,"FAIL %s check=%u\n",name,checks);exit(2);
    }
}
static void one(u128 a,u128 b,u128 c) {
#define CHECK2(op) same(dsign_leaf_rz_##op(a,b),spu_##op##_ref(a,b),#op " exact"); same(dsign_leaf_rz_##op(a,b),spu_##op(a,b),#op " dynamic")
#define CHECK3(op) same(dsign_leaf_rz_##op(a,b,c),spu_##op##_ref(a,b,c),#op " exact"); same(dsign_leaf_rz_##op(a,b,c),spu_##op(a,b,c),#op " dynamic")
    CHECK2(fa);CHECK2(fs);CHECK2(fm);CHECK3(fma);CHECK3(fms);CHECK3(fnms);
#undef CHECK2
#undef CHECK3
}
int main(void) {
    const uint32_t edge[]={0,0x80000000,1,0x80000001,0x007FFFFF,0x807FFFFF,0x00800000,0x80800000,
        0x00800001,0x80800001,0x3F800000,0xBF800000,0x3F7FFFFF,0xBF7FFFFF,0x3F800001,0xBF800001,
        0x33800000,0xB3800000,0x30800000,0xB0800000,0x7F7FFFFE,0xFF7FFFFE,0x7F7FFFFF,0xFF7FFFFF,
        0x7F800000,0xFF800000,0x7FFFFFFF,0xFFFFFFFF,0x7FC00000,0xFFC00000,0x40000000,0xC0000000};
    const uint32_t outer=_mm_getcsr();const unsigned active=g_spu_x86_float_rz_active;
    const uint64_t saved=spu_x86_float_scope_enter();
    if(saved==~0ull || !spu_x86_float_rz_active())return 3;
    const unsigned n=sizeof(edge)/sizeof(edge[0]);
    for(unsigned i=0;i<n;i++)for(unsigned j=0;j<n;j++)for(unsigned k=0;k<n;k++){
        u128 a,b,c;for(unsigned lane=0;lane<4;lane++){
            a._u32[lane]=edge[(i+lane)%n];b._u32[lane]=edge[(j+lane*3)%n];c._u32[lane]=edge[(k+lane*7)%n];
        }one(a,b,c);
    }
    for(unsigned i=0;i<100000;i++){
        u128 a,b,c;for(unsigned lane=0;lane<4;lane++){a._u32[lane]=next();b._u32[lane]=next();c._u32[lane]=next();}one(a,b,c);
    }
    spu_x86_float_scope_leave(saved);
    if(_mm_getcsr()!=outer || g_spu_x86_float_rz_active!=active)return 4;
    printf("{\"vector_inputs\":132768,\"exact_and_dynamic_checks\":%u,\"scope_restored\":true,\"failures\":0}\n",checks);
    return 0;
}
