/* Exercise the actual runner/channel/MFC/coherency code, with allocator fault
 * injection confined to this test translation unit. The old stack fixture is
 * retained. Cross-build files omit only physical LS storage/pointer identity. */
#define main old_stack_fixture_main
#include "../../tools/ps3recomp/runtime/spu/tests/test_spurs_job_stack.c"
#undef main
#include <stddef.h>
#include <assert.h>

static unsigned alloc_calls, discard_calls, fail_first, fail_last;
static void* fixture_alloc(void* address, SIZE_T bytes, DWORD type, DWORD protect)
{
    ++alloc_calls;
    if (alloc_calls >= fail_first && alloc_calls <= fail_last) return NULL;
    return VirtualAlloc(address, bytes, type, protect);
}
static DWORD fixture_discard(void* address, SIZE_T bytes)
{
    ++discard_calls;
    return DiscardVirtualMemory(address, bytes);
}
#define VirtualAlloc fixture_alloc
#define DiscardVirtualMemory fixture_discard
#include "../../tools/ps3recomp/runtime/spu/spurs_job.c"
#undef VirtualAlloc
#undef DiscardVirtualMemory

static FILE* state_file;
static unsigned generation;
static uint8_t previous_ls[SPU_LS_SIZE];
static int have_previous;
static void nested_preservation_entry(spu_context* ctx)
{
    spu_context* before = (spu_context*)malloc(sizeof(*ctx));
    uint8_t* ls_before = (uint8_t*)malloc(SPU_LS_SIZE);
    assert(before && ls_before);
    ctx->ls[0x3500] = 0xEF;
    memcpy(before, ctx, sizeof(*ctx)); memcpy(ls_before, ctx->ls, SPU_LS_SIZE);
    assert(!spu_run_spurs_job(nested_leaf_entry, 7, JOB_EA, 256));
    assert(!memcmp(before, ctx, sizeof(*ctx)));
    assert(!memcmp(ls_before, ctx->ls, SPU_LS_SIZE));
    free(before); free(ls_before);
}
static void record_state(const spu_context* ctx)
{
    assert(fwrite(ctx, 1, offsetof(spu_context, ls_store), state_file) == offsetof(spu_context, ls_store));
    const size_t suffix = offsetof(spu_context, ls) + sizeof(ctx->ls);
    assert(fwrite((const uint8_t*)ctx + suffix, 1, sizeof(*ctx) - suffix, state_file) == sizeof(*ctx) - suffix);
    assert(fwrite(ctx->ls, 1, SPU_LS_SIZE, state_file) == SPU_LS_SIZE);
}
static void oracle_entry(spu_context* ctx)
{
    if (have_previous) {
        const uint8_t* old = spurs_job_ls_for_handle(JOB_EA);
        assert(old && !memcmp(old, previous_ls, SPU_LS_SIZE));
    }
    record_state(ctx);
    mfc_engine expected;
    mfc_engine_init(&expected);
    mfc_engine* actual = mfc_for(ctx);
    assert(!memcmp(&expected, actual, sizeof expected));
    /* Leave a private engine dirty; release must remove it before reuse. */
    memset(actual, 0x5A, sizeof(*actual));
    for (unsigned r = 0; r < 128; ++r)
        for (unsigned lane = 0; lane < 4; ++lane)
            ctx->gpr[r]._u32[lane] = generation * 0x10203u + r * 17u + lane;
    for (unsigned i = 0; i < SPU_LS_SIZE; ++i)
        ctx->ls[i] = (uint8_t)(i * 31u + (i >> 9) + generation);
    ctx->resv_ea = CACHE_EA; ctx->resv_valid = 1;
    spu_coh_reserve(ctx, CACHE_EA);
    assert(ctx->coh_listed);
    ctx->dcache_id = generation + 1;
    ctx->dcache_residency = generation + 2;
    ctx->mfc_tag_mask = generation ^ 0xABCDu;
    ctx->list_stall_mask = 0x81234567u;
    ctx->list_stall_remaining[31] = generation + 40;
    ctx->event_status = generation ^ 0x1234u;
    ctx->resident_code[3].source_ea = generation + 60;
    spu_channel_write(&ctx->ch_out_mbox, 0xAB000000u | generation);
    spu_channel_write(&ctx->ch_out_intr_mbox, 0xCD000000u | generation);
    record_state(ctx);
}

