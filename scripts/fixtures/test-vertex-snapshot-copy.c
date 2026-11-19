#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "rsx_vertex_snapshot_copy.h"
typedef uint32_t u32;
typedef unsigned char u8;
#include "actual-index-loop.inc"
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAIL line=%d %s error=%lu\n",__LINE__,#x,GetLastError());return 1;}}while(0)
static LONG faults;
static int index_expansion(void) {
    struct {u32 before[4],refs[4096],after[4];} data;
    u8 input[4096*4];u32 expected[4096],rng=0x25bc1963u;
    for(int sixteen=0;sixteen<=1;++sixteen)for(u32 test=0;test<256;++test) {
        const u32 count=test<16?test:test<32?4096:test<48?4095:1+test*37%4096;
        const u32 stride=sixteen?2:4;
        for(u32 i=0;i<count;++i) {
            rng=rng*1664525u+1013904223u;
            const u32 value=sixteen?((test&15)*4096+i)&65535:rng&((1u<<20)-1);
            if(sixteen){input[i*2]=(u8)(value>>8);input[i*2+1]=(u8)value;}
            else {input[i*4]=(u8)(value>>24);input[i*4+1]=(u8)(value>>16);input[i*4+2]=(u8)(value>>8);input[i*4+3]=(u8)value;}
            /* Independent original forward decode, without expanding in place. */
            const u8* p=input+(size_t)i*stride;
            expected[i]=sixteen?((u32)p[0]<<8)|p[1]:((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];
        }
        memset(&data,0xa5,sizeof data);memcpy(data.refs,input,(size_t)count*stride);
        CHECK(actual_index_loop(data.refs,count,sixteen));CHECK(!memcmp(data.refs,expected,(size_t)count*4));
        for(u32 i=0;i<4;++i)CHECK(data.before[i]==0xa5a5a5a5u && data.after[i]==0xa5a5a5a5u);
    }
    for(u32 bad=0;bad<3;++bad) {
        memset(&data,0xa5,sizeof data);memset(input,0,4096*4);memset(input+(bad==0?0:bad==1?2048:4095)*4,0xff,4);
        memcpy(data.refs,input,4096*4);CHECK(!actual_index_loop(data.refs,4096,0));
        for(u32 i=0;i<4;++i)CHECK(data.before[i]==0xa5a5a5a5u && data.after[i]==0xa5a5a5a5u);
    }
    return 0;
}
static LONG CALLBACK observe(EXCEPTION_POINTERS* info) {
    if(info->ExceptionRecord->ExceptionCode==EXCEPTION_ACCESS_VIOLATION ||
        info->ExceptionRecord->ExceptionCode==STATUS_GUARD_PAGE_VIOLATION)InterlockedIncrement(&faults);
    return EXCEPTION_CONTINUE_SEARCH;
}
int main(void) {
    SYSTEM_INFO sys;GetSystemInfo(&sys);const size_t page=sys.dwPageSize;
    CHECK(!index_expansion());
    unsigned char* memory=(unsigned char*)VirtualAlloc(NULL,page*4,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);
    unsigned char* output=(unsigned char*)malloc(page*4+32);CHECK(memory && output);
    for(size_t i=0;i<page*4;++i)memory[i]=(unsigned char)(i*173+(i>>8));
    memset(output,0xa5,page*4+32);PVOID observer=AddVectoredExceptionHandler(1,observe);CHECK(observer);
    DWORD old;CHECK(VirtualProtect(memory+page,page,PAGE_READONLY,&old));
    uint32_t rng=0x193734abu;unsigned cases=0;
    for(unsigned i=0;i<4096;++i) {
        rng=rng*1664525u+1013904223u;const size_t offset=rng%(page*4);
        rng=rng*1664525u+1013904223u;const size_t bytes=rng%(page*4-offset+1);
        CHECK(rsx_vertex_snapshot_copy(output+16,memory+offset,bytes));
        CHECK(!memcmp(output+16,memory+offset,bytes));
        for(unsigned k=0;k<16;++k)CHECK(output[k]==0xa5 && output[page*4+16+k]==0xa5);
        ++cases;
    }
    CHECK(!rsx_vertex_snapshot_copy(NULL,memory,1));CHECK(!rsx_vertex_snapshot_copy(output,NULL,1));
    CHECK(!rsx_vertex_snapshot_copy(memory+1,memory,32));
    CHECK(!rsx_vertex_snapshot_copy((void*)(UINTPTR_MAX-3),memory,8));
    CHECK(!rsx_vertex_snapshot_copy(output,(const void*)(UINTPTR_MAX-3),8));
    CHECK(!rsx_vertex_snapshot_copy(output,memory,4u*1024u*1024u+1));
    CHECK(VirtualProtect(memory+2*page,page,PAGE_NOACCESS,&old));
    CHECK(!rsx_vertex_snapshot_copy(output+16,memory+page+17,page));
    CHECK(!rsx_vertex_snapshot_copy(output+16,memory+2*page,16));
    MEMORY_BASIC_INFORMATION queried;CHECK(VirtualQuery(memory+2*page,&queried,sizeof queried));CHECK(queried.Protect==PAGE_NOACCESS);
    CHECK(VirtualProtect(memory+2*page,page,PAGE_READWRITE|PAGE_GUARD,&old));
    CHECK(!rsx_vertex_snapshot_copy(output+16,memory+2*page,16));
    CHECK(VirtualQuery(memory+2*page,&queried,sizeof queried));CHECK(queried.Protect&PAGE_GUARD);
    unsigned char* reserved=(unsigned char*)VirtualAlloc(NULL,page*2,MEM_RESERVE,PAGE_NOACCESS);CHECK(reserved);
    CHECK(!rsx_vertex_snapshot_copy(output+16,reserved,page));
    CHECK(VirtualQuery(reserved,&queried,sizeof queried));CHECK(queried.State==MEM_RESERVE);
    CHECK(!faults);CHECK(RemoveVectoredExceptionHandler(observer));
    CHECK(VirtualFree(reserved,0,MEM_RELEASE));CHECK(VirtualFree(memory,0,MEM_RELEASE));free(output);
    printf("{\"valid_copies\":%u,\"negative_checks\":10,\"readonly_and_unaligned\":true,\"guard_preserved\":true,"
        "\"reserved_stays_uncommitted\":true,\"vectored_faults\":%ld,\"actual_index_loop_cases\":512,"
        "\"wide_index_rejections\":3,\"index16_and_32_checked\":true,\"performance_validated\":false}\n",cases,faults);return 0;
}
