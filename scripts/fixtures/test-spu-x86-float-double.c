#include "spu_helpers.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef SPU_X86_FLOAT_RZ_AVAILABLE
#error "Actual experimental x86 helpers required"
#endif
SPU_THREAD_LOCAL unsigned g_spu_x86_float_rz_active;
static uint64_t rng=0x2545F4914F6CDD1Dull;
static uint32_t word(void){rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;return (uint32_t)(rng>>16);}
static void mode(uint32_t csr,unsigned active){_mm_setcsr(csr);g_spu_x86_float_rz_active=active;__asm__ volatile("" ::: "memory");}
static void results(u128* r,u128 a,u128 b,u128 c){
 r[0]=spu_dfa(a,b);r[1]=spu_dfs(a,b);r[2]=spu_dfm(a,b);
 r[3]=spu_dfma(a,b,c);r[4]=spu_dfms(a,b,c);r[5]=spu_dfnms(a,b,c);r[6]=spu_dfnma(a,b,c);
 r[7]=spu_frds(a);r[8]=spu_dfceq(a,b);r[9]=spu_dfcmeq(a,b);r[10]=spu_dfcgt(a,b);r[11]=spu_dfcmgt(a,b);r[12]=spu_fesd(a);
}
int main(void){
 if(!spu_x86_float_mode_supported())return 2;
 unsigned long bad=0;
 const long count=4000000;
 for(long it=0;it<count;it++){
  u128 a,b,c,want[13],got[13];
  for(int k=0;k<4;k++){a._u32[k]=word();b._u32[k]=word();c._u32[k]=word();
   if(it&1)a._u32[k&~1]&=0x800FFFFFu;
   if(it&2)b._u32[k&~1]=(b._u32[k&~1]&0x800FFFFFu)|0x3FF00000u;
  }
  mode(SPU_X86_MXCSR_RN,0);results(want,a,b,c);
  const uint32_t scoped=SPU_X86_MXCSR_RZFZ|((unsigned)it&0x3Fu);
  mode(scoped,1);results(got,a,b,c);
  const uint32_t after=_mm_getcsr();const unsigned active=g_spu_x86_float_rz_active;
  mode(SPU_X86_MXCSR_RN,0);
  if(after!=scoped || active!=1){if(bad++<8)fprintf(stderr,"state mismatch it=%ld csr=%08X want=%08X active=%u\n",it,after,scoped,active);}
  for(int k=0;k<13;k++)if(memcmp(&want[k],&got[k],16)){if(bad++<8)fprintf(stderr,"double mismatch it=%ld op=%d\n",it,k);}
 }
 /* Constant FRDS above a halfway boundary and an exact subnormal result. */
 u128 a;memset(&a,0,sizeof a);a._u32[0]=0x3FF00000u;a._u32[1]=0x10000004u;
 mode(SPU_X86_MXCSR_RZFZ,1);u128 r=spu_frds(a);
 if(r._u32[0]!=0x3F800001u)bad++;
 memset(&a,0,sizeof a);a._u32[0]=0x36A00000u;r=spu_frds(a);
 if(r._u32[0]!=1u)bad++;
 if(_mm_getcsr()!=SPU_X86_MXCSR_RZFZ || g_spu_x86_float_rz_active!=1)bad++;
 mode(SPU_X86_MXCSR_RN,0);
 printf("double_RN_under_RZ vectors=%ld operations=%ld mismatches=%lu directed_frds=2\n",count,count*13,bad);
 return bad?1:0;
}