#if defined(SPURS_JOB_CONTEXT_REUSE) && SPURS_JOB_CONTEXT_REUSE
static void reset_pool(void)
{
    assert(!s_job_reuse_busy && !s_job_reuse_ctx_busy && !s_mfc_slots);
    s_job_ls_valid = 0; s_job_ls_view = s_job_ls;
    for (int i = 0; i < SPURS_JOB_REUSE_LS_COUNT; ++i) {
        if (s_job_reuse_ls[i]) assert(VirtualFree(s_job_reuse_ls[i], 0, MEM_RELEASE));
        s_job_reuse_ls[i] = NULL;
    }
    if (s_job_reuse_ctx) assert(VirtualFree(s_job_reuse_ctx, 0, MEM_RELEASE));
    s_job_reuse_ctx = NULL; s_job_reuse_active = -1;
    alloc_calls = 0; fail_first = fail_last = 0;
}
static void check_fallbacks(void)
{
    /* LS allocation fail, context allocation fail, and fallback OOM. A later
     * successful job proves busy ownership was relinquished on each path. */
    for (unsigned fault = 1; fault <= 3; ++fault) {
        reset_pool(); build_job(0x100, 0);
        fail_first = fault == 2 ? 2 : 1;
        fail_last = fault == 3 ? 2 : fail_first;
        g_nested_inner_ran = 0;
        int rc = spu_run_spurs_job(nested_leaf_entry, 7, JOB_EA, 256);
        assert(rc == (fault == 3 ? -1 : 0));
        assert(g_nested_inner_ran == (fault != 3));
        assert(!s_job_reuse_busy && !s_job_reuse_ctx_busy);
        fail_first = fail_last = 0;
        assert(!spu_run_spurs_job(nested_leaf_entry, 7, JOB_EA, 256));
        assert(!s_job_reuse_busy && !s_job_reuse_ctx_busy);
    }
    /* Context busy without LS busy: acquired LS must be released on fallback. */
    s_job_reuse_ctx_busy = 1;
    assert(!spu_run_spurs_job(nested_leaf_entry, 7, JOB_EA, 256));
    assert(!s_job_reuse_busy && s_job_reuse_ctx_busy);
    s_job_reuse_ctx_busy = 0;
    reset_pool();
}
static HANDLE ready[2], release_job[2];
static spu_context* worker_ctx[2];
static uint8_t* worker_ls[2];
SPURS_JOB_TLS static unsigned worker_index;
static void worker_entry(spu_context* ctx)
{
    const unsigned i = worker_index;
    worker_ctx[i] = ctx; worker_ls[i] = ctx->ls;
    ctx->ls[0x3500] = (uint8_t)(0xA0 + i);
    SetEvent(ready[i]);
    assert(WaitForSingleObject(release_job[i], 10000) == WAIT_OBJECT_0);
    assert(ctx->ls[0x3500] == 0xA0 + i);
    spu_channel_write(&ctx->ch_out_mbox, 0x8800 + i);
}
static DWORD WINAPI worker(void* value)
{
    worker_index = (unsigned)(uintptr_t)value;
    spurs_job_set_spu_num(worker_index);
    assert(!spu_run_spurs_job(worker_entry, 7, JOB_EA, 256));
    assert(g_spurs_job_mbox == 0x8800 + worker_index);
    assert(g_spurs_job_mbox_valid);
    /* Keep each TLS pool alive until the parent has examined its published LS. */
    return 0;
}
static void check_worker_isolation(void)
{
    build_job(0x100, 0);
    HANDLE threads[2];
    for (unsigned i = 0; i < 2; ++i) {
        ready[i] = CreateEventA(NULL, TRUE, FALSE, NULL);
        release_job[i] = CreateEventA(NULL, TRUE, FALSE, NULL);
        assert(ready[i] && release_job[i]);
        threads[i] = CreateThread(NULL, 0, worker, (void*)(uintptr_t)i, 0, NULL);
        assert(threads[i]);
    }
    assert(WaitForMultipleObjects(2, ready, TRUE, 10000) == WAIT_OBJECT_0);
    assert(worker_ctx[0] != worker_ctx[1] && worker_ls[0] != worker_ls[1]);
    /* Both jobs are live together. Finish serially to respect the legacy
     * global latest-snapshot contract; this is no concurrent-reader proof. */
    for (unsigned i = 0; i < 2; ++i) {
        SetEvent(release_job[i]);
        assert(WaitForSingleObject(threads[i], 10000) == WAIT_OBJECT_0);
        DWORD code; assert(GetExitCodeThread(threads[i], &code) && !code);
        assert(spurs_job_ls_for_handle(JOB_EA)[0x3500] == 0xA0 + i);
        CloseHandle(threads[i]); CloseHandle(ready[i]); CloseHandle(release_job[i]);
    }
}
#endif

int main(int argc, char** argv)
{
    assert(argc == 2);
    assert(!old_stack_fixture_main());
    state_file = fopen(argv[1], "wb"); assert(state_file);
    have_previous = 0;
    for (generation = 0; generation < 64; ++generation) {
        build_job((uint16_t)(0x80 + generation), (uint16_t)(generation & 0x3F));
        assert(!spu_run_spurs_job(oracle_entry, 7, JOB_EA, 256));
        assert(!s_mfc_slots);
        assert(g_spurs_job_mbox == (0xAB000000u | generation));
        assert(g_spurs_job_mbox_intr == (0xCD000000u | generation));
        assert(g_spurs_job_mbox_valid);
        memcpy(previous_ls, spurs_job_ls_for_handle(JOB_EA), SPU_LS_SIZE);
        for (unsigned i = 0; i < SPU_LS_SIZE; ++i)
            assert(previous_ls[i] == (uint8_t)(i * 31u + (i >> 9) + generation));
        have_previous = 1;
#if defined(SPURS_JOB_CONTEXT_REUSE) && SPURS_JOB_CONTEXT_REUSE
        assert(!s_job_reuse_busy && !s_job_reuse_ctx_busy && !s_job_reuse_ctx->coh_listed);
#endif
    }
    assert(!fclose(state_file));
    build_job(0x100, 0);
    assert(!spu_run_spurs_job(nested_preservation_entry, 7, JOB_EA, 256));
    assert(spurs_job_ls_for_handle(JOB_EA)[0x3500] == 0xEF);
#if defined(SPURS_JOB_CONTEXT_REUSE) && SPURS_JOB_CONTEXT_REUSE
    check_fallbacks();
    check_worker_isolation();
#if defined(SPURS_JOB_REUSE_LS_MEMSET) && SPURS_JOB_REUSE_LS_MEMSET
    assert(!discard_calls);
#else
    assert(discard_calls >= 62);
#endif
#endif
    printf("{\"generations\":64,\"full_arch_and_ls_capture\":true,\"previous_full_snapshot\":true,\"mfc_cleanup\":true,\"discard_calls\":%u,\"performance_validated\":false}\n", discard_calls);
    return 0;
}
