/* Fresh scheduling versus separately compiled, immutable r7 C. Generic append
 * is deliberately unchanged. In particular a full continuation hash may reuse
 * every vertex even when both global and caller additional job room are zero. */
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include "rsx_vertex_decode.h"
u8* vm_base;
#define CHECK(x) do{if(!(x)){fprintf(stderr,"FAIL %d %s\n",__LINE__,#x);return 1;}}while(0)
rsx_vertex_batch_status r7_begin(rsx_vertex_batch*,rsx_vertex_batch_run*,rsx_vertex_batch_entry*,u32);
rsx_vertex_batch_status r7_shared(rsx_vertex_batch*,rsx_vertex_batch_run*,const rsx_vertex_shared_plan*,const u32*,rsx_vertex_packet_read_fn,void*,rsx_vertex_packet_status*);
rsx_vertex_batch_status r7_rewind(rsx_vertex_batch*,rsx_vertex_batch_run*);
typedef struct store {
    u32 before[4];rsx_vertex_packet packets[32];u32 after_packets[4];
    u8 raw[65536];u32 after_raw[4];rsx_vertex_job jobs[2048];u32 after_jobs[4];
    u32 indices[4096];u32 after_indices[4];rsx_vertex_batch_draw draws[32];u32 after_draws[4];
    rsx_vertex_batch_entry table[512];u32 after_table[4];
} store;
typedef struct context {u32 side,seed,calls,early_change;rsx_vertex_batch observed;} context;
static store memory[2],saved_memory;static rsx_vertex_batch batches[2];static u32 refs[300];
static context contexts[2];
static u64 trials,early_job,early_caller,early_initial,successes,late_rejections,zero_room_hits,empty_success,cache_bit_checks;
static void setup(void) {
    memset(memory,0xa5,sizeof memory);memset(batches,0,sizeof batches);memset(contexts,0,sizeof contexts);
    for(u32 i=0;i<2;++i) {
        rsx_vertex_batch* b=&batches[i];store* m=&memory[i];contexts[i].side=i;
        b->packets=m->packets;b->packet_capacity=b->draw_capacity=32;b->raw=m->raw;b->raw_capacity=sizeof m->raw;
        b->jobs=m->jobs;b->job_capacity=2048;b->indices=m->indices;b->index_capacity=4096;b->draws=m->draws;
    }
}
static int read_source(void* user,int location,u64 offset,u32 bytes,void* target) {
    context* c=(context*)user;const rsx_vertex_batch* b=&batches[c->side];++c->calls;
    if(b->packet_count!=c->observed.packet_count || b->raw_count!=c->observed.raw_count ||
        b->index_count!=c->observed.index_count || b->job_count!=c->observed.job_count)c->early_change=1;
    if(location || offset || bytes!=8192)return 0;
    u8* p=(u8*)target;
    for(u32 k=0;k<2048;++k){const u32 v=0x3f000000u+k*64+c->seed;p[k*4]=(u8)(v>>24);p[k*4+1]=(u8)(v>>16);p[k*4+2]=(u8)(v>>8);p[k*4+3]=(u8)v;}
    return 1;
}
static rsx_vertex_shared_plan plan(u32 count,u32 modulus,u32 shift,int fetch) {
    rsx_vertex_shared_plan p;memset(&p,0,sizeof p);p.magic=RSX_VERTEX_SHARED_PLAN_MAGIC;
    p.packet.magic=RSX_VERTEX_PACKET_MAGIC;p.packet.version=1;p.packet.mask=1;p.packet.vertex_count=count;p.packet.raw_bytes=count*4;
    for(u32 slot=0;slot<16;++slot)p.packet.defaults[slot][3]=0x3f800000u;
    for(u32 i=0;i<count;++i)refs[i]=i%modulus+shift;
    if(fetch && count) {
        rsx_vertex_packet_attrib* a=&p.packet.attribs[0];a->data_offset=count*4;a->stride=4;a->source_bytes=8192;
        a->format=RSX_PACKET_FETCH|2|(1u<<8);a->max_vertex=UINT32_MAX;
        p.spans[0].raw_offset=count*4;p.spans[0].bytes=8192;p.spans[0].slot_mask=1;p.span_count=1;
        p.packet.raw_bytes+=8192+32;
    }
    p.separate_raw_bytes=p.packet.raw_bytes;p.separate_source_bytes=p.span_count*8192;p.separate_span_count=p.span_count;
    return p;
}
static int equal(void) {
    const rsx_vertex_batch *a=&batches[0],*b=&batches[1];
    CHECK(a->packet_count==b->packet_count && a->raw_count==b->raw_count && a->job_count==b->job_count && a->index_count==b->index_count);
    CHECK(!memcmp(a->packets,b->packets,(size_t)a->packet_count*sizeof *a->packets));CHECK(!memcmp(a->raw,b->raw,a->raw_count));
    CHECK(!memcmp(a->jobs,b->jobs,(size_t)a->job_count*sizeof *a->jobs));CHECK(!memcmp(a->indices,b->indices,(size_t)a->index_count*4));
    CHECK(!memcmp(a->draws,b->draws,(size_t)a->packet_count*sizeof *a->draws));
    for(u32 i=0;i<2;++i) {
        const store* m=&memory[i];const u32* edges[]={m->before,m->after_packets,m->after_raw,m->after_jobs,m->after_indices,m->after_draws,m->after_table};
        for(u32 j=0;j<7;++j)for(u32 k=0;k<4;++k)CHECK(edges[j][k]==0xa5a5a5a5u);
        CHECK(!contexts[i].early_change);
    }
    return 0;
}
static rsx_vertex_batch_status append(u32 side,rsx_vertex_batch_run* run,const rsx_vertex_shared_plan* p,u32 room) {
    rsx_vertex_batch* b=&batches[side];const u32 cap=b->job_capacity;
    if(room<cap-b->job_count)b->job_capacity=b->job_count+room;
    contexts[side].observed=*b;contexts[side].calls=0;rsx_vertex_packet_status ps;
    const rsx_vertex_batch_status status=side?
        rsx_vertex_batch_run_append_shared(b,run,p,refs,read_source,&contexts[side],&ps):
        r7_shared(b,run,p,refs,read_source,&contexts[side],&ps);
    if(ps!=RSX_PACKET_OK){fprintf(stderr,"Unexpected capture status %u\n",(u32)ps);contexts[side].early_change=1;}
    b->job_capacity=cap;return status;
}
static int corpus(void) {
    for(u32 trial=0;trial<8192;++trial) {
        setup();rsx_vertex_batch_run runs[2];memset(runs,0,sizeof runs);
        rsx_vertex_shared_plan prior=plan(17,13,UINT32_MAX-12,0);
        CHECK(r7_begin(&batches[0],&runs[0],memory[0].table,512)==RSX_BATCH_OK);
        CHECK(rsx_vertex_batch_run_begin(&batches[1],&runs[1],memory[1].table,512)==RSX_BATCH_OK);
        CHECK(append(0,&runs[0],&prior,UINT32_MAX)==RSX_BATCH_OK && append(1,&runs[1],&prior,UINT32_MAX)==RSX_BATCH_OK);
        rsx_vertex_batch_run_end(&runs[0]);rsx_vertex_batch_run_end(&runs[1]);
        const int cont=trial%3==0;const u32 variant=(trial/7)%11;
        if(cont) {
            const rsx_vertex_shared_plan first=plan(64,19,0,1);contexts[0].seed=contexts[1].seed=1;
            CHECK(r7_begin(&batches[0],&runs[0],memory[0].table,512)==RSX_BATCH_OK);
            CHECK(rsx_vertex_batch_run_begin(&batches[1],&runs[1],memory[1].table,512)==RSX_BATCH_OK);
            CHECK(append(0,&runs[0],&first,UINT32_MAX)==RSX_BATCH_OK && append(1,&runs[1],&first,UINT32_MAX)==RSX_BATCH_OK);
        }
        rsx_vertex_shared_plan p=plan(1+trial%300,1+trial*17%300,(trial%2)?1000:0,1);u32 room=UINT32_MAX;
        if(variant==6)p=plan(300,300,1000,1);
        if(variant==7){p=plan(1+trial%300,cont?19:1,0,1);room=0;}
        if(variant==8){p=plan(0,1,0,0);room=0;}
        contexts[0].seed=contexts[1].seed=17+trial%128;
        for(u32 i=0;i<2;++i) {
            rsx_vertex_batch* b=&batches[i];
            switch(variant) {
            case 0:b->packet_capacity=b->packet_count;break;
            case 1:b->raw_capacity=b->raw_count+p.packet.raw_bytes-1;break;
            case 2:b->index_capacity=b->index_count+p.packet.vertex_count-1;break;
            case 3:b->job_capacity=b->job_count;break;
            case 4:room=0;break;
            case 5:b->job_capacity=b->job_count+1;break;
            case 7:case 8:b->job_capacity=b->job_count;break;
            case 9:b->raw_capacity=b->raw_count+p.packet.raw_bytes;break;
            default:break;
            }
        }
        const rsx_vertex_batch saved=batches[1];const rsx_vertex_batch_run saved_run=runs[1];saved_memory=memory[1];
        const rsx_vertex_batch_status initial=rsx_vertex_batch_packet_budget(&batches[1],&p.packet);
        const rsx_vertex_batch_status budget=cont?initial:rsx_vertex_batch_fresh_budget(&batches[1],&p.packet,room);
        CHECK(!memcmp(&saved,&batches[1],sizeof saved) && !memcmp(&saved_memory,&memory[1],sizeof saved_memory) && !memcmp(&saved_run,&runs[1],sizeof saved_run));
        if(!cont)CHECK(r7_begin(&batches[0],&runs[0],memory[0].table,512)==RSX_BATCH_OK);
        const rsx_vertex_batch_status old=append(0,&runs[0],&p,room);rsx_vertex_batch_status now;
        if(!cont && budget==RSX_BATCH_CAPACITY) {
            now=budget;
            if(initial!=RSX_BATCH_OK)++early_initial;else if(saved.job_count==saved.job_capacity)++early_job;else ++early_caller;
            CHECK(!memcmp(&saved,&batches[1],sizeof saved) && !memcmp(&saved_memory,&memory[1],sizeof saved_memory) && !memcmp(&saved_run,&runs[1],sizeof saved_run));
            CHECK(!contexts[0].calls);
        } else {
            if(!cont)CHECK(rsx_vertex_batch_run_begin(&batches[1],&runs[1],memory[1].table,512)==RSX_BATCH_OK);
            now=append(1,&runs[1],&p,room);CHECK(contexts[0].calls==contexts[1].calls);
        }
        CHECK(old==now);
        if(now!=RSX_BATCH_OK) {
            CHECK(r7_rewind(&batches[0],&runs[0])==RSX_BATCH_OK);
            if(cont || budget!=RSX_BATCH_CAPACITY)CHECK(rsx_vertex_batch_run_rewind(&batches[1],&runs[1])==RSX_BATCH_OK);
            if(budget==RSX_BATCH_OK)++late_rejections;
        } else {
            ++successes;if(!p.packet.vertex_count && !room)++empty_success;
            if(cont && variant==7) {
                CHECK(batches[1].job_count==saved.job_count && contexts[1].calls==1);++zero_room_hits;
                for(u32 k=0;k<p.packet.vertex_count;++k) {
                    const rsx_vertex_job job=batches[1].jobs[batches[1].indices[saved.index_count+k]];rsx_vertex_bits bits;
                    CHECK(job.draw==runs[1].first_packet);
                    CHECK(rsx_vertex_packet_decode_bits(&batches[1].packets[job.draw],batches[1].raw,batches[1].raw_count,job.ordinal,&bits)==RSX_DECODE_OK);
                    CHECK(bits.component[0][0]==0x3f000000u+refs[k]*64+1);++cache_bit_checks;
                }
            }
            CHECK(!memcmp(memory[0].table,memory[1].table,sizeof memory[0].table));
        }
        CHECK(!equal());++trials;
    }
    return 0;
}
static int boundaries(void) {
    setup();rsx_vertex_batch b=batches[1];rsx_vertex_shared_plan p=plan(1,1,0,1);
    CHECK(rsx_vertex_batch_fresh_budget(NULL,&p.packet,0)==RSX_BATCH_INVALID);
    CHECK(rsx_vertex_batch_fresh_budget(&b,NULL,0)==RSX_BATCH_INVALID);
    b.job_count=b.job_capacity+1;CHECK(rsx_vertex_batch_fresh_budget(&b,&p.packet,0)==RSX_BATCH_INVALID);
    b=batches[1];b.job_count=RSX_VERTEX_BATCH_MAX_JOBS;b.job_capacity=b.job_count+1;
    CHECK(rsx_vertex_batch_fresh_budget(&b,&p.packet,UINT32_MAX)==RSX_BATCH_CAPACITY);
    p=plan(0,1,0,0);CHECK(rsx_vertex_batch_fresh_budget(&b,&p.packet,0)==RSX_BATCH_OK);
    ++b.job_count;CHECK(rsx_vertex_batch_fresh_budget(&b,&p.packet,0)==RSX_BATCH_INVALID);
    return 0;
}
int main(void) {
    CHECK(!corpus());CHECK(!boundaries());CHECK(trials==8192 && early_job>500 && early_caller>300 && early_initial>1000 && zero_room_hits>200 && empty_success>500 && cache_bit_checks>10000);
    printf("{\"trials\":%llu,\"fresh_job_rejections\":%llu,\"fresh_caller_rejections\":%llu,\"initial_budget_rejections\":%llu,\"late_rejections\":%llu,\"accepted\":%llu,"
        "\"zero_room_continuation_hits\":%llu,\"zero_room_empty_successes\":%llu,\"first_cache_bit_checks\":%llu,\"frozen_r7_differential\":true,"
        "\"prefix_and_guards_identical\":true,\"early_rejection_entire_storage_unchanged\":true,\"callback_publication_preserved\":true,\"performance_validated\":false}\n",
        trials,early_job,early_caller,early_initial,late_rejections,successes,zero_room_hits,empty_success,cache_bit_checks);return 0;
}
