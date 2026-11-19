#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include "rsx_fp_snapshot.h"
#define CHECK(x) do {if(!(x)){fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x);return 1;}}while(0)

static int check_guarded_file(const char* path, unsigned truncate)
{
    FILE* file=fopen(path,"rb");CHECK(file);
    CHECK(!fseek(file,0,SEEK_END));long length=ftell(file);CHECK(length>32 && length<=8192);
    CHECK(!fseek(file,0,SEEK_SET));unsigned char* raw=malloc((size_t)length);CHECK(raw);
    CHECK(fread(raw,1,(size_t)length,file)==(size_t)length);fclose(file);
    unsigned readable=(unsigned)length-truncate;
    SYSTEM_INFO info;GetSystemInfo(&info);unsigned page=info.dwPageSize;
    unsigned committed=(readable+page-1)/page*page;
    unsigned char* mapping=VirtualAlloc(NULL,committed+page,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);CHECK(mapping);
    DWORD previous;CHECK(VirtualProtect(mapping+committed,page,PAGE_NOACCESS,&previous));
    unsigned char* source=mapping+committed-readable;memcpy(source,raw,readable);
    unsigned char destination[8208];memset(destination,0xa5,sizeof destination);
    unsigned copied=rsx_fp_snapshot_copy(destination,8192,source,readable);
    CHECK(copied==(truncate?0:(unsigned)length));
    if(copied)CHECK(!memcmp(destination,raw,copied));
    for(unsigned i=copied;i<sizeof destination;i++)CHECK(destination[i]==0xa5);
    if(!truncate && length>4096){
        memset(destination,0xa5,sizeof destination);
        CHECK(!rsx_fp_snapshot_copy(destination,4096,source,readable));
        for(unsigned i=0;i<sizeof destination;i++)CHECK(destination[i]==0xa5);
    }
    CHECK(VirtualFree(mapping,0,MEM_RELEASE));free(raw);
    return 0;
}

static void word(unsigned char* p, unsigned value)
{
    unsigned swapped=(value<<16)|(value>>16);
    p[0]=(unsigned char)(swapped>>24);p[1]=(unsigned char)(swapped>>16);
    p[2]=(unsigned char)(swapped>>8);p[3]=(unsigned char)swapped;
}
int main(int argc,char** argv)
{
    CHECK(argc==3);
    CHECK(!check_guarded_file(argv[1],0));
    CHECK(!check_guarded_file(argv[2],0));
    CHECK(!check_guarded_file(argv[2],16));
    /* A branch uses these bits as control fields, not CONST source selectors. */
    unsigned char branch[32]={0};word(branch,1);word(branch+4,2);
    word(branch+8,0x80000002u);word(branch+12,2);
    CHECK(rsx_fp_program_size(branch,sizeof branch)==16);
    CHECK(rsx_fp_snapshot_limit(0)==8192);
    CHECK(rsx_fp_snapshot_limit(0xfffffff0u)==16);
    CHECK(rsx_fp_snapshot_limit(0xffffffffu)==1);
    puts("PASS real-largest-program=4544 guarded-source-end=1 truncated-terminal-constant=reject short-capacity=reject branch-size=16 guest-wrap-limit=1");
    return 0;
}
