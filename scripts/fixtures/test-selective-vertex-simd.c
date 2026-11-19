/* Differential public-fetch oracle against the frozen r17 scalar TU.
 * State and guest buffers are separate, including legitimate aliased outputs.
 * All checks are explicit: actual game compile flags include NDEBUG. */
#include "rsx_vertex_fetch.h"
#include <windows.h>
#include <xmmintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <malloc.h>
void reference_rsx_fetch_attrib(const rsx_state*,int,u32,float[4]);
void reference_rsx_fetch_vertex_masked(const rsx_state*,u32,u32,float[16][4]);
int legacy_rsx_vertex_fetch_set_simd(int);
void legacy_rsx_fetch_attrib(const rsx_state*,int,u32,float[4]);
#define REGION 32768u
#define BYTES (2*REGION+512u)
u8* vm_base;
static u32 salt,changing_map,calls;
static struct {int local;u32 offset;} resolver_trace[32];
u32 cellGcmResolveOffset(u32 offset){return cellGcmResolveLocated(0,offset);}
u32 cellGcmResolveLocated(int local,u32 offset)
{
    if(calls>=32){fprintf(stderr,"too many resolver calls\n");exit(2);}
    resolver_trace[calls].local=local;resolver_trace[calls++].offset=offset;
    u32 result=(local?0:REGION)+((offset^salt)&(REGION-1));
    if(changing_map)salt=salt*1664525u+1013904223u;
    return result;
}
static uint64_t rng=0x8753cb9120e4a671ull;
static u32 random32(void){rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;return (u32)rng;}
static u8 *seed_memory,*reference_memory,*candidate_memory,*legacy_memory;
struct GuardState {u32 before[8];rsx_state state;u32 after[8];};
static struct GuardState source,ref_state,cand_state,expected_state;
struct GuardOutput {u32 before[8];float data[16][4];u32 after[8];};
static struct GuardOutput reference_output,candidate_output;
static uint64_t full_cases,dense_cases,alias_cases,masked_cases,guard_cases,destination_guard_cases;
#if defined(ORACLE_PACKED_NORMALIZED)
static uint64_t normalized_dense_cases,normalized_mask_cases,precision_trap_cases;
#endif
static u32 current_case,current_csr;
static void ensure(int okay,const char* what)
{
    if(!okay){fprintf(stderr,"FAIL case=%u csr=%08X what=%s\n",current_case,current_csr,what);exit(1);}
}
static void reset_trace(u32 initial_salt,u32 changing){salt=initial_salt;changing_map=changing;calls=0;memset(resolver_trace,0,sizeof resolver_trace);}
static u32 csr_for(u32 mode){return 0x1f80u|((mode&3u)<<13)|((mode&4u)?0x8040u:0u)|((mode&8u)?0x25u:0u);}
static void run_case(u32 index,u32 vertex,u32 mask,u32 full,u32 alias,u32 null_vm,u32 map_seed,u32 map_changes)
{
    memcpy(&ref_state,&source,sizeof source);memcpy(reference_memory,seed_memory,BYTES);
    ref_state.state.inline_vertex_data=reference_memory+256;
    memset(&reference_output,0xa5,sizeof reference_output);
    float* reference=reference_output.data[index];
    if(full)reference=reference_output.data[0];
    const int alias_vm=alias>0 && alias<4;
    if(alias)alias_cases++;
    if(alias_vm){
        /* Aliases are kept on an inline descriptor to know the exact byte
         * address while still exercising all types and component counts. */
        ref_state.state.inline_active=1;ref_state.state.inline_stride=16;ref_state.state.inline_word_count=512;
        ref_state.state.inline_attrib_offset[index]=64+(current_case&15);vertex=0;
        uintptr_t p=(uintptr_t)(reference_memory+256+ref_state.state.inline_attrib_offset[index]);
        uintptr_t out=alias==1?((p+7)&~(uintptr_t)3):alias==2?((p-4)&~(uintptr_t)3):(p&~(uintptr_t)3);
        reference=(float*)out;
    }
    if(alias==4)reference=ref_state.state.vertex_data4f[(index+1)&15];
    reset_trace(map_seed,map_changes);vm_base=null_vm?NULL:reference_memory;
    _mm_setcsr(current_csr);
    if(full)reference_rsx_fetch_vertex_masked(&ref_state.state,vertex,mask,(float (*)[4])reference);
    else reference_rsx_fetch_attrib(&ref_state.state,index,vertex,reference);
    const u32 expected_csr=_mm_getcsr(),expected_calls=calls,expected_salt=salt;
    unsigned char expected_trace[sizeof resolver_trace];memcpy(expected_trace,resolver_trace,sizeof resolver_trace);
    memcpy(&expected_state,&ref_state,sizeof expected_state);
    const size_t output_offset=alias_vm?(size_t)((u8*)reference-reference_memory):0;
    u32 expected_values[64];memcpy(expected_values,reference,full?256:16);
    for(int mode=0;mode<=1;mode++){
        memcpy(&cand_state,&source,sizeof source);memcpy(candidate_memory,seed_memory,BYTES);
        cand_state.state.inline_vertex_data=candidate_memory+256;
        expected_state.state.inline_vertex_data=candidate_memory+256;
        memset(&candidate_output,0xa5,sizeof candidate_output);
        float* actual=full?candidate_output.data[0]:candidate_output.data[index];
        if(alias_vm){
            cand_state.state.inline_active=ref_state.state.inline_active;cand_state.state.inline_stride=ref_state.state.inline_stride;
            cand_state.state.inline_word_count=ref_state.state.inline_word_count;
            cand_state.state.inline_attrib_offset[index]=ref_state.state.inline_attrib_offset[index];
            actual=(float*)(candidate_memory+output_offset);
        }
        if(alias==4)actual=cand_state.state.vertex_data4f[(index+1)&15];
        ensure(rsx_vertex_fetch_set_simd(mode)==mode,"runtime mode exists");
        reset_trace(map_seed,map_changes);vm_base=null_vm?NULL:candidate_memory;
        _mm_setcsr(current_csr);
        if(full)rsx_fetch_vertex_masked(&cand_state.state,vertex,mask,(float (*)[4])actual);
        else rsx_fetch_attrib(&cand_state.state,index,vertex,actual);
        const u32 actual_csr=_mm_getcsr();
        if(actual_csr!=expected_csr){
            fprintf(stderr,"MXCSR case=%u mode=%d index=%u full=%u mask=%08X expected=%08X actual=%08X\n",current_case,mode,index,full,mask,expected_csr,actual_csr);
            for(int j=0;j<16;j++)fprintf(stderr,"attr=%d type=%u size=%u enabled=%u\n",j,source.state.vertex_attribs[j].type,source.state.vertex_attribs[j].size,source.state.vertex_attribs[j].enabled);
        }
        ensure(memcmp(actual,expected_values,full?256:16)==0,"all output bits");
        ensure(actual_csr==expected_csr,"complete MXCSR including sticky flags");
        ensure(memcmp(&expected_state,&cand_state,sizeof expected_state)==0,"complete RSX state and guard bytes");
        ensure(memcmp(reference_memory,candidate_memory,BYTES)==0,"complete guest buffers");
        ensure(calls==expected_calls && salt==expected_salt && memcmp(expected_trace,resolver_trace,sizeof resolver_trace)==0,"live resolver call sequence");
        if(!alias)ensure(memcmp(&reference_output,&candidate_output,sizeof reference_output)==0,"output defaults and canaries");
    }
    full_cases++;if(full)masked_cases++;
}
static void legacy_alias_probe(void)
{
    struct GuardState a,b;memset(&a,0,sizeof a);memset(&b,0,sizeof b);
    memcpy(reference_memory,seed_memory,BYTES);memcpy(legacy_memory,seed_memory,BYTES);
    a.state.inline_active=b.state.inline_active=1;a.state.inline_stride=b.state.inline_stride=16;
    a.state.inline_word_count=b.state.inline_word_count=4;
    a.state.inline_vertex_data=reference_memory+128;b.state.inline_vertex_data=legacy_memory+128;
    a.state.vertex_attribs[0].enabled=b.state.vertex_attribs[0].enabled=1;
    a.state.vertex_attribs[0].type=b.state.vertex_attribs[0].type=2;
    a.state.vertex_attribs[0].size=b.state.vertex_attribs[0].size=4;
    const u32 defaults[4]={0x3f812345,0xbf923456,0x7fc12345,0x80000000};
    memcpy(a.state.vertex_data4f[0],defaults,16);memcpy(b.state.vertex_data4f[0],defaults,16);
    ensure(legacy_rsx_vertex_fetch_set_simd(1)==1,"frozen legacy SIMD exists");
    _mm_setcsr(0x1f80);reference_rsx_fetch_attrib(&a.state,0,0,(float*)(reference_memory+132));
    legacy_rsx_fetch_attrib(&b.state,0,0,(float*)(legacy_memory+132));
    ensure(memcmp(reference_memory+132,legacy_memory+132,16)!=0,"old SIMD exposes overlapping-output counterexample");
}
static void dense_compare(const u8* p,u32 type,u32 size)
{
    source.state.inline_active=1;source.state.inline_vertex_data=(u8*)p;source.state.inline_stride=16;
    source.state.inline_attrib_offset[0]=0;source.state.inline_word_count=4;
    source.state.vertex_attribs[0].enabled=1;source.state.vertex_attribs[0].type=type;source.state.vertex_attribs[0].size=size;
    float expected[4],actual[4];
    _mm_setcsr(current_csr);reference_rsx_fetch_attrib(&source.state,0,0,expected);u32 flags=_mm_getcsr();
    for(int mode=0;mode<2;mode++){
        rsx_vertex_fetch_set_simd(mode);_mm_setcsr(current_csr);rsx_fetch_attrib(&source.state,0,0,actual);
        ensure(_mm_getcsr()==flags && memcmp(expected,actual,16)==0,"dense and protected-page output/FP bits");
    }
    dense_cases++;
}
#if defined(ORACLE_PACKED_NORMALIZED)
struct TrapResult {DWORD code;u32 csr;struct GuardOutput output;};
static int capture_precision_trap(EXCEPTION_POINTERS* info,struct TrapResult* result)
{
    const DWORD code=info->ExceptionRecord->ExceptionCode;
    /* Windows can report SSE precision as a specific or multiple FP fault. */
    if(code!=EXCEPTION_FLT_INEXACT_RESULT && code!=0xc00002b4u && code!=0xc00002b5u)return EXCEPTION_CONTINUE_SEARCH;
    result->code=code;result->csr=info->ContextRecord->MxCsr;
    return EXCEPTION_EXECUTE_HANDLER;
}
typedef void (*FetchFunction)(const rsx_state*,int,u32,float[4]);
static void trapped_fetch(FetchFunction fetch,struct TrapResult* result)
{
    memset(result,0xa5,sizeof *result);result->code=0;result->csr=0;
    _mm_setcsr(current_csr);
    __try {fetch(&source.state,0,0,result->output.data[0]);}
    __except(capture_precision_trap(GetExceptionInformation(),result)) {}
    _mm_setcsr(0x1f80);
    ensure(result->code!=0 && (result->csr&0x20u)!=0 && (result->csr&0x1000u)==0,"actual unmasked precision exception");
}
static void normalized_precision_traps(void)
{
    struct TrapResult expected,actual;u8 data[16];
    for(u32 masks=0;masks<32;masks++)for(u32 env=0;env<16;env++)for(u32 format=0;format<2;format++)for(u32 n=2;n<=4;n++)for(u32 at=0;at<n;at++){
        memset(&source,0,sizeof source);memset(data,0,sizeof data);
        source.state.inline_active=1;source.state.inline_vertex_data=data;source.state.inline_word_count=4;
        source.state.vertex_attribs[0].enabled=1;source.state.vertex_attribs[0].type=format?1:4;source.state.vertex_attribs[0].size=n;
        const u32 defaults[]={0x3f812345,0xbf923456,0x7fc12345,0x80000000};memcpy(source.state.vertex_data4f[0],defaults,16);
        if(format){data[at*2]=0;data[at*2+1]=1;}else data[at]=1;
        current_csr=(csr_for(env)&~(0x1f80u|0x3fu))|(masks<<7);current_case++;
        trapped_fetch(reference_rsx_fetch_attrib,&expected);
        for(int mode=0;mode<2;mode++){
            rsx_vertex_fetch_set_simd(mode);trapped_fetch(rsx_fetch_attrib,&actual);
            ensure(memcmp(&expected,&actual,sizeof expected)==0,"precision trap code/context and preceding stores with canaries");
        }
        precision_trap_cases++;
    }
}
static void normalized_exception_masks(void)
{
    u8 data[16];memset(&source,0,sizeof source);
    const u32 defaults[]={0x3f812345,0xbf923456,0x7fc12345,0x80000000};memcpy(source.state.vertex_data4f[0],defaults,16);
    for(u32 masks=0;masks<32;masks++)for(u32 env=0;env<16;env++)for(u32 format=0;format<2;format++)for(u32 n=1;n<=4;n++){
        memset(data,0,sizeof data);
        if(format){data[3]=1;data[4]=0x7f;data[5]=0xff;data[6]=0x80;}
        else {data[1]=1;data[2]=255;data[3]=128;}
        current_csr=(csr_for(env)&~0x1f80u)|0x1000u|(masks<<7);current_case++;
        dense_compare(data,format?1:4,n);normalized_mask_cases++;
    }
}
#endif
int main(int argc,char** argv)
{
    const int quick=argc>1 && strcmp(argv[1],"--quick")==0;
    u32 saved_csr=_mm_getcsr();
    seed_memory=(u8*)_aligned_malloc(BYTES,64);reference_memory=(u8*)_aligned_malloc(BYTES,64);
    candidate_memory=(u8*)_aligned_malloc(BYTES,64);legacy_memory=(u8*)_aligned_malloc(BYTES,64);
    ensure(seed_memory&&reference_memory&&candidate_memory&&legacy_memory,"oracle buffers allocated");
    for(u32 i=0;i<BYTES;i++)seed_memory[i]=(u8)random32();
    legacy_alias_probe();
    const u32 types[]={0,1,2,3,4,5,6,7,8,9,31,32,0xffffffffu};
    const u32 sizes[]={0,1,2,3,4,5,0xffffffffu},frequencies[]={0,1,2,3,16,65535};
    for(u32 environment=0;environment<16;environment++){
        current_csr=csr_for(environment);
        for(u32 trial=0;trial<(quick?64u:8192u);trial++){
            current_case++;
            memset(&source,0xa5,sizeof source);memset(&source.state,0,sizeof source.state);
            for(int i=0;i<16;i++){
                for(int c=0;c<4;c++){u32 v=random32();memcpy(&source.state.vertex_data4f[i][c],&v,4);}
                rsx_vertex_attrib* a=&source.state.vertex_attribs[i];
                a->enabled=(trial%11)?1:0;a->type=types[(trial+i)%13];a->size=sizes[(trial+i*3)%7];
                a->offset=(i&1?0x80000000u:0u)|(random32()&0x7fffffffu);
                a->stride=(trial%13)?((trial%17)?(1+random32()%64):0xffffffffu):0;
                a->frequency=frequencies[(trial+i)%6];source.state.inline_attrib_offset[i]=(trial+i*13)%512;
            }
            source.state.inline_active=(trial%3)==0;source.state.inline_stride=16;
            source.state.inline_word_count=(trial%5)?512:0;source.state.frequency_divider_op=random32();
            u32 index=trial%16,vertex=(trial%7)?(random32()%32):0xffffffffu;
            u32 alias=(trial%9==0)?(1+trial%4):0;
            const int full=trial%23==0;if(full)alias=0;
            run_case(index,vertex,random32(),full,alias,trial%19==0,random32(),trial&1);
        }
    }
    if(!quick){
        memset(&source,0,sizeof source);
        const u32 defaults[]={0x3f812345,0xbf923456,0x7fc12345,0x80000000};memcpy(source.state.vertex_data4f[0],defaults,16);
        u8 data[64];
        for(u32 word=0;word<65536;word++)for(u32 alignment=0;alignment<16;alignment++){
            current_case++;current_csr=csr_for(word&15);u8* p=data+alignment;
            for(u32 k=0;k<4;k++){u32 h=(word+k*0x3181)&65535;p[k*2]=h>>8;p[k*2+1]=h;}
            for(u32 n=1;n<=4;n++)dense_compare(p,3,n);
            for(u32 k=0;k<16;k++)p[k]=(u8)random32();
            for(u32 n=1;n<=4;n++)dense_compare(p,word&1?2:8,n);
        }
    }
#if defined(ORACLE_PACKED_NORMALIZED)
    if(!quick){
        u8 data[64];memset(&source,0,sizeof source);
        const u32 defaults[]={0x3f812345,0xbf923456,0x7fc12345,0x80000000};memcpy(source.state.vertex_data4f[0],defaults,16);
        for(u32 format=0;format<2;format++)for(u32 word=0;word<(format?65536u:256u);word++)for(u32 alignment=0;alignment<16;alignment++){
            u8* p=data+alignment;current_csr=csr_for((word+alignment)&15);current_case++;
            for(u32 k=0;k<4;k++){
                u32 value=word+k*0x3181u;
                if(format){p[k*2]=(u8)(value>>8);p[k*2+1]=(u8)value;}else p[k]=(u8)value;
            }
            for(u32 n=1;n<=4;n++){dense_compare(p,format?1:4,n);normalized_dense_cases++;}
        }
    }
    normalized_exception_masks();normalized_precision_traps();
#endif
    SYSTEM_INFO system;GetSystemInfo(&system);size_t page=system.dwPageSize;DWORD old;
    u8* protected=VirtualAlloc(NULL,page*2,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE);
    ensure(protected&&VirtualProtect(protected+page,page,PAGE_NOACCESS,&old),"protected source page");
    u8* destination=VirtualAlloc(NULL,page*2,MEM_COMMIT|MEM_RESERVE,PAGE_READWRITE);
    ensure(destination&&VirtualProtect(destination+page,page,PAGE_NOACCESS,&old),"protected destination page");
    memset(&source,0,sizeof source);
    const u32 protected_formats[]={2,3,0xffffffffu
#if defined(ORACLE_PACKED_NORMALIZED)
        ,4,1
#endif
    };
    for(u32 env=0;env<16;env++)for(u32 format=0;format<sizeof protected_formats/sizeof protected_formats[0];format++)for(u32 count=1;count<=4;count++){
        current_csr=csr_for(env);u32 type=protected_formats[format];
        u32 length=count*(type==4?1:(type==3||type==1)?2:4);u8* p=protected+page-length;
        for(u32 i=0;i<length;i++)p[i]=(u8)(i*47+13);
        dense_compare(p,type,count);guard_cases++;
        float expected[4];_mm_setcsr(current_csr);reference_rsx_fetch_attrib(&source.state,0,0,expected);u32 flags=_mm_getcsr();
        for(int mode=0;mode<2;mode++){
            memset(destination,0xa5,page);rsx_vertex_fetch_set_simd(mode);_mm_setcsr(current_csr);
            rsx_fetch_attrib(&source.state,0,0,(float*)(destination+page-16));u32 actual_flags=_mm_getcsr();
            ensure(actual_flags==flags && memcmp(destination+page-16,expected,16)==0,"protected destination output/FP bits");
            for(size_t i=0;i<page-16;i++)ensure(destination[i]==0xa5,"destination prefix canary");
        }
        destination_guard_cases++;
    }
    VirtualFree(protected,0,MEM_RELEASE);VirtualFree(destination,0,MEM_RELEASE);_mm_setcsr(saved_csr);
    printf("{\"full_state_cases\":%llu,\"candidate_modes\":2,\"alias_cases\":%llu,\"masked_vertex_cases\":%llu,\"dense_cases\":%llu,\"protected_cases\":%llu,\"destination_protected_cases\":%llu,\"mxcsr_environments\":16,\"legacy_alias_counterexample\":true,\"performance_validated\":false",
        (unsigned long long)full_cases,(unsigned long long)alias_cases,(unsigned long long)masked_cases,
        (unsigned long long)dense_cases,(unsigned long long)guard_cases,(unsigned long long)destination_guard_cases);
#if defined(ORACLE_PACKED_NORMALIZED)
    printf(",\"normalized_dense_cases\":%llu,\"normalized_mask_cases\":%llu,\"precision_trap_cases\":%llu",(unsigned long long)normalized_dense_cases,(unsigned long long)normalized_mask_cases,(unsigned long long)precision_trap_cases);
#endif
    printf("}\n");
    _aligned_free(seed_memory);_aligned_free(reference_memory);_aligned_free(candidate_memory);_aligned_free(legacy_memory);
    return 0;
}
