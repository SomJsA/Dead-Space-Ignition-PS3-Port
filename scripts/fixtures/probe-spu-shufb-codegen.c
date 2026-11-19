#include "spu_helpers.h"
__declspec(noinline) void shufb_probe(u128* output,const u128* a,const u128* b,const u128* c)
{
    *output=spu_shufb(*a,*b,*c);
}
