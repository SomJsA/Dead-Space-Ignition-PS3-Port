/* Scratch proof: remove byte-order round trips from the existing SSE4.1 op.
 * This fixture does not change the production helper or enable AVX-512/VBMI.
 */
#include "spu_helpers.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#if !defined(__SSE4_1__)
#error "Test requires the same SSE4.1 path used by the native AVX2 build"
#endif

static inline u128 host_order_shufb(u128 a, u128 b, u128 c)
{
    __m128i A,B,C;
    memcpy(&A,&a,16);memcpy(&B,&b,16);memcpy(&C,&c,16);
    /* Host byte h is SPU byte h^3. C already stores the selector for that
     * output byte: only the source selector needs the within-word xor. */
    const __m128i idx=_mm_and_si128(_mm_xor_si128(C,_mm_set1_epi8(3)),_mm_set1_epi8(15));
    const __m128i fromb=_mm_slli_epi16(C,3); // each byte's sign now comes from bit4
    __m128i result=_mm_blendv_epi8(_mm_shuffle_epi8(A,idx),_mm_shuffle_epi8(B,idx),fromb);
    const __m128i mc0=_mm_cmpeq_epi8(_mm_and_si128(C,_mm_set1_epi8((char)0xc0)),_mm_set1_epi8((char)0xc0));
    const __m128i me0=_mm_cmpeq_epi8(_mm_and_si128(C,_mm_set1_epi8((char)0xe0)),_mm_set1_epi8((char)0xe0));
    const __m128i special=_mm_blendv_epi8(mc0,_mm_set1_epi8((char)0x80),me0);
    result=_mm_blendv_epi8(result,special,C);
    u128 out;memcpy(&out,&result,16);return out;
}

static uint32_t rng=0x98182abc;
static uint32_t random_word(void){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
static unsigned checks;
static void compare(u128 a,u128 b,u128 c)
{
    u128 expected=spu_shufb_ref(a,b,c),legacy=spu_shufb(a,b,c),actual=host_order_shufb(a,b,c);
    if(memcmp(&expected,&actual,16)||memcmp(&expected,&legacy,16)){
        fprintf(stderr,"SHUFB mismatch at check %u\n",checks);exit(2);
    }
    ++checks;
}
int main(void)
{
    u128 a,b,c;
    for(unsigned i=0;i<16;++i){a._u8[i]=(uint8_t)(i*13+7);b._u8[i]=(uint8_t)(i*17+91);}
    for(unsigned selector=0;selector<256;++selector){
        for(unsigned i=0;i<16;++i)c._u8[i]=(uint8_t)selector;
        compare(a,b,c);compare(a,a,c);compare(b,b,c);
        for(unsigned lane=0;lane<16;++lane){
            for(unsigned i=0;i<16;++i)c._u8[i]=(uint8_t)(i*7);
            c._u8[lane]=(uint8_t)selector;compare(a,b,c);
        }
    }
    for(unsigned n=0;n<2000000;++n){
        for(unsigned i=0;i<4;++i){a._u32[i]=random_word();b._u32[i]=random_word();c._u32[i]=random_word();}
        if(n%3==0)for(unsigned i=0;i<16;++i)c._u8[i]&=0x7f;
        if(n%3==1)for(unsigned i=0;i<16;++i)c._u8[i]|=0x80;
        compare(a,b,c);
    }
    printf("PASS: %u exact vectors, every selector/lane, mixed, ordinary and special controls\n",checks);
    return 0;
}
