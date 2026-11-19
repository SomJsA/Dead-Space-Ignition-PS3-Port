#include "../../tools/ps3recomp/libs/audio/audio_source_marks.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
#define CHECK(c) do{if(!(c)){fprintf(stderr,"FAIL line %d\n",__LINE__);return 1;}}while(0)
int main(void)
{
    float guarded[256*8+2];
    for(unsigned channels=2;channels<=8;channels+=6) {
        memset(guarded,0,sizeof(guarded));guarded[0]=17;guarded[256*channels+1]=19;
        audio_source_mark(guarded+1,channels);
        CHECK(audio_source_markers_untouched(guarded+1,channels));
        CHECK(guarded[0]==17 && guarded[256*channels+1]==19);
        unsigned marks=0;
        for(unsigned i=0;i<256*channels;i++) {
            const uint8_t* p=(const uint8_t*)&guarded[i+1];
            uint32_t bits=((uint32_t)p[0]<<24)|((uint32_t)p[1]<<16)|((uint32_t)p[2]<<8)|p[3];
            float value;memcpy(&value,&bits,4);CHECK(value==0 && isfinite(value));
            if(bits) {CHECK(bits==0x80000000 && i%channels==1);marks++;}
        }
        CHECK(marks==5);
        memset(&guarded[2],0,4);CHECK(!audio_source_markers_untouched(guarded+1,channels));
        audio_source_mark(guarded+1,channels);memset(guarded+1,0,256*channels*4);
        CHECK(!audio_source_markers_untouched(guarded+1,channels));
    }
    puts("PASS BE numeric-zero marks, channel stride, guards and silent-producer detection");return 0;
}
