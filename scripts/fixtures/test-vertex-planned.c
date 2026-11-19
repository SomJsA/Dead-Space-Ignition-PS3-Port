#include <stdio.h>
#include <fenv.h>
#include "vertex-packet-corpus.h"
#include "rsx_vertex_batch.h"
#include "rsx_vertex_decode.h"
#ifdef TEST_SHARED
#define rsx_vertex_packet_plan rsx_vertex_shared_plan
#define rsx_vertex_packet_make_plan rsx_vertex_packet_make_shared_plan
#define rsx_vertex_packet_capture_plan rsx_vertex_packet_capture_shared_plan
#define rsx_vertex_batch_run_append_planned rsx_vertex_batch_run_append_shared
#endif
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAIL line=%d %s\n",__LINE__,#x);return 1;}}while(0)
typedef struct store {
    u32 before[4];rsx_vertex_packet packets[32];u32 after_packets[4];
    u8 raw[32*65536];u32 after_raw[4];rsx_vertex_job jobs[2080];u32 after_jobs[4];
    u32 indices[2080];u32 after_indices[4];rsx_vertex_batch_draw draws[32];u32 after_draws[4];
    rsx_vertex_batch_entry table[512];u32 after_table[4];
} store;
static store memory[2];static rsx_vertex_batch batches[2];static packet_corpus ctx;
#ifdef TEST_SHARED
static u8 staging[4*1024*1024],captured[4*1024*1024];
static u64 shared_raw_saved,shared_reads_saved;
#else
static u8 staging[65536],captured[65536];
#endif
static u64 accepted,vertices,failed_packets,budget_rejects,late_rejects,callback_count;
static u32 fail_after,early_count_change;
static rsx_vertex_batch observed;
static int read_source(void* user,int location,u64 offset,u32 bytes,void* target) {
    ++callback_count;
    const rsx_vertex_batch* b=&batches[1];
    if(b->packet_count!=observed.packet_count || b->raw_count!=observed.raw_count ||
        b->job_count!=observed.job_count || b->index_count!=observed.index_count)early_count_change=1;
    const int ok=packet_corpus_read(user,location,offset,bytes,target);
    return fail_after && callback_count==fail_after?0:ok;
}
static void setup(void) {
    memset(memory,0xa5,sizeof memory);memset(batches,0,sizeof batches);
    for(u32 i=0;i<2;++i) {
        rsx_vertex_batch* b=&batches[i];store* m=&memory[i];
        b->packets=m->packets;b->packet_capacity=b->draw_capacity=32;b->raw=m->raw;b->raw_capacity=sizeof m->raw;
        b->jobs=m->jobs;b->job_capacity=2080;b->indices=m->indices;b->index_capacity=2080;b->draws=m->draws;
    }
}
static int guards(void) {
    for(u32 i=0;i<2;++i) {
        const store* m=&memory[i];const u32* edges[]={m->before,m->after_packets,m->after_raw,m->after_jobs,m->after_indices,m->after_draws,m->after_table};
        for(u32 j=0;j<7;++j)for(u32 k=0;k<4;++k)CHECK(edges[j][k]==0xa5a5a5a5u);
    }
    CHECK(!early_count_change);return 0;
}
#ifdef TEST_SHARED
static int equal_packet(const rsx_vertex_packet* a,const u8* ar,const rsx_vertex_packet* b,const u8* br) {
    rsx_vertex_packet x=*a,y=*b;
    CHECK(a->vertex_count==b->vertex_count);
    CHECK(!memcmp(ar+a->raw_base+a->index_offset,br+b->raw_base+b->index_offset,(size_t)a->vertex_count*4));
    x.raw_base=y.raw_base=x.raw_bytes=y.raw_bytes=0;
    for(u32 slot=0;slot<16;++slot) {
        const rsx_vertex_packet_attrib *aa=&a->attribs[slot],*bb=&b->attribs[slot];
        CHECK(aa->source_bytes==bb->source_bytes);
        if(aa->format&RSX_PACKET_FETCH)CHECK(!memcmp(ar+a->raw_base+aa->data_offset,br+b->raw_base+bb->data_offset,aa->source_bytes));
        x.attribs[slot].data_offset=y.attribs[slot].data_offset=0;
    }
    CHECK(!memcmp(&x,&y,sizeof x));return 0;
}
#endif
static int equal_batches(void) {
    const rsx_vertex_batch* a=&batches[0];const rsx_vertex_batch* b=&batches[1];
    CHECK(a->packet_count==b->packet_count && a->job_count==b->job_count && a->index_count==b->index_count);
#ifdef TEST_SHARED
    for(u32 i=0;i<a->packet_count;++i)CHECK(!equal_packet(&a->packets[i],a->raw,&b->packets[i],b->raw));
#else
    CHECK(a->raw_count==b->raw_count);
    CHECK(!memcmp(a->packets,b->packets,(size_t)a->packet_count*sizeof *a->packets));CHECK(!memcmp(a->raw,b->raw,a->raw_count));
#endif
    CHECK(!memcmp(a->jobs,b->jobs,(size_t)a->job_count*sizeof *a->jobs));CHECK(!memcmp(a->indices,b->indices,(size_t)a->index_count*4));
    CHECK(!memcmp(a->draws,b->draws,(size_t)a->packet_count*sizeof *a->draws));return guards();
}
static u64 hash(const void* data,size_t bytes,u64 h) {
    const u8* p=(const u8*)data;for(size_t i=0;i<bytes;++i){h^=p[i];h*=1099511628211ull;}return h;
}
static u64 prefix(void) {
    const rsx_vertex_batch* b=&batches[1];u64 h=14695981039346656037ull;
    h=hash(b->packets,(size_t)b->packet_count*sizeof *b->packets,h);h=hash(b->raw,b->raw_count,h);
    h=hash(b->jobs,(size_t)b->job_count*sizeof *b->jobs,h);h=hash(b->indices,(size_t)b->index_count*4,h);
    return hash(b->draws,(size_t)b->packet_count*sizeof *b->draws,h);
}
static int rejection(rsx_vertex_batch_run* run,const rsx_vertex_packet_plan* plan,const u32* refs,
    rsx_vertex_batch_status wanted,rsx_vertex_packet_status packet_status,u32 expected_reads) {
    const rsx_vertex_batch saved=batches[1];const rsx_vertex_batch_run saved_run=*run;const u64 h=prefix();
    rsx_vertex_batch_entry saved_table[512];memcpy(saved_table,memory[1].table,sizeof saved_table);
    observed=saved;callback_count=0;rsx_vertex_packet_status ps=(rsx_vertex_packet_status)-1;
    CHECK(rsx_vertex_batch_run_append_planned(&batches[1],run,plan,refs,read_source,&ctx,&ps)==wanted);
    CHECK(ps==packet_status && callback_count==expected_reads);
    CHECK(!memcmp(&saved,&batches[1],sizeof saved) && !memcmp(&saved_run,run,sizeof saved_run));
    CHECK(prefix()==h && !memcmp(saved_table,memory[1].table,sizeof saved_table));CHECK(!guards());
    if(!expected_reads)++budget_rejects;else ++late_rejects;return 0;
}
static int differential(int nofreq) {
    const int modes[]={FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};setup();
    for(u32 draw=0;draw<4096;++draw) {
        CHECK(!fesetround(modes[(draw/4)%4]));packet_corpus_draw(&ctx,draw);
        rsx_vertex_packet old;const u32 mode=(draw/4)%4;
        const rsx_vertex_packet_status old_status=rsx_vertex_packet_build(&old,&ctx.state,ctx.indices,ctx.count,ctx.mask,mode,nofreq,
            staging,sizeof staging,packet_corpus_read,&ctx);
        rsx_vertex_packet_plan plan;const u64 old_reads=ctx.reads;ctx.reads=0;
        const rsx_vertex_packet_status status=rsx_vertex_packet_make_plan(&plan,&ctx.state,ctx.indices,ctx.count,ctx.mask,mode,nofreq,sizeof staging);
        CHECK(!ctx.reads);
        if(status!=RSX_PACKET_OK){CHECK(old_status!=RSX_PACKET_OK && !plan.magic);++failed_packets;continue;}
        if(batches[0].packet_count==32 || old.raw_bytes>batches[0].raw_capacity-batches[0].raw_count || plan.packet.raw_bytes>batches[1].raw_capacity-batches[1].raw_count){rsx_vertex_batch_reset(&batches[0]);rsx_vertex_batch_reset(&batches[1]);}
        rsx_vertex_batch_run runs[2];memset(runs,0,sizeof runs);
        for(u32 i=0;i<2;++i)CHECK(rsx_vertex_batch_run_begin(&batches[i],&runs[i],memory[i].table,512)==RSX_BATCH_OK);
        observed=batches[1];callback_count=0;fail_after=0;rsx_vertex_packet_status ps;
        if(old_status!=RSX_PACKET_OK) {
#ifdef TEST_SHARED
            const u64 before=prefix();const rsx_vertex_batch saved=batches[1];const rsx_vertex_batch_run saved_run=runs[1];
            CHECK(rsx_vertex_batch_run_append_planned(&batches[1],&runs[1],&plan,ctx.indices,read_source,&ctx,&ps)!=RSX_BATCH_OK);
            CHECK(ps!=RSX_PACKET_OK && prefix()==before && !memcmp(&saved,&batches[1],sizeof saved) && !memcmp(&saved_run,&runs[1],sizeof saved_run));
            CHECK(!guards());++failed_packets;
#else
            CHECK(!rejection(&runs[1],&plan,ctx.indices,RSX_BATCH_PACKET_INVALID,old_status,old_reads));++failed_packets;
#endif
        } else {
            CHECK(rsx_vertex_batch_run_append(&batches[0],&runs[0],&old,staging,old.raw_bytes)==RSX_BATCH_OK);
            CHECK(rsx_vertex_batch_run_append_planned(&batches[1],&runs[1],&plan,ctx.indices,read_source,&ctx,&ps)==RSX_BATCH_OK);
            CHECK(ps==RSX_PACKET_OK);
#ifdef TEST_SHARED
            CHECK(callback_count==plan.span_count && callback_count<=old_reads && plan.packet.raw_bytes<=old.raw_bytes);
            shared_raw_saved+=old.raw_bytes-plan.packet.raw_bytes;shared_reads_saved+=old_reads-callback_count;
#else
            CHECK(callback_count==old_reads);
#endif
            CHECK(!equal_batches());
            rsx_vertex_packet copy;
            CHECK(rsx_vertex_packet_capture_plan(&copy,&plan,ctx.indices,captured,sizeof captured,packet_corpus_read,&ctx)==RSX_PACKET_OK);
#ifdef TEST_SHARED
            CHECK(!equal_packet(&old,staging,&copy,captured));
#else
            CHECK(!memcmp(&copy,&old,sizeof old) && !memcmp(captured,staging,old.raw_bytes));
#endif
            const rsx_vertex_batch_draw* range=&batches[1].draws[batches[1].packet_count-1];
            for(u32 k=0;k<ctx.count;++k) {
                const rsx_vertex_job job=batches[1].jobs[batches[1].indices[range->first_index+k]];rsx_vertex_bits actual;float expected[16][4];
                CHECK(rsx_vertex_packet_decode_bits(&batches[1].packets[job.draw],batches[1].raw,batches[1].raw_count,job.ordinal,&actual)==RSX_DECODE_OK);
                rsx_fetch_vertex_masked(&ctx.state,ctx.indices[k],ctx.mask,expected);CHECK(!memcmp(&actual,expected,256));++vertices;
            }
            ++accepted;
        }
        for(u32 i=0;i<2;++i)rsx_vertex_batch_run_end(&runs[i]);
    }
    return 0;
}
static void be32(u8* p,u32 v){p[0]=(u8)(v>>24);p[1]=(u8)(v>>16);p[2]=(u8)(v>>8);p[3]=(u8)v;}
static void run_state(u32 generation) {
    memset(&ctx.state,0,sizeof ctx.state);ctx.direct=ctx.force_failure=0;vm_base=ctx.memory;
    for(u32 page=0;page<PACKET_BANK_BYTES/PACKET_PAGE_BYTES;++page)ctx.pages[0][page]=page;
    for(u32 slot=0;slot<16;++slot)ctx.state.vertex_data4f[slot][3]=1.0f;
    for(u32 slot=0;slot<2;++slot) {
        rsx_vertex_attrib* a=&ctx.state.vertex_attribs[slot];a->enabled=1;a->type=2;a->size=1;a->stride=4;a->offset=0x80000000u+slot*0x4000;
        for(u32 k=0;k<512;++k)be32(ctx.memory+PACKET_BANK_BYTES+slot*0x4000+k*4,0x3f000000u+k*64+generation+slot);
    }
}
static int continued_and_failures(void) {
    setup();CHECK(!fesetround(FE_TONEAREST));run_state(0);
    const u32 prior_key=777;rsx_vertex_packet prior;memset(&prior,0,sizeof prior);prior.magic=RSX_VERTEX_PACKET_MAGIC;prior.version=1;prior.vertex_count=1;prior.raw_bytes=4;
    for(u32 i=0;i<2;++i)CHECK(rsx_vertex_batch_append(&batches[i],&prior,(const u8*)&prior_key,4,memory[i].table,512)==RSX_BATCH_OK);
    rsx_vertex_batch_run runs[2];memset(runs,0,sizeof runs);
    for(u32 i=0;i<2;++i)CHECK(rsx_vertex_batch_run_begin(&batches[i],&runs[i],memory[i].table,512)==RSX_BATCH_OK);
    u32 refs[256];
    for(u32 chunk=0;chunk<3;++chunk) {
        run_state(chunk);for(u32 k=0;k<256;++k)refs[k]=chunk*64+k%128;
        rsx_vertex_packet_plan plan;CHECK(rsx_vertex_packet_make_plan(&plan,&ctx.state,refs,256,3,0,0,sizeof staging)==RSX_PACKET_OK);
        if(chunk==1) {
            const rsx_vertex_batch full=batches[1];
            batches[1].packet_capacity=batches[1].packet_count;CHECK(!rejection(&runs[1],&plan,refs,RSX_BATCH_CAPACITY,RSX_PACKET_OK,0));batches[1]=full;
            batches[1].raw_capacity=batches[1].raw_count+plan.packet.raw_bytes-1;CHECK(!rejection(&runs[1],&plan,refs,RSX_BATCH_CAPACITY,RSX_PACKET_OK,0));batches[1]=full;
            batches[1].index_capacity=batches[1].index_count+255;CHECK(!rejection(&runs[1],&plan,refs,RSX_BATCH_CAPACITY,RSX_PACKET_OK,0));batches[1]=full;
            batches[1].job_capacity=batches[1].job_count+3;CHECK(!rejection(&runs[1],&plan,refs,RSX_BATCH_CAPACITY,RSX_PACKET_OK,0));batches[1]=full;
            u32 extra[256];for(u32 k=0;k<256;++k)extra[k]=128+k;
            rsx_vertex_packet_plan large;CHECK(rsx_vertex_packet_make_plan(&large,&ctx.state,extra,256,3,0,0,sizeof staging)==RSX_PACKET_OK);
            CHECK(!rejection(&runs[1],&large,extra,RSX_BATCH_TABLE_CAPACITY,RSX_PACKET_OK,0));
            fail_after=2;CHECK(!rejection(&runs[1],&plan,refs,RSX_BATCH_PACKET_INVALID,RSX_PACKET_READ_FAILED,2));fail_after=0;
            rsx_vertex_packet_plan bad=plan;bad.spans[1].raw_offset++;CHECK(!rejection(&runs[1],&bad,refs,RSX_BATCH_PACKET_INVALID,RSX_PACKET_INVALID,0));
            CHECK(!rejection(&runs[1],&plan,batches[1].indices,RSX_BATCH_ALIAS,RSX_PACKET_OK,0));
        }
        rsx_vertex_packet old;CHECK(rsx_vertex_packet_build(&old,&ctx.state,refs,256,3,0,0,staging,sizeof staging,packet_corpus_read,&ctx)==RSX_PACKET_OK);
        CHECK(rsx_vertex_batch_run_append(&batches[0],&runs[0],&old,staging,old.raw_bytes)==RSX_BATCH_OK);
        observed=batches[1];callback_count=0;rsx_vertex_packet_status ps;
        CHECK(rsx_vertex_batch_run_append_planned(&batches[1],&runs[1],&plan,refs,read_source,&ctx,&ps)==RSX_BATCH_OK && ps==RSX_PACKET_OK);
        CHECK(!equal_batches());CHECK(!memcmp(memory[0].table,memory[1].table,sizeof memory[0].table));
    }
    CHECK(runs[1].index_count==768 && runs[1].job_count==256);return guards();
}
#ifdef TEST_SHARED
#include "vertex-shared-edge.h"
#endif
int main(int argc,char** argv) {
    if(argc>2 || (argc==2 && strcmp(argv[1],"--nofreq")))return 2;
    const int nofreq=argc==2;CHECK(!_putenv_s("VP_NOFREQ",nofreq?"1":""));CHECK(!_putenv_s("VTX_TYPEDBG",""));
    CHECK(packet_corpus_init(&ctx));CHECK(!differential(nofreq));CHECK(!continued_and_failures());
#ifdef TEST_SHARED
    CHECK(!shared_edge_cases());
    printf("{\"shared_layout\":true,\"decoded_stream_identical\":true,\"shared_raw_bytes_saved\":%llu,\"shared_callbacks_saved\":%llu,\"shared_edge_rejections\":%u,",shared_raw_saved,shared_reads_saved,shared_edge_rejections);
    printf("\"nofreq\":%s,\"accepted\":%llu,\"vertices\":%llu,\"failed_packets\":%llu,\"zero_callback_rejections\":%llu,"
#else
    printf("{\"nofreq\":%s,\"accepted\":%llu,\"vertices\":%llu,\"failed_packets\":%llu,\"zero_callback_rejections\":%llu,"
#endif
        "\"late_capture_rejections\":%llu,"
#ifdef TEST_SHARED
        "\"packet_and_raw_byte_identical\":false,\"batch_byte_identical\":false,"
#else
        "\"packet_and_raw_byte_identical\":true,\"batch_byte_identical\":true,"
#endif
        "\"continuation_256_checked\":true,\"failure_hash_and_counts_preserved\":true,\"guards_passed\":true,\"bit_differences\":0,\"performance_validated\":false}\n",
        nofreq?"true":"false",accepted,vertices,failed_packets,budget_rejects,late_rejects);free(ctx.memory);return 0;
}
