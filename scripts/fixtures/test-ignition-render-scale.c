#include "../../tools/ps3recomp/libs/video/ignition_render_scale.h"
#include <stdio.h>
#include <stdlib.h>
#define CHECK(c) do { if (!(c)) { fprintf(stderr,"FAIL line %d\n",__LINE__); return 1; } } while(0)
int main(void)
{
    const unsigned images[][2]={{1280,720},{1024,768},{640,360},{320,180},{160,90}};
    for(unsigned scale=1;scale<=3;scale++) {
        for(unsigned i=0;i<5;i++) {
            CHECK(ignition_surface_scale(images[i][0],images[i][1],scale)==scale);
            CHECK(images[i][0]*scale<=16384 && images[i][1]*scale<=16384);
        }
        CHECK(ignition_surface_scale(128,128,scale)==1);
        CHECK(ignition_surface_scale(64,64,scale)==1);
        CHECK(ignition_surface_scale(1024,4096,scale)==1);
        CHECK(ignition_surface_scale(2048,2048,scale)==1);
    }
    CHECK(1280*ignition_surface_scale(1280,720,3)==3840);
    CHECK(720*ignition_surface_scale(1280,720,3)==2160);
    puts("PASS image/depth scale policy and scratch/luminance preservation");return 0;
}
