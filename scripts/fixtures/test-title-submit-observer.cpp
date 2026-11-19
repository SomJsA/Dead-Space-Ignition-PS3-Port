#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rsx_title_submit_trace.h"
static int enabled,count;
static uint64_t captured[5];
extern "C" int rsx_frame_lineage_enabled(void){return enabled;}
extern "C" void rsx_frame_lineage_event(unsigned kind,uint64_t a,uint64_t b,uint64_t c,uint64_t d)
{count++;captured[0]=kind;captured[1]=a;captured[2]=b;captured[3]=c;captured[4]=d;}
static void ensure(int okay,const char* why){if(!okay){fprintf(stderr,"FAIL %s\n",why);exit(1);}}
int main(void)
{
    enabled=0;rsx_title_submit_observe((const ppu_context*)1,1,2);ensure(count==0,"disabled invalid context is untouched");
    enabled=1;rsx_title_submit_observe(NULL,1,2);ensure(count==0,"null context ignored");
    const uint32_t values[]={0,1,0x10000,0xffffffff};
    int cases=0;
    for(int mode=0;mode<2;mode++)for(int known=0;known<2;known++)for(unsigned i=0;i<4;i++)for(unsigned j=0;j<4;j++){
        ppu_context ctx,before;
        unsigned char* bytes=(unsigned char*)&ctx;
        for(size_t k=0;k<sizeof ctx;k++)bytes[k]=(unsigned char)((k*37+i*11+j)&255);
        ctx.lr=known?0xe0384:0xe0388;ctx.thread_id=0x1234567800000000ull|values[i];
        ctx.gpr[28]=0xaabbccdd00000000ull|values[i];ctx.gpr[29]=0x1122334400000000ull|values[j];
        memcpy(&before,&ctx,sizeof ctx);enabled=mode;count=0;
        rsx_title_submit_observe(&ctx,values[i],values[j]);
        ensure(memcmp(&before,&ctx,sizeof ctx)==0,"complete architectural context unchanged");
        ensure(count==(mode&&known?1:0),"known LR gating");
        if(count){
            ensure(captured[0]==20 && captured[1]==((uint64_t)values[i]<<32|0xe0384),"packed thread/LR");
            ensure(captured[2]==values[i] && captured[3]==values[j],"EA and offset preserved");
            ensure(captured[4]==((uint64_t)values[i]<<32|values[j]),"packed control/context low words");
        }
        cases++;
    }
    printf("{\"full_context_cases\":%d,\"disabled_invalid_pointer\":true,\"guest_memory_access\":false}\n",cases);
    return 0;
}
