#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fenv.h>
#include <io.h>
#include <fcntl.h>
#include <xmmintrin.h>
#include "vertex-packet-corpus.h"
#include "rsx_vertex_decode.h"
#define CHECK(x) do {if(!(x)){fprintf(stderr,"FAIL line=%d %s\n",__LINE__,#x);return 1;}}while(0)
#define GUARDED(type,name,n) static struct {u32 before[4];type data[n];u32 after[4];} name
GUARDED(rsx_vertex_packet,packets,32);
GUARDED(u8,raw,32*65536);
GUARDED(rsx_vertex_job,jobs,2080);
GUARDED(u32,ib,2080);
GUARDED(rsx_vertex_batch_draw,draws,32);
GUARDED(rsx_vertex_batch_entry,table,512);
GUARDED(rsx_vertex_bits,out_vertices,2080);
GUARDED(u32,out_indices,2080);
GUARDED(u32,out_keys,2080);
GUARDED(rsx_vertex_bits,single,1);
static packet_corpus ctx;
static rsx_vertex_batch batch;
static u8 arena[65536];
static rsx_vertex_bits reference[65],stream[2080];
static float original_reference[65][16][4];
static const int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
static fenv_t expected_env;
static unsigned expected_mxcsr;
static u64 format_cases,packet_vertices,batch_vertices,batch_jobs,env_checks,rejections,recoveries;
static u32 successful_packets,fallbacks[7],stream_count;

