#include <intrin.h>
#include <stdio.h>
int main(void)
{
    int r[4];__cpuid(r,0);int highest=r[0];
    __cpuidex(r,1,0);unsigned c=(unsigned)r[2];
    int sse41=(c>>19)&1,fma=(c>>12)&1,avx=(c>>28)&1,osxsave=(c>>27)&1;
    unsigned __int64 xcr0=0;
    if(osxsave)xcr0=_xgetbv(0);
    int avx2=0;if(highest>=7){__cpuidex(r,7,0);avx2=((unsigned)r[1]>>5)&1;}
    int okay=sse41&&fma&&avx&&osxsave&&avx2&&((xcr0&6)==6);
    printf("SSE4.1=%d AVX=%d AVX2=%d FMA=%d OS_XMM_YMM=%d\n",sse41,avx,avx2,fma,(xcr0&6)==6);
    if(!okay)fprintf(stderr,"This playtest requires an AVX2/FMA CPU and OS AVX support.\n");
    return okay?0:1;
}
