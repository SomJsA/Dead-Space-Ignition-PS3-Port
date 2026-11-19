#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <dxgi1_4.h>
#include <stdlib.h>
#include "rsx_d3d12_present_diagnostics.h"

static unsigned count_calls, stats_calls, present_calls, checks;
static HRESULT count_result = S_OK, stats_result = S_OK;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); return 1; } } while(0)
static HRESULT STDMETHODCALLTYPE fake_count(IDXGISwapChain3* chain, UINT* count)
{
    (void)chain; ++count_calls; *count = 1234; return count_result;
}
static HRESULT STDMETHODCALLTYPE fake_stats(IDXGISwapChain3* chain, DXGI_FRAME_STATISTICS* stats)
{
    (void)chain; ++stats_calls;
    /* Write recognizable garbage on failure as well: failed outputs must not
     * accidentally be interpreted as an actual presentation observation. */
    stats->PresentCount = 1200; stats->PresentRefreshCount = 2000;
    stats->SyncRefreshCount = 2100; stats->SyncQPCTime.QuadPart = 123456789;
    return stats_result;
}
static HRESULT STDMETHODCALLTYPE forbidden_present(IDXGISwapChain3* chain, UINT sync, UINT flags)
{
    (void)chain; (void)sync; (void)flags; ++present_calls; return E_FAIL;
}
int main(int argc, char** argv)
{
    IDXGISwapChain3Vtbl table;
    memset(&table, 0, sizeof(table));
    table.GetLastPresentCount = fake_count;
    table.GetFrameStatistics = fake_stats;
    table.Present = forbidden_present;
    IDXGISwapChain3 chain = { &table };
    rsx_present_diagnostics disabled, state;
    rsx_present_diagnostics_init(&disabled, 0);
    CHECK(!rsx_present_diagnostics_record(&disabled, NULL, NULL, S_OK, 0, 0, 0, 0, 0, NULL));
    CHECK(!disabled.calls && !count_calls && !stats_calls && !present_calls);
    rsx_present_diagnostics_init(&state, 1);
    CHECK(state.enabled && state.frequency.QuadPart > 0);
    FILE* log = tmpfile(); CHECK(log != NULL);
    CHECK(rsx_present_diagnostics_record(&state, &chain, NULL, S_OK, 0, DXGI_PRESENT_ALLOW_TEARING,
                                        1, 100.0, 100.001, log));
    CHECK(state.calls == 1 && state.ok == 1 && state.queries == 1);
    CHECK(count_calls == 1 && stats_calls == 1);
    for (unsigned i = 1; i <= 40; ++i)
        CHECK(!rsx_present_diagnostics_record(&state, &chain, NULL, S_OK, 0, 0,
                                             1+i, 100.0+i*.016, 100.001+i*.016, log));
    CHECK(state.calls == 41 && state.ok == 41 && state.queries == 1);
    CHECK(rsx_present_diagnostics_record(&state, &chain, NULL, DXGI_STATUS_OCCLUDED, 0, 0,
                                        42, 100.66, 100.661, log));
    CHECK(!rsx_present_diagnostics_record(&state, &chain, NULL, DXGI_STATUS_OCCLUDED, 0, 0,
                                         43, 100.68, 100.681, log));
    CHECK(state.occluded == 2 && state.queries == 2);
    CHECK(rsx_present_diagnostics_record(&state, &chain, NULL, DXGI_ERROR_DEVICE_REMOVED, 0, 0,
                                        44, 100.70, 100.701, log));
    CHECK(state.failed == 1);
    CHECK(rsx_present_diagnostics_record(&state, &chain, NULL, DXGI_STATUS_MODE_CHANGED, 0, 0,
                                        45, 100.72, 100.721, log));
    CHECK(state.other_success == 1);
    CHECK(rsx_present_diagnostics_record(&state, &chain, NULL, S_OK, 1, 0,
                                        46, 100.74, 100.94, log));
    CHECK(state.max_seconds > .199 && state.max_seconds < .201);
    CHECK(rsx_present_diagnostics_record(&state, &chain, NULL, S_OK, 1, 0,
                                        47, 101.01, 101.011, log));
    CHECK(state.queries == 6 && state.calls == 47);
    count_result = DXGI_ERROR_INVALID_CALL;
    stats_result = DXGI_ERROR_FRAME_STATISTICS_DISJOINT;
    CHECK(rsx_present_diagnostics_record(&state, &chain, NULL, S_OK, 1, 0,
                                        9999, 101.1, 101.101, log));
    fflush(log); CHECK(!fseek(log, 0, SEEK_END));
    long length = ftell(log); CHECK(length > 0 && length < 65536);
    rewind(log); char* text = calloc(1, (size_t)length+1); CHECK(text);
    CHECK(fread(text, 1, (size_t)length, log) == (size_t)length);
    CHECK(strstr(text, "stats_valid=1 stats_present=1200 stats_present_refresh=2000 stats_sync_refresh=2100 stats_sync_qpc=123456789"));
    const char* failed = strstr(text, "batch=9999 "); CHECK(failed);
    CHECK(strstr(failed, "last_count_valid=0 last_count=0"));
    CHECK(strstr(failed, "stats_valid=0 stats_present=0 stats_present_refresh=0 stats_sync_refresh=0 stats_sync_qpc=0"));
    if (argc == 2) {
        FILE* evidence = fopen(argv[1], "wb"); CHECK(evidence);
        CHECK(fwrite(text, 1, (size_t)length, evidence) == (size_t)length);
        CHECK(!fclose(evidence));
    }
    free(text); fclose(log);
    CHECK(state.calls == state.ok+state.occluded+state.other_success+state.failed);
    CHECK(count_calls == state.queries && stats_calls == state.queries && !present_calls);
    CHECK(!state.invalid_time && state.query_seconds >= 0);

    rsx_present_diagnostics returns, invalid;
    rsx_present_diagnostics_init(&invalid, 3);
    CHECK(!invalid.enabled);
    CHECK(!rsx_present_diagnostics_record(&invalid, &chain, NULL, S_OK, 0, 0, 0, 0, 0, NULL));
    const unsigned saved_count = count_calls, saved_stats = stats_calls;
    rsx_present_diagnostics_init(&returns, 2);
    CHECK(returns.enabled == 2 && returns.frequency.QuadPart > 0);
    log = tmpfile(); CHECK(log);
    CHECK(rsx_present_diagnostics_record(&returns, &chain, NULL, S_OK, 0, DXGI_PRESENT_ALLOW_TEARING,
                                        1, 200.0, 200.001, log));
    CHECK(!rsx_present_diagnostics_record(&returns, &chain, NULL, S_OK, 0, 0,
                                         2, 200.016, 200.017, log));
    CHECK(rsx_present_diagnostics_record(&returns, &chain, NULL, S_OK, 0, 0,
                                        3, 200.033, 200.233, log));
    CHECK(rsx_present_diagnostics_record(&returns, &chain, NULL, DXGI_STATUS_OCCLUDED, 0, 0,
                                        4, 200.25, 200.251, log));
    CHECK(rsx_present_diagnostics_record(&returns, &chain, NULL, DXGI_STATUS_MODE_CHANGED, 0, 0,
                                        5, 200.266, 200.267, log));
    CHECK(rsx_present_diagnostics_record(&returns, &chain, NULL, DXGI_ERROR_DEVICE_REMOVED, 0, 0,
                                        6, 200.282, 200.283, log));
    CHECK(rsx_present_diagnostics_record(&returns, &chain, NULL, S_OK, 0, 0,
                                        7, 201.0, 201.001, log));
    CHECK(count_calls == saved_count && stats_calls == saved_stats && !present_calls);
    CHECK(returns.calls == 7 && returns.ok == 4 && returns.occluded == 1 && returns.other_success == 1 && returns.failed == 1);
    CHECK(!returns.queries && returns.query_seconds == 0 && !returns.invalid_time);
    CHECK(returns.max_seconds > .199 && returns.max_seconds < .201);
    fflush(log); CHECK(!fseek(log, 0, SEEK_END));
    length = ftell(log); CHECK(length > 0 && length < 65536);
    rewind(log); text = calloc(1, (size_t)length+1); CHECK(text);
    CHECK(fread(text, 1, (size_t)length, log) == (size_t)length);
    CHECK(strstr(text, "mode=2 stats_queried=0"));
    CHECK(strstr(text, "last_count_hr=80004001 last_count_valid=0 last_count=0"));
    CHECK(strstr(text, "stats_hr=80004001 stats_valid=0 stats_present=0 stats_present_refresh=0 stats_sync_refresh=0 stats_sync_qpc=0"));
    if (argc == 2) {
        char path[32768];
        CHECK(snprintf(path, sizeof path, "%s.return-only.log", argv[1]) < (int)sizeof path);
        FILE* evidence = fopen(path, "wb"); CHECK(evidence);
        CHECK(fwrite(text, 1, (size_t)length, evidence) == (size_t)length);
        CHECK(!fclose(evidence));
    }
    free(text); fclose(log);
    printf("PASS checks=%u default_off=1 getter_pairs=%u present_calls_from_helper=%u status_partition=1 failed_outputs_invalid=1 return_only_getters=0\n",
           checks, count_calls, present_calls);
    return 0;
}
