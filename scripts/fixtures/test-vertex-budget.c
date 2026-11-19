/* Differential scheduling test against the separately compiled frozen r5 C
 * implementation. The optimized schedule may skip begin/empty-rewind only
 * for independent draws whose initial budgets certainly reject. */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "rsx_vertex_batch.h"
u8* vm_base; /* Packet builder is linked, but this budget-only fixture has no VM. */
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAIL %d %s\n",__LINE__,#x);return 1;}}while(0)
rsx_vertex_batch_status r5_append(rsx_vertex_batch*,const rsx_vertex_packet*,const u8*,u32,rsx_vertex_batch_entry*,u32);
rsx_vertex_batch_status r5_begin(rsx_vertex_batch*,rsx_vertex_batch_run*,rsx_vertex_batch_entry*,u32);
rsx_vertex_batch_status r5_run_append(rsx_vertex_batch*,rsx_vertex_batch_run*,const rsx_vertex_packet*,const u8*,u32);
rsx_vertex_batch_status r5_rewind(rsx_vertex_batch*,rsx_vertex_batch_run*);
void r5_end(rsx_vertex_batch_run*);
typedef struct store {
    u32 before[4];rsx_vertex_packet packets[32];u32 after_packets[4];
    u8 raw[65536];u32 after_raw[4];rsx_vertex_job jobs[2048];u32 after_jobs[4];
    u32 indices[4096];u32 after_indices[4];rsx_vertex_batch_draw draws[32];u32 after_draws[4];
    rsx_vertex_batch_entry table[512];u32 after_table[4];
} store;
static store memory[2];static rsx_vertex_batch batches[2];static u32 source[300];
static u64 trials,skipped,late_rejections,successes,continued;
static void setup(void) {
    memset(memory,0xa5,sizeof memory);memset(batches,0,sizeof batches);
    for(u32 i=0;i<2;++i) {
        rsx_vertex_batch* b=&batches[i];store* m=&memory[i];
        b->packets=m->packets;b->packet_capacity=b->draw_capacity=32;b->raw=m->raw;b->raw_capacity=sizeof m->raw;
        b->jobs=m->jobs;b->job_capacity=2048;b->indices=m->indices;b->index_capacity=4096;b->draws=m->draws;
    }
}
static int equal(void) {
    const rsx_vertex_batch* a=&batches[0];const rsx_vertex_batch* b=&batches[1];
    CHECK(a->packet_count==b->packet_count && a->raw_count==b->raw_count && a->job_count==b->job_count && a->index_count==b->index_count);
    CHECK(!memcmp(a->packets,b->packets,(size_t)a->packet_count*sizeof *a->packets));CHECK(!memcmp(a->raw,b->raw,a->raw_count));
    CHECK(!memcmp(a->jobs,b->jobs,(size_t)a->job_count*sizeof *a->jobs));CHECK(!memcmp(a->indices,b->indices,(size_t)a->index_count*4));
    CHECK(!memcmp(a->draws,b->draws,(size_t)a->packet_count*sizeof *a->draws));
    for(u32 i=0;i<2;++i) {
        const store* m=&memory[i];const u32* edges[]={m->before,m->after_packets,m->after_raw,m->after_jobs,m->after_indices,m->after_draws,m->after_table};
        for(u32 j=0;j<7;++j)for(u32 k=0;k<4;++k)CHECK(edges[j][k]==0xa5a5a5a5u);
    }
    return 0;
}
static rsx_vertex_packet packet(u32 count,u32 modulus,u32 shift) {
    rsx_vertex_packet p;memset(&p,0,sizeof p);p.magic=RSX_VERTEX_PACKET_MAGIC;p.version=RSX_VERTEX_PACKET_VERSION;
    p.vertex_count=count;p.raw_bytes=4*count;
    for(u32 i=0;i<count;++i)source[i]=i%modulus+shift;
    return p;
}
static int corpus(void) {
    for(u32 trial=0;trial<8192;++trial) {
        setup();const rsx_vertex_packet prior=packet(17,13,UINT32_MAX-12);
        CHECK(r5_append(&batches[0],&prior,(const u8*)source,prior.raw_bytes,memory[0].table,512)==RSX_BATCH_OK);
        CHECK(rsx_vertex_batch_append(&batches[1],&prior,(const u8*)source,prior.raw_bytes,memory[1].table,512)==RSX_BATCH_OK);
        rsx_vertex_batch_run runs[2];memset(runs,0,sizeof runs);
        const int cont=trial%3==0;
        if(cont) {
            CHECK(r5_begin(&batches[0],&runs[0],memory[0].table,512)==RSX_BATCH_OK);
            CHECK(rsx_vertex_batch_run_begin(&batches[1],&runs[1],memory[1].table,512)==RSX_BATCH_OK);
            const rsx_vertex_packet first=packet(64,19,0);
            CHECK(r5_run_append(&batches[0],&runs[0],&first,(const u8*)source,first.raw_bytes)==RSX_BATCH_OK);
            CHECK(rsx_vertex_batch_run_append(&batches[1],&runs[1],&first,(const u8*)source,first.raw_bytes)==RSX_BATCH_OK);
            ++continued;
        }
        rsx_vertex_packet p=packet(1+trial%300,1+(trial*17)%300,(trial%2)?1000:0);
        const u32 variant=(trial/7)%10;
        for(u32 i=0;i<2;++i) {
            rsx_vertex_batch* b=&batches[i];
            switch(variant) {
            case 0:b->packet_capacity=b->packet_count;break;
            case 1:b->draw_capacity=b->packet_count;break;
            case 2:b->raw_capacity=b->raw_count+p.raw_bytes-1;break;
            case 3:b->raw_capacity=b->raw_count+p.raw_bytes;break;
            case 4:b->index_capacity=b->index_count+p.vertex_count-1;break;
            case 5:b->index_capacity=b->index_count+p.vertex_count;break;
            case 6:b->job_capacity=b->job_count;break;
            case 7:b->job_capacity=b->job_count+3;break;
            case 8:p=packet(300,300,1000);break; /* exact hash occupancy failure */
            default:break;
            }
        }
        const rsx_vertex_batch saved=batches[1];const rsx_vertex_batch_run saved_run=runs[1];
        static store saved_memory;saved_memory=memory[1];
        const rsx_vertex_batch_status budget=rsx_vertex_batch_packet_budget(&batches[1],&p);
        CHECK(!memcmp(&saved,&batches[1],sizeof saved) && !memcmp(&saved_run,&runs[1],sizeof saved_run));
        CHECK(!memcmp(&saved_memory,&memory[1],sizeof saved_memory));
        if(!cont)CHECK(r5_begin(&batches[0],&runs[0],memory[0].table,512)==RSX_BATCH_OK);
        const rsx_vertex_batch_status old=r5_run_append(&batches[0],&runs[0],&p,(const u8*)source,p.raw_bytes);
        rsx_vertex_batch_status now;
        if(!cont && budget==RSX_BATCH_CAPACITY) {
            now=budget;++skipped;
            CHECK(!memcmp(&saved,&batches[1],sizeof saved) && !memcmp(&saved_run,&runs[1],sizeof saved_run));
            CHECK(!memcmp(&saved_memory,&memory[1],sizeof saved_memory));
        } else {
            CHECK(budget==RSX_BATCH_OK || budget==RSX_BATCH_CAPACITY);
            if(!cont)CHECK(rsx_vertex_batch_run_begin(&batches[1],&runs[1],memory[1].table,512)==RSX_BATCH_OK);
            now=rsx_vertex_batch_run_append(&batches[1],&runs[1],&p,(const u8*)source,p.raw_bytes);
        }
        CHECK(old==now);
        if(now!=RSX_BATCH_OK) {
            CHECK(r5_rewind(&batches[0],&runs[0])==RSX_BATCH_OK);
            if(cont || budget!=RSX_BATCH_CAPACITY)CHECK(rsx_vertex_batch_run_rewind(&batches[1],&runs[1])==RSX_BATCH_OK);
            if(budget==RSX_BATCH_OK)++late_rejections;
        } else {
            ++successes;CHECK(!memcmp(memory[0].table,memory[1].table,sizeof memory[0].table));
            r5_end(&runs[0]);rsx_vertex_batch_run_end(&runs[1]);
        }
        CHECK(!equal());++trials;
    }
    return 0;
}
static int boundaries(void) {
    setup();rsx_vertex_batch b=batches[1];rsx_vertex_packet p=packet(1,1,0);
    CHECK(rsx_vertex_batch_packet_budget(NULL,&p)==RSX_BATCH_INVALID);
    CHECK(rsx_vertex_batch_packet_budget(&b,NULL)==RSX_BATCH_INVALID);
    b.raw_count=4;b.raw_capacity=3;CHECK(rsx_vertex_batch_packet_budget(&b,&p)==RSX_BATCH_INVALID);
    b=batches[1];b.raw_count=1;CHECK(rsx_vertex_batch_packet_budget(&b,&p)==RSX_BATCH_INVALID);
    b=batches[1];b.job_count=RSX_VERTEX_BATCH_MAX_JOBS+1;b.job_capacity=b.job_count;
    CHECK(rsx_vertex_batch_packet_budget(&b,&p)==RSX_BATCH_INVALID);
    b=batches[1];b.packet_count=UINT32_MAX/(u32)sizeof p;b.packet_capacity=b.draw_capacity=b.packet_count+1;
    CHECK(rsx_vertex_batch_packet_budget(&b,&p)==RSX_BATCH_CAPACITY);
    CHECK(r5_append(&b,&p,(const u8*)source,p.raw_bytes,memory[1].table,512)==RSX_BATCH_CAPACITY);
    ++b.packet_count;b.packet_capacity=b.draw_capacity=b.packet_count;
    CHECK(rsx_vertex_batch_packet_budget(&b,&p)==RSX_BATCH_INVALID);
    return 0;
}
int main(void) {
    CHECK(!corpus());CHECK(!boundaries());CHECK(trials==8192 && skipped>1000 && successes>1000 && late_rejections>1000 && continued>2000);
    printf("{\"trials\":%llu,\"skipped_begin_and_rewind\":%llu,\"late_rejections\":%llu,\"accepted\":%llu,\"continuations\":%llu,"
        "\"frozen_r5_differential\":true,\"prefix_and_guards_identical\":true,\"early_rejection_entire_storage_unchanged\":true,\"performance_validated\":false}\n",
        trials,skipped,late_rejections,successes,continued);return 0;
}