static int set_host_environment(u32 mode) {
    CHECK(!fesetround(modes[(mode+1)%4]));CHECK(!feclearexcept(FE_ALL_EXCEPT));
    CHECK(!feraiseexcept(FE_INVALID|FE_DIVBYZERO|FE_INEXACT));
    memset(&expected_env,0,sizeof expected_env);CHECK(!fegetenv(&expected_env));expected_mxcsr=_mm_getcsr();return 0;
}
static int environment_unchanged(void) {
    fenv_t after;memset(&after,0,sizeof after);CHECK(!fegetenv(&after));
    CHECK(!memcmp(&after,&expected_env,sizeof after) && _mm_getcsr()==expected_mxcsr);++env_checks;return 0;
}
static void setup(void) {
    memset(&packets,0xa5,sizeof packets);memset(&raw,0xa5,sizeof raw);memset(&jobs,0xa5,sizeof jobs);
    memset(&ib,0xa5,sizeof ib);memset(&draws,0xa5,sizeof draws);memset(&table,0xa5,sizeof table);
    memset(&out_vertices,0xa5,sizeof out_vertices);memset(&out_indices,0xa5,sizeof out_indices);
    memset(&out_keys,0xa5,sizeof out_keys);memset(&single,0xa5,sizeof single);memset(&batch,0,sizeof batch);
    batch.packets=packets.data;batch.packet_capacity=32;batch.raw=raw.data;batch.raw_capacity=sizeof raw.data;
    batch.jobs=jobs.data;batch.job_capacity=2080;batch.indices=ib.data;batch.index_capacity=2080;
    batch.draws=draws.data;batch.draw_capacity=32;stream_count=0;
}
static int guards(void) {
    const u32* all[]={packets.before,packets.after,raw.before,raw.after,jobs.before,jobs.after,ib.before,ib.after,
        draws.before,draws.after,table.before,table.after,out_vertices.before,out_vertices.after,
        out_indices.before,out_indices.after,out_keys.before,out_keys.after,single.before,single.after};
    for(u32 i=0;i<sizeof all/sizeof all[0];++i)for(u32 k=0;k<4;++k)CHECK(all[i][k]==0xa5a5a5a5u);return 0;
}
static FILE* create_new(const char* path) {
    HANDLE handle=CreateFileA(path,GENERIC_WRITE,FILE_SHARE_READ,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(handle==INVALID_HANDLE_VALUE)return NULL;int fd=_open_osfhandle((intptr_t)handle,_O_WRONLY|_O_BINARY);
    if(fd<0){CloseHandle(handle);return NULL;}FILE* file=_fdopen(fd,"wb");if(!file)_close(fd);return file;
}
static int format_oracle(const char* cases_path,const char* expected_path,const char* output_path) {
    FILE* cases=fopen(cases_path,"rb"),*expected=fopen(expected_path,"rb"),*actual=create_new(output_path);
    CHECK(cases && expected && actual);u32 current=UINT32_MAX,record[12],wanted[4];
    while(fread(record,sizeof record,1,cases)==1) {
        CHECK(fread(wanted,sizeof wanted,1,expected)==1);
        rsx_vertex_packet p;memset(&p,0,sizeof p);p.magic=RSX_VERTEX_PACKET_MAGIC;p.version=1;
        p.vertex_count=1;p.mask=1;p.raw_bytes=52;p.rounding_mode=record[11];memcpy(p.defaults[0],record+4,16);
        u8 bytes[52]={0};memcpy(bytes+4,record,16);
        if(record[10]) {
            u32 type=record[8]>=1 && record[8]<=7?record[8]:2,count=record[9]?record[9]:4;if(count>4)count=4;
            p.attribs[0].format=type|(count<<8)|RSX_PACKET_FETCH;p.attribs[0].data_offset=4;
            p.attribs[0].stride=16;p.attribs[0].source_bytes=16;p.attribs[0].max_vertex=UINT32_MAX;
        }
        if(current!=p.rounding_mode){current=p.rounding_mode;CHECK(!set_host_environment(current));}
        CHECK(rsx_vertex_packet_decode_bits(&p,bytes,sizeof bytes,0,&single.data[0])==RSX_DECODE_OK);
        if(memcmp(single.data[0].component[0],wanted,16)) {
            fprintf(stderr,"FORMAT DIFF case=%llu type=%u count=%u rounding=%u\n",format_cases,record[8],record[9],record[11]);return 1;
        }
        for(u32 slot=1;slot<16;++slot)CHECK(!memcmp(single.data[0].component[slot],p.defaults[slot],16));
        CHECK(fwrite(single.data[0].component[0],16,1,actual)==1);CHECK(!environment_unchanged());++format_cases;
    }
    CHECK(feof(cases) && !ferror(cases) && ftell(cases)==(long)(format_cases*48) && fgetc(expected)==EOF && !ferror(expected));
    CHECK(!fclose(cases) && !fclose(expected) && !fclose(actual));CHECK(format_cases>600000);return 0;
}
static int materialize_all(void) {
    const rsx_vertex_batch_draw range={0,batch.index_count,0,batch.job_count};
    CHECK(rsx_vertex_batch_materialize(&batch,&range,out_vertices.data,batch.job_count,out_indices.data,
        batch.index_count,out_keys.data,batch.job_count)==RSX_DECODE_OK);
    CHECK(!environment_unchanged());CHECK(stream_count==range.index_count);
    for(u32 i=0;i<range.index_count;++i) {
        CHECK(out_indices.data[i]<range.job_count);CHECK(!memcmp(&out_vertices.data[out_indices.data[i]],&stream[i],256));
    }
    batch_vertices+=range.index_count;batch_jobs+=range.job_count;CHECK(!guards());return 0;
}
static int differential(int nofreq) {
    for(u32 draw=0;draw<4096;++draw) {
        const u32 mode=(draw/4)%4;CHECK(!fesetround(modes[mode]));packet_corpus_draw(&ctx,draw);
        packet_corpus_expected(&ctx,original_reference);memcpy(reference,original_reference,ctx.count*256);
        rsx_vertex_packet p;rsx_vertex_packet_status status=rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,ctx.count,ctx.mask,
            mode,nofreq,arena,sizeof arena,packet_corpus_read,&ctx);
        if(status!=RSX_PACKET_OK){CHECK((unsigned)status<7);++fallbacks[status];continue;}
        if(batch.packet_count==32){CHECK(!set_host_environment(mode));CHECK(!materialize_all());rsx_vertex_batch_reset(&batch);stream_count=0;}
        const u32 packet=batch.packet_count;u32 original[65];memcpy(original,ctx.indices,sizeof original);
        CHECK(rsx_vertex_batch_append(&batch,&p,arena,p.raw_bytes,table.data,512)==RSX_BATCH_OK);
        memcpy(stream+stream_count,reference,ctx.count*256);stream_count+=ctx.count;++successful_packets;
        memset(arena,0x6d,sizeof arena);memset(&p,0,sizeof p);ctx.state.inline_vertex_data=NULL;
        memset(ctx.state.vertex_data4f,0x5c,sizeof ctx.state.vertex_data4f);memset(ctx.indices,0xee,sizeof ctx.indices);vm_base=NULL;
        CHECK(!set_host_environment(mode));
        for(u32 k=0;k<ctx.count;++k) {
            CHECK(rsx_vertex_packet_decode_bits(&batch.packets[packet],batch.raw,batch.raw_count,k,&single.data[0])==RSX_DECODE_OK);
            CHECK(!memcmp(&single.data[0],&reference[k],256));CHECK(!environment_unchanged());++packet_vertices;
        }
        const rsx_vertex_batch_draw range=batch.draws[packet];
        CHECK(rsx_vertex_batch_materialize(&batch,&range,out_vertices.data,range.job_count,out_indices.data,range.index_count,
            out_keys.data,range.job_count)==RSX_DECODE_OK);CHECK(!environment_unchanged());
        for(u32 k=0;k<ctx.count;++k) {
            const u32 local=out_indices.data[k];CHECK(local<range.job_count && out_keys.data[local]==original[k]);
            CHECK(!memcmp(&out_vertices.data[local],&reference[k],256));
        }
        CHECK(!guards());
    }
    CHECK(!materialize_all());CHECK(packet_vertices>50000 && packet_vertices==batch_vertices && successful_packets>2000);return 0;
}
static u64 hash_outputs(void) {
    u64 hash=1469598103934665603ull;const void* pointers[]={&out_vertices,&out_indices,&out_keys};
    const size_t sizes[]={sizeof out_vertices,sizeof out_indices,sizeof out_keys};
    for(u32 n=0;n<3;++n){const u8* p=(const u8*)pointers[n];for(size_t i=0;i<sizes[n];++i){hash^=p[i];hash*=1099511628211ull;}}return hash;
}
static int materialize_reject(const rsx_vertex_batch_draw* range,u32 vc,u32 ic,u32 kc,rsx_vertex_decode_status wanted) {
    const u64 before=hash_outputs();CHECK(rsx_vertex_batch_materialize(&batch,range,out_vertices.data,vc,
        out_indices.data,ic,out_keys.data,kc)==wanted);CHECK(hash_outputs()==before);CHECK(!environment_unchanged());++rejections;return 0;
}
static rsx_vertex_packet simple_packet(void) {
    rsx_vertex_packet p;memset(&p,0,sizeof p);p.magic=RSX_VERTEX_PACKET_MAGIC;p.version=1;p.mask=1;p.vertex_count=2;p.raw_bytes=48;
    p.defaults[0][3]=0x3f800000;p.attribs[0].format=RSX_PACKET_FETCH|2|(1<<8);p.attribs[0].data_offset=8;
    p.attribs[0].stride=4;p.attribs[0].source_bytes=8;p.attribs[0].max_vertex=UINT32_MAX;
    memset(arena,0,48);const u32 refs[]={0,1};memcpy(arena,refs,8);arena[8]=0x3f;arena[9]=0x80;arena[12]=0x40;return p;
}
static int negative_cases(void) {
    setup();CHECK(!set_host_environment(0));rsx_vertex_packet p=simple_packet();
    CHECK(rsx_vertex_batch_append(&batch,&p,arena,48,table.data,512)==RSX_BATCH_OK);
    CHECK(rsx_vertex_batch_append(&batch,&p,arena,48,table.data,512)==RSX_BATCH_OK);
    rsx_vertex_batch_draw all={0,4,0,4};CHECK(!materialize_reject(&all,3,4,4,RSX_DECODE_CAPACITY));
    CHECK(!materialize_reject(&all,4,3,4,RSX_DECODE_CAPACITY));CHECK(!materialize_reject(&all,4,4,3,RSX_DECODE_CAPACITY));
    const u32 ordinal=batch.jobs[3].ordinal;batch.jobs[3].ordinal=2;
    CHECK(!materialize_reject(&all,4,4,4,RSX_DECODE_ORDINAL_RANGE));batch.jobs[3].ordinal=ordinal;
    const u32 packet=batch.jobs[3].draw;batch.jobs[3].draw=UINT32_MAX;
    CHECK(!materialize_reject(&all,4,4,4,RSX_DECODE_JOB_INVALID));batch.jobs[3].draw=packet;
    const u32 index=batch.indices[3];batch.indices[3]=UINT32_MAX;
    CHECK(!materialize_reject(&all,4,4,4,RSX_DECODE_INDEX_INVALID));batch.indices[3]=index;
    batch.packets[1].magic=0;CHECK(!materialize_reject(&all,4,4,4,RSX_DECODE_PACKET_INVALID));batch.packets[1].magic=RSX_VERTEX_PACKET_MAGIC;
    rsx_vertex_batch_draw partial={0,4,1,3};CHECK(!materialize_reject(&partial,4,4,4,RSX_DECODE_INDEX_INVALID));
    partial=all;partial.first_index=UINT32_MAX;CHECK(!materialize_reject(&partial,4,4,4,RSX_DECODE_INVALID));
    const u64 before=hash_outputs();CHECK(rsx_vertex_batch_materialize(&batch,&all,out_vertices.data,4,out_keys.data,4,out_keys.data,4)==RSX_DECODE_ALIAS);
    CHECK(hash_outputs()==before);CHECK(rsx_vertex_batch_materialize(&batch,&all,(rsx_vertex_bits*)batch.raw,4,out_indices.data,4,out_keys.data,4)==RSX_DECODE_ALIAS);
    CHECK(rsx_vertex_batch_materialize(&batch,&all,(rsx_vertex_bits*)(UINTPTR_MAX-5),4,out_indices.data,4,out_keys.data,4)==RSX_DECODE_INVALID);
    rsx_vertex_batch_draw empty={0,0,0,0};CHECK(rsx_vertex_batch_materialize(&batch,&empty,NULL,0,NULL,0,NULL,0)==RSX_DECODE_OK);
    rsx_vertex_bits old=single.data[0];rsx_vertex_packet bad=p;bad.attribs[15].format=RSX_PACKET_FETCH|2|(4<<8);bad.mask|=1u<<15;
    CHECK(rsx_vertex_packet_decode_bits(&bad,arena,48,0,&single.data[0])==RSX_DECODE_PACKET_INVALID);CHECK(!memcmp(&old,&single.data[0],256));
    CHECK(rsx_vertex_packet_decode_bits(&p,arena,48,2,&single.data[0])==RSX_DECODE_ORDINAL_RANGE);
    CHECK(rsx_vertex_packet_decode_bits(&p,arena,48,0,(rsx_vertex_bits*)arena)==RSX_DECODE_ALIAS);
    CHECK(rsx_vertex_packet_decode_bits(&p,NULL,48,0,&single.data[0])==RSX_DECODE_INVALID);
    CHECK(rsx_vertex_packet_decode_bits(&p,(const u8*)(UINTPTR_MAX-5),48,0,&single.data[0])==RSX_DECODE_INVALID);
    CHECK(!strcmp(rsx_vertex_decode_status_name((rsx_vertex_decode_status)-1),"unknown"));CHECK(!environment_unchanged());CHECK(!guards());return 0;
}
static void write_be32(u8* p,u32 value) {p[0]=(u8)(value>>24);p[1]=(u8)(value>>16);p[2]=(u8)(value>>8);p[3]=(u8)value;}
static int recovery_packet(const u32 refs[256],u32 generation,u32 mode,rsx_vertex_packet* p) {
    memset(&ctx.state,0,sizeof ctx.state);ctx.direct=ctx.force_failure=0;vm_base=ctx.memory;
    for(u32 page=0;page<PACKET_BANK_BYTES/PACKET_PAGE_BYTES;++page)ctx.pages[0][page]=page;
    for(u32 slot=0;slot<16;++slot)ctx.state.vertex_data4f[slot][3]=1.0f;
    rsx_vertex_attrib* a=&ctx.state.vertex_attribs[0];a->enabled=1;a->type=2;a->size=1;a->stride=4;a->offset=0x80000000u;
    rsx_vertex_attrib* b=&ctx.state.vertex_attribs[1];b->enabled=1;b->type=1;b->size=4;b->stride=8;b->offset=0x80002000u;
    for(u32 key=0;key<512;++key) {
        write_be32(ctx.memory+key*4,0x3f000000u+key*64+generation);
        for(u32 k=0;k<4;++k){u16 value=(u16)(key*173+generation*31+k*941);ctx.memory[8192+key*8+k*2]=(u8)(value>>8);ctx.memory[8192+key*8+k*2+1]=(u8)value;}
    }
    CHECK(rsx_vertex_packet_build(p,&ctx.state,refs,256,3,mode,0,arena,sizeof arena,packet_corpus_read,&ctx)==RSX_PACKET_OK);return 0;
}
static int recovery(void) {
    static rsx_vertex_bits shadow[512];u32 shadow_slot[512],actual_slot[512],refs[256];
    for(u32 mode=0;mode<4;++mode)for(u32 failure=0;failure<2;++failure) {
        setup();for(u32 k=0;k<512;++k)shadow_slot[k]=actual_slot[k]=UINT32_MAX;
        rsx_vertex_packet prior;memset(&prior,0,sizeof prior);prior.magic=RSX_VERTEX_PACKET_MAGIC;
        prior.version=RSX_VERTEX_PACKET_VERSION;prior.vertex_count=1;prior.raw_bytes=4;prior.defaults[0][0]=0x3f800001u;
        memset(arena,0,4);CHECK(rsx_vertex_batch_append(&batch,&prior,arena,4,table.data,512)==RSX_BATCH_OK);
        const rsx_vertex_batch earlier=batch;const rsx_vertex_packet prior_owned=batch.packets[0];
        const rsx_vertex_job prior_job=batch.jobs[0];const rsx_vertex_batch_draw prior_draw=batch.draws[0];
        u32 next=0,total_indices=0;rsx_vertex_batch_run run;memset(&run,0,sizeof run);
        CHECK(rsx_vertex_batch_run_begin(&batch,&run,table.data,512)==RSX_BATCH_OK);
        for(u32 chunk=0;chunk<3;++chunk) {
            for(u32 k=0;k<256;++k)refs[k]=chunk==0?k%128:chunk==1?128+k:256+k;
            CHECK(!fesetround(modes[mode]));rsx_vertex_packet p;CHECK(!recovery_packet(refs,chunk,mode,&p));
            for(u32 k=0;k<256;++k)if(shadow_slot[refs[k]]==UINT32_MAX) {
                float value[16][4];shadow_slot[refs[k]]=next++;rsx_fetch_vertex_masked(&ctx.state,refs[k],3,value);
                memcpy(&shadow[refs[k]],value,256);
            }
            if(chunk==0)CHECK(rsx_vertex_batch_run_append(&batch,&run,&p,arena,p.raw_bytes)==RSX_BATCH_OK);
            if(chunk==1) {
                const u32 full=batch.job_capacity;if(failure==0)batch.job_capacity=batch.job_count+3;
                CHECK(rsx_vertex_batch_run_append(&batch,&run,&p,arena,p.raw_bytes)==(failure?RSX_BATCH_TABLE_CAPACITY:RSX_BATCH_CAPACITY));
                batch.job_capacity=full;vm_base=NULL;memset(arena,0x6d,sizeof arena);
                const rsx_vertex_batch_draw prefix={run.first_index,run.index_count,run.first_job,run.job_count};
                CHECK(!set_host_environment(mode));CHECK(rsx_vertex_batch_materialize(&batch,&prefix,out_vertices.data,512,out_indices.data,768,
                    out_keys.data,512)==RSX_DECODE_OK);CHECK(!environment_unchanged());
                for(u32 k=0;k<run.job_count;++k) {
                    CHECK(out_keys.data[k]<512 && actual_slot[out_keys.data[k]]==UINT32_MAX);
                    actual_slot[out_keys.data[k]]=k;CHECK(!memcmp(&out_vertices.data[k],&shadow[out_keys.data[k]],256));
                }
                total_indices=256;
                CHECK(rsx_vertex_batch_run_rewind(&batch,&run)==RSX_BATCH_OK && !run.active);
                CHECK(!memcmp(&batch,&earlier,sizeof batch));
                CHECK(!memcmp(&batch.packets[0],&prior_owned,sizeof prior_owned) &&
                    !memcmp(&batch.jobs[0],&prior_job,sizeof prior_job) && !memcmp(&batch.draws[0],&prior_draw,sizeof prior_draw));
                CHECK(batch.indices[0]==0 && !memcmp(batch.raw,"\0\0\0\0",4));
                /* Reuse the removed GPU tail immediately; independent CPU recovery must survive. */
                CHECK(!recovery_packet(refs,99,mode,&p));
                CHECK(rsx_vertex_batch_run_begin(&batch,&run,table.data,512)==RSX_BATCH_OK);
                CHECK(rsx_vertex_batch_run_append(&batch,&run,&p,arena,p.raw_bytes)==RSX_BATCH_OK);
                CHECK(run.first_job==1 && run.first_packet==1 && run.first_index==1 && run.raw_begin==4);
                CHECK(!memcmp(&batch.packets[0],&prior_owned,sizeof prior_owned) &&
                    !memcmp(&batch.jobs[0],&prior_job,sizeof prior_job) && !memcmp(&batch.draws[0],&prior_draw,sizeof prior_draw));
                CHECK(batch.indices[0]==0 && !memcmp(batch.raw,"\0\0\0\0",4));
                /* Restore the current live source after the independent later GPU packet. */
                CHECK(!recovery_packet(refs,chunk,mode,&p));rsx_vertex_batch_run_end(&run);++recoveries;
            }
            if(chunk) {
                /* Seeded original CPU cache: only newly encountered keys read the changed live VM. */
                vm_base=ctx.memory;CHECK(!fesetround(modes[mode]));
                for(u32 k=0;k<256;++k) {
                    const u32 key=refs[k];if(actual_slot[key]==UINT32_MAX) {
                        u32 slot=0;while(slot<512 && out_keys.data[slot]!=0xa5a5a5a5u)++slot;CHECK(slot<512);
                        actual_slot[key]=slot;out_keys.data[slot]=key;
                        float value[16][4];rsx_fetch_vertex_masked(&ctx.state,key,3,value);memcpy(&out_vertices.data[slot],value,256);
                    }
                    out_indices.data[total_indices++]=actual_slot[key];
                }
            }
        }
        CHECK(next==512 && total_indices==768);
        for(u32 k=0;k<512;++k)CHECK(actual_slot[k]==shadow_slot[k] && !memcmp(&out_vertices.data[actual_slot[k]],&shadow[k],256));
        for(u32 i=0;i<768;++i) {
            const u32 key=i<256?i%128:i<512?128+i-256:256+i-512;
            CHECK(out_indices.data[i]==shadow_slot[key]);CHECK(!memcmp(&out_vertices.data[out_indices.data[i]],&shadow[key],256));
        }
        CHECK(total_indices/3==256);CHECK(!guards());
    }
    return 0;
}
int main(int argc,char**argv) {
    if(argc<4 || argc>5 || (argc==5 && strcmp(argv[4],"--nofreq"))){fprintf(stderr,"usage: oracle CASES EXPECTED NEW_ACTUAL [--nofreq]\n");return 2;}
    const int nofreq=argc==5;CHECK(!_putenv_s("VP_NOFREQ",nofreq?"1":""));CHECK(!_putenv_s("VTX_TYPEDBG",""));
    CHECK(packet_corpus_init(&ctx));setup();if(!nofreq)CHECK(!format_oracle(argv[1],argv[2],argv[3]));
    setup();CHECK(!differential(nofreq));CHECK(!negative_cases());CHECK(!recovery());
    printf("{\"nofreq\":%s,\"format_cases\":%llu,\"packets\":%u,\"packet_vertices\":%llu,\"packet_components\":%llu,"
        "\"materialized_stream_vertices\":%llu,\"materialized_jobs\":%llu,\"fenv_checks\":%llu,\"preflight_rejections\":%llu,"
        "\"recovery_runs\":%llu,\"recovery_stream_vertices\":%llu,\"bit_differences\":0,\"live_vm_disabled\":true,"
        "\"caller_fenv_preserved\":true,\"guards_passed\":true,\"late_failure_destinations_unchanged\":true,"
        "\"takeover_rewinds_only_tail\":true,\"later_gpu_tail_reuse_checked\":true,"
        "\"performance_validated\":false}\n",nofreq?"true":"false",format_cases,successful_packets,packet_vertices,packet_vertices*64,
        batch_vertices,batch_jobs,env_checks,rejections,recoveries,recoveries*768);
    free(ctx.memory);return 0;
}
