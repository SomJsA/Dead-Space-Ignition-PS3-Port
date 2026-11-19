#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rsx_vertex_packet_capture.h"
u8* vm_base;
static u32 calls;
static int drift;
u32 cellGcmResolveLocated(int local,u32 offset) {
    ++calls;
    if(drift && calls==2) {
        /* Deliberate guest write between the snapshot and CPU reference. */
        vm_base[32768]=0x40;vm_base[32769]=0;vm_base[32770]=0;vm_base[32771]=0;
    }
    return (local?0:32768)+offset;
}
u32 cellGcmResolveOffset(u32 offset) {return cellGcmResolveLocated(0,offset);}
static int trigger(const char* root) {
    char path[1200];snprintf(path,sizeof path,"%s.trigger",root);
    HANDLE h=CreateFileA(path,GENERIC_WRITE,0,NULL,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,NULL);
    if(h==INVALID_HANDLE_VALUE)return 0;CloseHandle(h);return 1;
}
int main(int argc,char**argv) {
    if(argc!=3)return 2;
    const int sixteen=!strcmp(argv[2],"index16");
    drift=!strcmp(argv[2],"drift");
    if(!sixteen && !drift && strcmp(argv[2],"index32") && strcmp(argv[2],"existing"))return 2;
    if(_putenv_s("RSX_VERTEX_PACKET_CAPTURE_DIR",argv[1]) ||
       _putenv_s("RSX_VERTEX_PACKET_CAPTURE_LIMIT","1") || _putenv_s("VP_NOFREQ",""))return 3;
    if(!trigger(argv[1]))return 4;
    vm_base=(u8*)calloc(1,65536);rsx_state* state=(rsx_state*)calloc(1,sizeof *state);
    if(!vm_base || !state)return 5;
    for(u32 v=0;v<128;++v)for(u32 c=0;c<4;++c) {
        u8* p=vm_base+32768+v*16+c*4;p[0]=0x3f;p[1]=0x80;
    }
    state->vertex_attribs[0].enabled=1;state->vertex_attribs[0].type=2;
    state->vertex_attribs[0].size=4;state->vertex_attribs[0].stride=16;
    state->vertex_attribs[0].frequency=1;state->vertex_attribs[0].offset=0x80000000u;
    state->begin_epoch=0x1234;
    for(u32 a=0;a<16;++a)state->vertex_data4f[a][3]=1.0f;
    u8 indices[129*4];memset(indices,0,sizeof indices);
    /* first=1 proves the original big-endian index slice is respected. */
    for(u32 v=0;v<128;++v)indices[(v+1)*(sixteen?2:4)+(sixteen?1:3)]=(u8)v;
    rsx_vertex_packet_capture_indexed(state,0xffff,indices,1,128,sixteen,3840,2160);
    /* A completed bounded capture must ignore further calls. */
    rsx_vertex_packet_capture_indexed(state,0xffff,indices,1,128,sixteen,3840,2160);
    printf("{\"mode\":\"%s\",\"resolver_calls\":%u}\n",argv[2],calls);
    free(state);free(vm_base);return 0;
}
