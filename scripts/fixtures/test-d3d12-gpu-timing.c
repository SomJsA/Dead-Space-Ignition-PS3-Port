#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <initguid.h>
#include <d3d12.h>
#include <d3d12sdklayers.h>
#include <stdlib.h>
#include "rsx_d3d12_gpu_timing.h"
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); return 1; } } while(0)
#define OK(x) CHECK(SUCCEEDED(x))
static double now(void) { LARGE_INTEGER c,f; QueryPerformanceCounter(&c); QueryPerformanceFrequency(&f); return (double)c.QuadPart/(double)f.QuadPart; }
int main(void)
{
    rsx_gpu_timing disabled, timer;
    CHECK(!rsx_gpu_timing_init(&disabled,NULL,NULL,0));
    CHECK(!disabled.heap && !disabled.readback && !rsx_gpu_timing_begin(&disabled,NULL));
    rsx_gpu_timing_release(&disabled,1);
    ID3D12Debug* debug=NULL;
    if (SUCCEEDED(D3D12GetDebugInterface(&IID_ID3D12Debug,(void**)&debug))) {
        debug->lpVtbl->EnableDebugLayer(debug); debug->lpVtbl->Release(debug);
    }
    const int debug_layer = debug != NULL;
    ID3D12Device* device=NULL; ID3D12CommandQueue* queue=NULL;
    ID3D12CommandAllocator* allocator=NULL; ID3D12GraphicsCommandList* list=NULL;
    ID3D12Fence* fence=NULL; ID3D12Resource *upload=NULL,*download=NULL;
    OK(D3D12CreateDevice(NULL,D3D_FEATURE_LEVEL_11_0,&IID_ID3D12Device,(void**)&device));
    D3D12_COMMAND_QUEUE_DESC q={0};q.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
    OK(device->lpVtbl->CreateCommandQueue(device,&q,&IID_ID3D12CommandQueue,(void**)&queue));
    OK(device->lpVtbl->CreateCommandAllocator(device,q.Type,&IID_ID3D12CommandAllocator,(void**)&allocator));
    OK(device->lpVtbl->CreateCommandList(device,0,q.Type,allocator,NULL,&IID_ID3D12GraphicsCommandList,(void**)&list));
    OK(device->lpVtbl->CreateFence(device,0,D3D12_FENCE_FLAG_NONE,&IID_ID3D12Fence,(void**)&fence));
    const unsigned bytes=512*1024;
    D3D12_RESOURCE_DESC d={0};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=bytes;
    d.Height=d.DepthOrArraySize=d.MipLevels=d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    D3D12_HEAP_PROPERTIES hp={0};hp.Type=D3D12_HEAP_TYPE_UPLOAD;
    OK(device->lpVtbl->CreateCommittedResource(device,&hp,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_GENERIC_READ,NULL,&IID_ID3D12Resource,(void**)&upload));
    hp.Type=D3D12_HEAP_TYPE_READBACK;
    OK(device->lpVtbl->CreateCommittedResource(device,&hp,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_COPY_DEST,NULL,&IID_ID3D12Resource,(void**)&download));
    void* mapped=NULL;D3D12_RANGE empty={0,0},range={0,bytes};
    OK(upload->lpVtbl->Map(upload,0,&empty,&mapped));memset(mapped,0x5a,bytes);upload->lpVtbl->Unmap(upload,0,&range);
    CHECK(rsx_gpu_timing_init(&timer,device,queue,1));
    CHECK(rsx_gpu_timing_begin(&timer,list));
    list->lpVtbl->CopyBufferRegion(list,download,0,upload,0,bytes);
    rsx_gpu_timing_end(&timer,list);
    CHECK(!rsx_gpu_timing_collect(&timer,0,now()));
    CHECK(!rsx_gpu_timing_begin(&timer,NULL) && timer.skipped==1);
    OK(list->lpVtbl->Close(list));
    ID3D12CommandList* lists[]={(ID3D12CommandList*)list};
    const double submitted=now();queue->lpVtbl->ExecuteCommandLists(queue,1,lists);
    rsx_gpu_timing_submitted(&timer,73,submitted);
    CHECK(!rsx_gpu_timing_collect(&timer,0,now()) && timer.collected==0 && timer.phase==3);
    HANDLE event=CreateEventW(NULL,FALSE,FALSE,NULL);CHECK(event);
    OK(queue->lpVtbl->Signal(queue,fence,1));
    OK(fence->lpVtbl->SetEventOnCompletion(fence,1,event));
    CHECK(WaitForSingleObject(event,5000)==WAIT_OBJECT_0 && fence->lpVtbl->GetCompletedValue(fence)>=1);
    CHECK(rsx_gpu_timing_collect(&timer,1,now()));
    CHECK(timer.collected==1 && timer.last_batch==73 && timer.frequency>0 && timer.last_ms>=0 && timer.invalid==0);
    CHECK(!rsx_gpu_timing_collect(&timer,1,now()) && timer.collected==1);
    OK(download->lpVtbl->Map(download,0,&range,&mapped));
    for(unsigned i=0;i<bytes;i++)CHECK(((unsigned char*)mapped)[i]==0x5a);
    download->lpVtbl->Unmap(download,0,&empty);
    ID3D12InfoQueue* info=NULL;unsigned errors=0;int info_queue=0;
    if(SUCCEEDED(device->lpVtbl->QueryInterface(device,&IID_ID3D12InfoQueue,(void**)&info))) {
        info_queue=1;
        for(UINT64 i=0;i<info->lpVtbl->GetNumStoredMessagesAllowedByRetrievalFilter(info);i++){
            SIZE_T n=0;info->lpVtbl->GetMessage(info,i,NULL,&n);D3D12_MESSAGE* m=malloc(n);
            if(m && SUCCEEDED(info->lpVtbl->GetMessage(info,i,m,&n)) && m->Severity<=D3D12_MESSAGE_SEVERITY_ERROR){++errors;fprintf(stderr,"D3D12 error: %s\n",m->pDescription);}
            free(m);
        }
        info->lpVtbl->Release(info);
    }
    CHECK(!errors);
    rsx_gpu_timing_log(&timer);
    printf("PASS actual_gpu_copy_bytes=%u gpu_ms=%.6f frequency=%llu default_off=1 unfinished_guard=1 debug_layer=%d info_queue=%d debug_errors=%u\n",bytes,timer.last_ms,(unsigned long long)timer.frequency,debug_layer,info_queue,errors);
    rsx_gpu_timing_release(&timer,1);CloseHandle(event);
    download->lpVtbl->Release(download);upload->lpVtbl->Release(upload);fence->lpVtbl->Release(fence);
    list->lpVtbl->Release(list);allocator->lpVtbl->Release(allocator);queue->lpVtbl->Release(queue);device->lpVtbl->Release(device);
    return 0;
}
