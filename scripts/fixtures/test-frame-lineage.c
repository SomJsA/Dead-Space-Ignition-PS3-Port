/* Real observer implementation, independently exercised without D3D12/game. */
#include "rsx_frame_lineage_trace.inc"
static DWORD WINAPI worker(void* unused)
{
    (void)unused;
    for(unsigned i=0;i<128;i++){
        rsx_frame_lineage_take(i,0);
        uint64_t call=rsx_frame_lineage_call_begin(RSX_LINEAGE_GUEST_CALL);
        uint64_t batch=rsx_frame_lineage_batch_begin(RSX_LINEAGE_FLIP,3,1);
        uint64_t q=rsx_frame_lineage_present_begin();
        rsx_frame_lineage_present_end(q,0,0,512);
        rsx_frame_lineage_batch_end(batch);rsx_frame_lineage_call_end(call);
    }
    return 0;
}
int main(int argc,char** argv)
{
    if(argc==2 && strcmp(argv[1],"--cap")==0){
        for(unsigned i=0;i<1000000;i++)rsx_frame_lineage_event(RSX_LINEAGE_CLOCK,i,i,0,0);
        rsx_frame_lineage_flush();return 0;
    }
    rsx_frame_lineage_event(RSX_LINEAGE_REQUEST,0,1,1,0);
    rsx_frame_lineage_event(RSX_LINEAGE_TITLE_CLOCK_READ,((uint64_t)7<<32)|0x12ECC,0x40c10,0x18000,12345);
    rsx_frame_lineage_event(RSX_LINEAGE_TITLE_CLOCK_CONTEXT,((uint64_t)7<<32)|0x12ECC,0x18000,0,15);
    rsx_frame_lineage_event(RSX_LINEAGE_TITLE_FLIP_WAIT,((uint64_t)7<<32)|0x14134,0x18000,0x19000,30);
    uint64_t call=rsx_frame_lineage_call_begin(RSX_LINEAGE_BOOT_CALL);
    rsx_frame_lineage_call_end(call); /* Backend skips; calls != presents. */
    rsx_frame_lineage_take(7,0);
    call=rsx_frame_lineage_call_begin(RSX_LINEAGE_GUEST_CALL);
    uint64_t batch=rsx_frame_lineage_batch_begin(RSX_LINEAGE_SYNC,20,0);
    rsx_frame_lineage_batch_end(batch); /* Offscreen only. */
    batch=rsx_frame_lineage_batch_begin(RSX_LINEAGE_CLEAR,0,1);
    uint64_t q=rsx_frame_lineage_present_begin();
    rsx_frame_lineage_present_end(q,0,1,0); /* Empty batch still presents. */
    q=rsx_frame_lineage_present_begin();rsx_frame_lineage_present_end(q,0,1,0);
    q=rsx_frame_lineage_present_begin();rsx_frame_lineage_present_end(q,0x887a0005u,1,0); /* Failure != frame. */
    uint64_t nested=rsx_frame_lineage_batch_begin(RSX_LINEAGE_SUBMIT,1,0);
    rsx_frame_lineage_batch_end(nested);rsx_frame_lineage_batch_end(batch);
    uint64_t nested_call=rsx_frame_lineage_call_begin(RSX_LINEAGE_GUEST_CALL); /* Unknown take, not invented. */
    rsx_frame_lineage_call_end(nested_call);rsx_frame_lineage_call_end(call);
    HANDLE a=CreateThread(NULL,0,worker,NULL,0,NULL),b=CreateThread(NULL,0,worker,NULL,0,NULL);
    if(!a||!b)return 2;
    WaitForSingleObject(a,INFINITE);WaitForSingleObject(b,INFINITE);CloseHandle(a);CloseHandle(b);
    /* Out-of-scope Present is explicitly classified, never assigned a guessed ID. */
    q=rsx_frame_lineage_present_begin();rsx_frame_lineage_present_end(q,0,0,0);
    rsx_frame_lineage_flush();
    puts("{\"observer_fixture_completed\":true}");return 0;
}
