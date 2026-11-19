#include <stdio.h>
#include <fenv.h>
#include "vertex-packet-corpus.h"
#include "rsx_vertex_batch.h"
#define CHECK(x) do {if(!(x)){fprintf(stderr,"FAIL line=%d %s\n",__LINE__,#x);return 1;}}while(0)
#define GUARDED(type,name,count) static struct {u32 before[4];type data[count];u32 after[4];} name
GUARDED(rsx_vertex_packet,packets,32);
GUARDED(u8,raw,32*65536);
GUARDED(rsx_vertex_job,jobs,32*65);
GUARDED(u32,indices,32*65);
GUARDED(rsx_vertex_batch_draw,draws,32);
GUARDED(rsx_vertex_batch_entry,table,256);
GUARDED(rsx_vertex_batch_entry,run_table,512);
static rsx_vertex_batch batch;
static packet_corpus ctx;
static u8 source[65536];
static float expected[65][16][4],decoded[65][16][4];
static u64 vertices,total_jobs,total_packets,rejected,hash_checks;
static u32 fallbacks[7];
static void setup(void) {
    memset(&packets,0xa5,sizeof packets);memset(&raw,0xa5,sizeof raw);memset(&jobs,0xa5,sizeof jobs);
    memset(&indices,0xa5,sizeof indices);memset(&draws,0xa5,sizeof draws);memset(&table,0xa5,sizeof table);
    memset(&run_table,0xa5,sizeof run_table);
    memset(&batch,0,sizeof batch);
    batch.packets=packets.data;batch.packet_capacity=32;batch.raw=raw.data;batch.raw_capacity=sizeof raw.data;
    batch.jobs=jobs.data;batch.job_capacity=32*65;batch.indices=indices.data;batch.index_capacity=32*65;
    batch.draws=draws.data;batch.draw_capacity=32;
}
static int guards(void) {
    const u32* edges[]={packets.before,packets.after,raw.before,raw.after,jobs.before,jobs.after,
        indices.before,indices.after,draws.before,draws.after,table.before,table.after,run_table.before,run_table.after};
    for(u32 k=0;k<sizeof edges/sizeof edges[0];++k)for(u32 j=0;j<4;++j)CHECK(edges[k][j]==0xa5a5a5a5u);
    return 0;
}
static u64 update_hash(u64 hash,const void* data,size_t bytes) {
    const u8* p=(const u8*)data;for(size_t i=0;i<bytes;++i){hash^=p[i];hash*=1099511628211ull;}return hash;
}
static u64 prefix_hash(void) {
    u64 h=1469598103934665603ull;
    h=update_hash(h,batch.packets,(size_t)batch.packet_count*sizeof *batch.packets);
    h=update_hash(h,batch.raw,batch.raw_count);h=update_hash(h,batch.jobs,(size_t)batch.job_count*sizeof *batch.jobs);
    h=update_hash(h,batch.indices,(size_t)batch.index_count*4);
    return update_hash(h,batch.draws,(size_t)batch.packet_count*sizeof *batch.draws);
}
static int reject(const rsx_vertex_packet* p,const u8* bytes,u32 count,rsx_vertex_batch_entry* scratch,
    u32 scratch_count,rsx_vertex_batch_status wanted) {
    rsx_vertex_batch saved=batch;u64 h=prefix_hash();
    rsx_vertex_batch_status actual=rsx_vertex_batch_append(&batch,p,bytes,count,scratch,scratch_count);
    CHECK(actual==wanted);CHECK(!memcmp(&saved,&batch,sizeof batch));CHECK(h==prefix_hash());CHECK(!guards());
    ++rejected;++hash_checks;return 0;
}
static int differential(int nofreq) {
    const int rounds[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    setup();
    for(u32 draw=0;draw<4096;++draw) {
        const u32 mode=(draw/4)%4;CHECK(!fesetround(rounds[mode]));packet_corpus_draw(&ctx,draw);
        packet_corpus_expected(&ctx,expected);u32 original[65];memcpy(original,ctx.indices,sizeof original);
        rsx_vertex_packet p;
        rsx_vertex_packet_status status=rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,ctx.count,ctx.mask,
            mode,nofreq,source,sizeof source,packet_corpus_read,&ctx);
        if(status!=RSX_PACKET_OK){CHECK((unsigned)status<7);++fallbacks[status];continue;}
        if(batch.packet_count==batch.packet_capacity)rsx_vertex_batch_reset(&batch);
        const u32 first_job=batch.job_count,first_index=batch.index_count,packet_index=batch.packet_count;
        CHECK(rsx_vertex_batch_append(&batch,&p,source,p.raw_bytes,table.data,256)==RSX_BATCH_OK);
        const rsx_vertex_batch_draw* range=&batch.draws[packet_index];
        CHECK(range->first_job==first_job && range->first_index==first_index && range->index_count==ctx.count);
        CHECK(range->job_count<=ctx.count && range->job_count>0);
        /* Destroy the input snapshot and live state before consuming the batch. */
        memset(&p,0,sizeof p);memset(source,0x3c,sizeof source);memset(ctx.indices,0xff,sizeof ctx.indices);
        memset(ctx.state.vertex_data4f,0x55,sizeof ctx.state.vertex_data4f);ctx.state.inline_vertex_data=NULL;
        const rsx_vertex_packet* owned=&batch.packets[packet_index];
        for(u32 slot=0;slot<range->job_count;++slot) {
            const rsx_vertex_job* job=&batch.jobs[first_job+slot];
            CHECK(job->draw==packet_index && job->ordinal<ctx.count);
            CHECK(packet_corpus_decode(&ctx,owned,batch.raw+owned->raw_base,job->ordinal,decoded[slot]));
        }
        for(u32 k=0;k<ctx.count;++k) {
            const u32 slot=batch.indices[first_index+k];CHECK(slot>=first_job && slot<batch.job_count);
            u32 first=0;while(first<k && original[first]!=original[k])++first;
            CHECK(batch.jobs[slot].ordinal==first);
            CHECK(!memcmp(expected[k],decoded[slot-first_job],256));++vertices;
        }
        total_jobs+=range->job_count;++total_packets;CHECK(!guards());
    }
    CHECK(!fesetround(FE_TONEAREST));CHECK(total_packets>2000 && vertices>50000 && total_jobs<vertices);
    return 0;
}
static rsx_vertex_packet plain(u32 count) {
    rsx_vertex_packet p;memset(&p,0,sizeof p);p.magic=RSX_VERTEX_PACKET_MAGIC;p.version=1;
    p.vertex_count=count;p.raw_bytes=count*4;return p;
}
static int make_run_packet(const u32* refs,u32 count,u32 generation,rsx_vertex_packet* out) {
    memset(&ctx.state,0,sizeof ctx.state);ctx.direct=0;ctx.force_failure=0;vm_base=ctx.memory;
    for(u32 page=0;page<PACKET_BANK_BYTES/PACKET_PAGE_BYTES;++page)ctx.pages[0][page]=page;
    for(u32 slot=0;slot<16;++slot)ctx.state.vertex_data4f[slot][3]=1.0f;
    rsx_vertex_attrib* a=&ctx.state.vertex_attribs[0];a->enabled=1;a->type=2;a->size=1;a->stride=4;a->offset=0x80000000u;
    for(u32 k=0;k<257;++k) {
        const u32 bits=0x3f000000u+k*64+generation;
        ctx.memory[k*4]=(u8)(bits>>24);ctx.memory[k*4+1]=(u8)(bits>>16);
        ctx.memory[k*4+2]=(u8)(bits>>8);ctx.memory[k*4+3]=(u8)bits;
    }
    CHECK(rsx_vertex_packet_build(out,&ctx.state,refs,count,1,0,0,source,sizeof source,packet_corpus_read,&ctx)==RSX_PACKET_OK);
    return 0;
}
static int reject_run(rsx_vertex_batch_run* run,const rsx_vertex_packet* p,rsx_vertex_batch_status wanted) {
    rsx_vertex_batch saved=batch;rsx_vertex_batch_run before=*run;
    rsx_vertex_batch_entry old_table[512];memcpy(old_table,run_table.data,sizeof old_table);u64 hash=prefix_hash();
    CHECK(rsx_vertex_batch_run_append(&batch,run,p,source,p->raw_bytes)==wanted);
    CHECK(!memcmp(&saved,&batch,sizeof batch) && !memcmp(&before,run,sizeof before));
    CHECK(!memcmp(old_table,run_table.data,sizeof old_table) && prefix_hash()==hash);CHECK(!guards());
    ++rejected;++hash_checks;return 0;
}
static int continuation(void) {
    setup();CHECK(!fesetround(FE_TONEAREST));
    rsx_vertex_packet prefix=plain(1);u32 prefix_index=0;memcpy(source,&prefix_index,4);
    CHECK(rsx_vertex_batch_append(&batch,&prefix,source,4,table.data,256)==RSX_BATCH_OK);
    rsx_vertex_batch_run run;memset(&run,0,sizeof run);
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_OK);
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_INVALID);
    u32 refs[256],slots[257];for(u32 k=0;k<257;++k)slots[k]=UINT32_MAX;
    static float cached[257][16][4];u32 next=1;
    for(u32 chunk=0;chunk<3;++chunk) {
        if(chunk) {
            for(u32 k=0;k<129;++k)refs[k]=128+k;
            rsx_vertex_packet bad;CHECK(!make_run_packet(refs,129,20+chunk,&bad));
            if(chunk==1)CHECK(!reject_run(&run,&bad,RSX_BATCH_TABLE_CAPACITY));
            else {
                const u32 capacity=batch.job_capacity;batch.job_capacity=batch.job_count+3;
                CHECK(!reject_run(&run,&bad,RSX_BATCH_CAPACITY));batch.job_capacity=capacity;
            }
        }
        for(u32 k=0;k<256;++k)refs[k]=chunk*64+k%128;
        rsx_vertex_packet p;CHECK(!make_run_packet(refs,256,chunk,&p));
        for(u32 k=0;k<256;++k)if(slots[refs[k]]==UINT32_MAX) {
            slots[refs[k]]=next++;rsx_fetch_vertex_masked(&ctx.state,refs[k],1,cached[refs[k]]);
        }
        CHECK(rsx_vertex_batch_run_append(&batch,&run,&p,source,p.raw_bytes)==RSX_BATCH_OK);
        const rsx_vertex_batch_draw* range=&batch.draws[batch.packet_count-1];
        memset(source,0x6d,sizeof source);memset(&p,0,sizeof p);
        for(u32 k=0;k<256;++k) {
            const u32 slot=batch.indices[range->first_index+k];CHECK(slot==slots[refs[k]]);
            const rsx_vertex_job* job=&batch.jobs[slot];const rsx_vertex_packet* owner=&batch.packets[job->draw];
            float value[16][4];CHECK(packet_corpus_decode(&ctx,owner,batch.raw+owner->raw_base,job->ordinal,value));
            CHECK(!memcmp(value,cached[refs[k]],256));
        }
        CHECK(!guards());
    }
    CHECK(run.packet_count==3 && run.first_packet==1 && run.first_index==1 && run.first_job==1);
    CHECK(run.index_count==768 && run.job_count==256 && run.index_count/3==256);
    /* These 256-index chunks must be one draw; three separate draws lose and rephase triangles. */
    CHECK(3*(256/3)<run.index_count/3);
    rsx_vertex_batch_run_end(&run);CHECK(!run.active);
    rsx_vertex_packet p;refs[0]=0;CHECK(!make_run_packet(refs,1,30,&p));
    CHECK(!reject_run(&run,&p,RSX_BATCH_INVALID));
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_OK);
    CHECK(rsx_vertex_batch_run_append(&batch,&run,&p,source,p.raw_bytes)==RSX_BATCH_OK);
    CHECK(run.job_count==1 && run.first_job==257 && batch.indices[run.first_index]==257);
    rsx_vertex_batch_run_end(&run);
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_OK);
    CHECK(rsx_vertex_batch_append(&batch,&p,source,p.raw_bytes,table.data,256)==RSX_BATCH_OK);
    CHECK(!reject_run(&run,&p,RSX_BATCH_INVALID)); /* Interleaved append invalidates the run tail. */
    rsx_vertex_batch_run_end(&run);return 0;
}
static int reject_rewind(rsx_vertex_batch_run* run,rsx_vertex_batch_status wanted) {
    const rsx_vertex_batch saved=batch;const rsx_vertex_batch_run before=*run;
    rsx_vertex_batch_entry old_table[512];memcpy(old_table,run_table.data,sizeof old_table);const u64 hash=prefix_hash();
    CHECK(rsx_vertex_batch_run_rewind(&batch,run)==wanted);
    CHECK(!memcmp(&saved,&batch,sizeof batch) && !memcmp(&before,run,sizeof before));
    CHECK(!memcmp(old_table,run_table.data,sizeof old_table) && prefix_hash()==hash);CHECK(!guards());
    ++rejected;++hash_checks;return 0;
}
static int rewind_tail(void) {
    setup();rsx_vertex_batch_run run;memset(&run,0,sizeof run);
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_OK);
    CHECK(rsx_vertex_batch_run_rewind(&batch,&run)==RSX_BATCH_OK && !run.active);
    CHECK(!batch.packet_count && !batch.raw_count && !batch.job_count && !batch.index_count);
    CHECK(!reject_rewind(&run,RSX_BATCH_INVALID));
    rsx_vertex_packet p=plain(1);const u32 key=1;memcpy(source,&key,4);
    CHECK(rsx_vertex_batch_append(&batch,&p,source,4,table.data,256)==RSX_BATCH_OK);
    const rsx_vertex_batch prior=batch;const u64 prefix=prefix_hash();
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_OK);
    CHECK(run.raw_begin==4);
    CHECK(rsx_vertex_batch_run_append(&batch,&run,&p,source,4)==RSX_BATCH_OK);
    rsx_vertex_batch_run bad=run;bad.owner=NULL;CHECK(!reject_rewind(&bad,RSX_BATCH_INVALID));
    bad=run;bad.raw_begin=0;CHECK(!reject_rewind(&bad,RSX_BATCH_INVALID));
    bad=run;bad.raw_end=4;CHECK(!reject_rewind(&bad,RSX_BATCH_INVALID));
    bad=run;--bad.first_packet;++bad.packet_count;CHECK(!reject_rewind(&bad,RSX_BATCH_INVALID));
    bad=run;++bad.first_index;CHECK(!reject_rewind(&bad,RSX_BATCH_INVALID));
    bad=run;++bad.first_job;CHECK(!reject_rewind(&bad,RSX_BATCH_INVALID));
    bad=run;bad.table_capacity=3;CHECK(!reject_rewind(&bad,RSX_BATCH_INVALID));
    bad=run;bad.table=(rsx_vertex_batch_entry*)batch.raw;CHECK(!reject_rewind(&bad,RSX_BATCH_ALIAS));
    CHECK(rsx_vertex_batch_run_rewind(NULL,&run)==RSX_BATCH_INVALID);
    CHECK(rsx_vertex_batch_run_rewind(&batch,NULL)==RSX_BATCH_INVALID);
    CHECK(rsx_vertex_batch_run_rewind(&batch,&run)==RSX_BATCH_OK && !run.active);
    CHECK(!memcmp(&batch,&prior,sizeof batch) && prefix_hash()==prefix);
    for(u32 k=0;k<512;++k)CHECK(!run_table.data[k].key && !run_table.data[k].slot_plus_one);
    CHECK(!reject_rewind(&run,RSX_BATCH_INVALID));
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_OK);
    CHECK(rsx_vertex_batch_run_append(&batch,&run,&p,source,4)==RSX_BATCH_OK);
    CHECK(run.first_packet==1 && run.first_job==1 && batch.indices[1]==1);
    rsx_vertex_batch_run_end(&run);CHECK(!reject_rewind(&run,RSX_BATCH_INVALID));
    CHECK(rsx_vertex_batch_run_begin(&batch,&run,run_table.data,512)==RSX_BATCH_OK);
    CHECK(rsx_vertex_batch_append(&batch,&p,source,4,table.data,256)==RSX_BATCH_OK);
    CHECK(!reject_rewind(&run,RSX_BATCH_INVALID));rsx_vertex_batch_run_end(&run);
    CHECK(!guards());return 0;
}
static int boundaries(void) {
    setup();rsx_vertex_packet p=plain(8);const u32 wanted[]={0,1,0,2,1,3,2,3};
    const u32 input[]={0,UINT32_MAX,0,1,UINT32_MAX,2,1,2};memcpy(source,input,sizeof input);
    CHECK(rsx_vertex_batch_append(&batch,&p,source,p.raw_bytes,table.data,8)==RSX_BATCH_OK);
    CHECK(batch.job_count==4 && batch.index_count==8 && !memcmp(batch.indices,wanted,sizeof wanted));
    CHECK(batch.jobs[0].ordinal==0 && batch.jobs[1].ordinal==1 && batch.jobs[2].ordinal==3 && batch.jobs[3].ordinal==5);
    p.defaults[0][0]=0x7f800001u;
    CHECK(rsx_vertex_batch_append(&batch,&p,source,p.raw_bytes,table.data,8)==RSX_BATCH_OK);
    CHECK(batch.job_count==8 && batch.raw_count==64 && batch.packets[1].raw_base==32);
    for(u32 k=0;k<8;++k)CHECK(batch.indices[8+k]==wanted[k]+4);
    CHECK(batch.jobs[4].draw==1 && batch.packets[0].defaults[0][0]==0 && batch.packets[1].defaults[0][0]==0x7f800001u);
    const u32 full_packets=batch.packet_capacity,full_draws=batch.draw_capacity,full_raw=batch.raw_capacity;
    const u32 full_indices=batch.index_capacity,full_jobs=batch.job_capacity;
    batch.packet_capacity=batch.packet_count;CHECK(!reject(&p,source,32,table.data,8,RSX_BATCH_CAPACITY));batch.packet_capacity=full_packets;
    batch.draw_capacity=batch.packet_count;CHECK(!reject(&p,source,32,table.data,8,RSX_BATCH_CAPACITY));batch.draw_capacity=full_draws;
    batch.raw_capacity=batch.raw_count+31;CHECK(!reject(&p,source,32,table.data,8,RSX_BATCH_CAPACITY));batch.raw_capacity=full_raw;
    batch.index_capacity=batch.index_count+7;CHECK(!reject(&p,source,32,table.data,8,RSX_BATCH_CAPACITY));batch.index_capacity=full_indices;
    batch.job_capacity=batch.job_count+3;CHECK(!reject(&p,source,32,table.data,8,RSX_BATCH_CAPACITY));batch.job_capacity=full_jobs;
    CHECK(!reject(&p,source,32,table.data,4,RSX_BATCH_TABLE_CAPACITY));
    CHECK(!reject(&p,source,32,table.data,3,RSX_BATCH_INVALID));
    CHECK(!reject(&p,source,32,NULL,8,RSX_BATCH_INVALID));
    CHECK(!reject(&p,NULL,32,table.data,8,RSX_BATCH_INVALID));
    CHECK(!reject(&p,(const u8*)(UINTPTR_MAX-4),32,table.data,8,RSX_BATCH_INVALID));
    CHECK(!reject(&p,batch.raw,32,table.data,8,RSX_BATCH_ALIAS));
    CHECK(!reject(&p,source,32,(rsx_vertex_batch_entry*)batch.jobs,8,RSX_BATCH_ALIAS));
    u32* saved_indices=batch.indices;batch.indices=(u32*)batch.raw;
    CHECK(!reject(&p,source,32,table.data,8,RSX_BATCH_ALIAS));batch.indices=saved_indices;
    rsx_vertex_packet bad=p;bad.magic=0;CHECK(!reject(&bad,source,32,table.data,8,RSX_BATCH_PACKET_INVALID));
    bad=p;bad.vertex_count=UINT32_MAX;CHECK(!reject(&bad,source,32,table.data,8,RSX_BATCH_PACKET_INVALID));
    bad=p;bad.raw_base=4;CHECK(!reject(&bad,source,32,table.data,8,RSX_BATCH_PACKET_INVALID));
    bad=p;bad.index_offset=1;CHECK(!reject(&bad,source,32,table.data,8,RSX_BATCH_PACKET_INVALID));
    bad=p;bad.attribs[0].format=RSX_PACKET_FETCH|2|(4<<8);CHECK(!reject(&bad,source,32,table.data,8,RSX_BATCH_PACKET_INVALID));
    bad=p;bad.mask=1;bad.attribs[0].format=RSX_PACKET_FETCH|2|(1<<8);bad.attribs[0].data_offset=32;
    bad.attribs[0].source_bytes=4;bad.attribs[0].stride=4;bad.raw_bytes=68;
    CHECK(!reject(&bad,source,68,table.data,8,RSX_BATCH_PACKET_INVALID)); /* UINT32_MAX must not wrap stride. */
    CHECK(rsx_vertex_batch_append(NULL,&p,source,32,table.data,8)==RSX_BATCH_INVALID);
    CHECK(rsx_vertex_batch_append(&batch,NULL,source,32,table.data,8)==RSX_BATCH_INVALID);
    CHECK(!strcmp(rsx_vertex_batch_status_name((rsx_vertex_batch_status)-1),"unknown"));
    rsx_vertex_packet empty=plain(0);const u32 old_jobs=batch.job_count,old_indices=batch.index_count;
    CHECK(rsx_vertex_batch_append(&batch,&empty,NULL,0,NULL,0)==RSX_BATCH_OK);
    CHECK(batch.job_count==old_jobs && batch.index_count==old_indices && batch.draws[2].job_count==0);
    /* High duplicate count with a two-entry table: admission depends on unique keys. */
    p=plain(1024);for(u32 k=0;k<1024;++k)memcpy(source+k*4,&input[1],4);
    CHECK(rsx_vertex_batch_append(&batch,&p,source,p.raw_bytes,table.data,2)==RSX_BATCH_OK);
    CHECK(batch.draws[3].job_count==1 && batch.job_count==old_jobs+1);
    for(u32 k=0;k<1024;++k)CHECK(batch.indices[old_indices+k]==old_jobs);
    rsx_vertex_batch_reset(&batch);CHECK(!batch.packet_count && !batch.raw_count && !batch.job_count && !batch.index_count);
    CHECK(batch.packet_capacity==full_packets && batch.raw_capacity==full_raw);CHECK(!guards());
    /* All output capacities exactly fit, with a nonzero local index offset. */
    setup();p=plain(8);p.index_offset=12;p.raw_bytes=44;memset(source,0xdd,44);memcpy(source+12,input,sizeof input);
    batch.packet_capacity=batch.draw_capacity=1;batch.raw_capacity=44;batch.job_capacity=4;batch.index_capacity=8;
    CHECK(rsx_vertex_batch_append(&batch,&p,source,44,table.data,8)==RSX_BATCH_OK);
    CHECK(batch.job_count==4 && batch.raw_count==44 && !memcmp(batch.indices,wanted,sizeof wanted));
    CHECK(!reject(&p,source,44,table.data,8,RSX_BATCH_CAPACITY));CHECK(!guards());return 0;
}
int main(int argc,char**argv) {
    if(argc>2 || (argc==2 && strcmp(argv[1],"--nofreq")))return 2;
    const int nofreq=argc==2;
    CHECK(!_putenv_s("VP_NOFREQ",nofreq?"1":""));CHECK(!_putenv_s("VTX_TYPEDBG",""));
    CHECK(packet_corpus_init(&ctx));CHECK(!differential(nofreq));CHECK(!boundaries());CHECK(!continuation());CHECK(!rewind_tail());
    printf("{\"draws\":4096,\"packets\":%llu,\"vertices\":%llu,\"components\":%llu,\"jobs\":%llu,"
        "\"nofreq\":%s,\"bit_differences\":0,\"rejections\":%llu,\"committed_prefix_hash_checks\":%llu,"
        "\"guards_passed\":true,\"owned_mutation_test\":true,\"global_index_mapping\":true,\"first_occurrence_order\":true,"
        "\"continuation_256_chunks\":true,\"continuation_rollback_checked\":true,\"first_cached_value_preserved\":true,"
        "\"tail_rewind_prefix_and_rejections_checked\":true,"
        "\"performance_validated\":false}\n",total_packets,vertices,vertices*64,total_jobs,nofreq?"true":"false",rejected,hash_checks);
    free(ctx.memory);return 0;
}
