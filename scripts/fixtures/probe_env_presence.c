#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int argc,char** argv)
{
    if(argc!=4)return 2;const char* value=getenv(argv[1]);int present=value!=NULL;
    printf("%s present=%d bytes=%zu\n",argv[1],present,value?strlen(value):0);
    return present!=atoi(argv[2])||(present&&strcmp(value,argv[3]));
}
