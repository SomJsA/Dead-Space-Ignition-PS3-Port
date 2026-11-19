/* Actual SDK FIFO oracle followed by the existing kick API's event semantics.
 * No latency threshold: machine scheduling is explicitly not an A/B oracle. */
#include <windows.h>
#define main existing_gcm_oracle
#include "test-gcm-flip-stream-windows.c"
#undef main
static int kick_checks;
static void kick_check(int ok,const char* why)
{
    printf("[KICK_%s] %s\n",ok?"PASS":"FAIL",why);
    kick_checks++;fails+=!ok;
}
static HANDLE entered;
static DWORD WINAPI waiter(void* arg)
{
    (void)arg;SetEvent(entered);cellGcm_fifo_kick_wait(200);return 0;
}
int main(void)
{
    if(existing_gcm_oracle())return 1;
    const int enabled=!(getenv("GCM_FIFO_KICK") && *getenv("GCM_FIFO_KICK")=='0');
    HANDLE event=(HANDLE)cellGcm_fifo_kick_event();
    kick_check(event!=NULL,"actual kick event exists");
    u32 before[]={s_flip_status,s_flip_req_seq,s_flip_tick_seq,s_fifo_getoff,s_flip_request_count,
                  s_fifo_flips_queued,s_fifo_flips_reached,s_fifo_flips_completed};
    ResetEvent(event);
    kick_check(WaitForSingleObject(event,0)==WAIT_TIMEOUT,"event initially unsignalled");
    SetEvent(event);cellGcm_fifo_kick_wait(0);
    kick_check(WaitForSingleObject(event,0)==(enabled?WAIT_TIMEOUT:WAIT_OBJECT_0),
               "enabled API consumes signal; disabled Sleep fallback leaves it for observer");
    kick_check(WaitForSingleObject(event,0)==WAIT_TIMEOUT,"auto-reset consumes at most once");
    cellGcm_fifo_kick_wait(0);
    kick_check(WaitForSingleObject(event,0)==WAIT_TIMEOUT,"unsignalled zero-timeout wait returns");
    entered=CreateEventA(NULL,TRUE,FALSE,NULL);
    HANDLE thread=CreateThread(NULL,0,waiter,NULL,0,NULL);
    kick_check(thread && entered && WaitForSingleObject(entered,5000)==WAIT_OBJECT_0,"worker reached actual wait API");
    SetEvent(event);
    kick_check(WaitForSingleObject(thread,5000)==WAIT_OBJECT_0,"worker wait finishes after signal or bounded fallback");
    kick_check(WaitForSingleObject(event,0)==(enabled?WAIT_TIMEOUT:WAIT_OBJECT_0),"worker signal ownership matches configured mode");
    CloseHandle(thread);CloseHandle(entered);
    u32 after[]={s_flip_status,s_flip_req_seq,s_flip_tick_seq,s_fifo_getoff,s_flip_request_count,
                 s_fifo_flips_queued,s_fifo_flips_reached,s_fifo_flips_completed};
    kick_check(memcmp(before,after,sizeof before)==0,"wait changes no FIFO/flip counters or status");
    printf("[kick-oracle] {\"enabled\":%s,\"checks\":%d,\"failed\":%d,\"performance_validated\":false}\n",
           enabled?"true":"false",kick_checks,fails);
    return fails?1:0;
}
