/* Experimental closed-leaf use only. Entry must establish the existing RZ
 * scope and exclude diagnostic callbacks. Keep the original repair routines. */
#ifndef DSIGN_GEOMETRY_LEAF_RZ_KNOWN_ACTIVE_H
#define DSIGN_GEOMETRY_LEAF_RZ_KNOWN_ACTIVE_H
#include "spu_helpers.h"
#ifndef SPU_X86_FLOAT_RZ_AVAILABLE
#error "Known-active helpers require the existing AVX2/FMA RZ implementation"
#endif
SPU__X8_INLINE u128 dsign_leaf_rz_fa(u128 a, u128 b) { return spu__x8_rz_fa(a,b,0); }
SPU__X8_INLINE u128 dsign_leaf_rz_fs(u128 a, u128 b) { return spu__x8_rz_fa(a,b,0x80000000u); }
SPU__X8_INLINE u128 dsign_leaf_rz_fm(u128 a, u128 b) { return spu__x8_rz_fm(a,b); }
SPU__X8_INLINE u128 dsign_leaf_rz_fma(u128 a, u128 b, u128 c) { return spu__x8_rz_fma(a,b,c,0,0); }
SPU__X8_INLINE u128 dsign_leaf_rz_fms(u128 a, u128 b, u128 c) { return spu__x8_rz_fma(a,b,c,0,0x80000000u); }
SPU__X8_INLINE u128 dsign_leaf_rz_fnms(u128 a, u128 b, u128 c) { return spu__x8_rz_fma(a,b,c,0x80000000u,0); }
#endif
