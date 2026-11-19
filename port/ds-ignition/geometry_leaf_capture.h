/* Project-only entry snapshot for the isolated geometry leaf experiment. */
#ifndef DSIGN_GEOMETRY_LEAF_CAPTURE_H
#define DSIGN_GEOMETRY_LEAF_CAPTURE_H
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#ifdef DSIGN_SPURS_JOB_ENV_CACHE
extern _Atomic int g_spurs_job_env_cache_enabled;
#endif
#ifdef DSIGN_SPURS_JOB_DIRECT_STAGE
extern _Atomic int g_spurs_job_stage_direct_enabled;
#endif
#ifdef DSIGN_SPU_WORKLOAD_COMPARE_CACHE
extern _Atomic int g_spu_workload_compare_cache_enabled;
#endif
#ifdef DSIGN_PRECISE_GUEST_SLEEP
extern void guest_clock_set_precise_sleep(int enabled);
#endif
#ifdef _WIN32
__declspec(dllimport) unsigned long long __stdcall GetTickCount64(void);
#endif

static uint64_t dsign_geometry_host_ms(void)
{
#ifdef _WIN32
    return GetTickCount64();
#else
    struct timespec now; clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000u + (uint64_t)now.tv_nsec / 1000000u;
#endif
}

static SPU_THREAD_LOCAL const char* s_geometry_capture_prefix;
static SPU_THREAD_LOCAL uint32_t s_geometry_capture_entry;
static SPU_THREAD_LOCAL int s_geometry_capture_initialized;
static _Atomic int s_geometry_capture_claimed;

static int dsign_geometry_write_snapshot(const spu_context* ctx, uint32_t entry, int after)
{
    const char* prefix = s_geometry_capture_prefix;
    const char* phase = after ? ".after" : "";
    char path[1024]; FILE* file;
    const void* data[2] = {ctx->ls, ctx->gpr};
    const size_t sizes[2] = {SPU_LS_SIZE, sizeof ctx->gpr};
    const char* suffixes[2] = {".ls.bin", ".gpr.bin"};
    for (unsigned i = 0; i < 2; ++i) {
        if (snprintf(path, sizeof path, "%s%s%s", prefix, phase, suffixes[i]) >= (int)sizeof path) return 0;
        file = fopen(path, "wb");
        if (!file) return 0;
        const int complete = fwrite(data[i], 1, sizes[i], file) == sizes[i];
        const int closed = fclose(file) == 0;
        if (!complete || !closed) return 0;
    }
    if (snprintf(path, sizeof path, "%s%s.json", prefix, phase) >= (int)sizeof path) return 0;
    file = fopen(path, "wb");
    if (!file) return 0;
    fprintf(file, "{\"phase\":\"%s\",\"image\":%d,\"entry\":%u,\"pc\":%u,\"r0\":%u,\"r1\":%u,"
            "\"status\":%u,\"host_depth\":%u,\"int_enable\":%u,\"event_status\":%u,\"event_mask\":%u,"
            "\"srr0\":%u,\"stop_code\":%u,\"drain_ret_pc\":%u,\"trampoline_pending\":%u,"
            "\"ls_bytes\":%u,\"gpr_format\":\"host u128[128]\",\"guest_state_modified\":false}\n",
            after ? "return" : "entry", ctx->image_id, entry, ctx->pc, ctx->gpr[0]._u32[0], ctx->gpr[1]._u32[0],
            (unsigned)ctx->status, ctx->host_depth, ctx->int_enable, ctx->event_status, ctx->event_mask,
            ctx->srr0, ctx->stop_code, ctx->drain_ret_pc, !!g_spu_trampoline_fn, SPU_LS_SIZE);
    return fclose(file) == 0;
}

static int dsign_geometry_leaf_capture(const spu_context* ctx, uint32_t entry)
{
    static SPU_THREAD_LOCAL uint64_t next_poll;
    if (!s_geometry_capture_initialized) {
        s_geometry_capture_initialized = 1;
        s_geometry_capture_prefix = getenv("DSIGN_GEOMETRY_CAPTURE");
        const char* pc = getenv("DSIGN_GEOMETRY_CAPTURE_PC");
        s_geometry_capture_entry = pc ? (uint32_t)strtoul(pc, NULL, 0) : 0x8318u;
    }
    const char* prefix = s_geometry_capture_prefix;
    if (!prefix || !prefix[0] || entry != s_geometry_capture_entry || atomic_load(&s_geometry_capture_claimed)) return 0;
    const uint64_t now = dsign_geometry_host_ms();
    if (now < next_poll) return 0;
    next_poll = now + 100;
    char trigger[1024];
    if (snprintf(trigger, sizeof trigger, "%s.trigger", prefix) >= (int)sizeof trigger) return 0;
    FILE* file = fopen(trigger, "rb");
    if (!file) return 0;
    fclose(file);
    int expected = 0;
    if (!atomic_compare_exchange_strong(&s_geometry_capture_claimed, &expected, 1)) return 0;
    return dsign_geometry_write_snapshot(ctx, entry, 0);
}

static void dsign_geometry_leaf_capture_finish(const spu_context* ctx, uint32_t entry)
{
    if (!dsign_geometry_write_snapshot(ctx, entry, 1)) return;
    char trigger[1024];
    if (snprintf(trigger, sizeof trigger, "%s.trigger", s_geometry_capture_prefix) >= (int)sizeof trigger) return;
    remove(trigger); atomic_store(&s_geometry_capture_claimed, 2);
    fprintf(stderr, "[ignition] geometry entry/return %05X snapshots -> %s (guest unchanged)\n", entry, s_geometry_capture_prefix);
}

static int dsign_geometry_mode(void)
{
    static SPU_THREAD_LOCAL int enabled = -1;
    static SPU_THREAD_LOCAL const char* control;
    static SPU_THREAD_LOCAL uint64_t next_poll;
    static SPU_THREAD_LOCAL int announced;
    if (enabled < 0) {
        const char* e = getenv("DSIGN_GEOMETRY_LEAF"); enabled = e ? (int)strtoul(e, NULL, 0) & 255 : 0;
        control = getenv("DSIGN_GEOMETRY_LEAF_CONTROL");
#ifdef SPU_SHUFB_VBMI_RUNTIME
        atomic_store_explicit(&g_spu_shufb_vbmi_enabled, !!(enabled & 2), memory_order_relaxed);
#endif
#ifdef SPU_WIDE_FIX_RUNTIME
        atomic_store_explicit(&g_spu_wide_fix_enabled, !!(enabled & 8), memory_order_relaxed);
#endif
#ifdef DSIGN_SPURS_JOB_ENV_CACHE
        atomic_store_explicit(&g_spurs_job_env_cache_enabled, !!(enabled & 16), memory_order_relaxed);
#endif
#ifdef DSIGN_SPURS_JOB_DIRECT_STAGE
        atomic_store_explicit(&g_spurs_job_stage_direct_enabled, !!(enabled & 32), memory_order_relaxed);
#endif
#ifdef DSIGN_SPU_WORKLOAD_COMPARE_CACHE
        atomic_store_explicit(&g_spu_workload_compare_cache_enabled, !!(enabled & 64), memory_order_relaxed);
#endif
#ifdef DSIGN_PRECISE_GUEST_SLEEP
        guest_clock_set_precise_sleep(!!(enabled & 128));
#endif
    }
    const uint64_t now = control ? dsign_geometry_host_ms() : 0;
    if (control && now >= next_poll) {
        next_poll = now + 100; /* no per-draw file I/O */
        FILE* file = fopen(control, "rb");
        if (file) {
            int value = -1;
            const int parsed = fscanf(file, "%d", &value); fclose(file);
            if (parsed == 1 && value >= 0 && value <= 255 && (!announced || enabled != value)) {
                enabled = value; announced = 1;
                int vbmi = 0, wide = 0, jobenv = 0, stage = 0, workload = 0, sleep = 0;
#ifdef SPU_SHUFB_VBMI_RUNTIME
                vbmi = !!(enabled & 2);
                atomic_store_explicit(&g_spu_shufb_vbmi_enabled, vbmi, memory_order_relaxed);
#endif
#ifdef SPU_WIDE_FIX_RUNTIME
                wide = !!(enabled & 8);
                atomic_store_explicit(&g_spu_wide_fix_enabled, wide, memory_order_relaxed);
#endif
#ifdef DSIGN_SPURS_JOB_ENV_CACHE
                jobenv = !!(enabled & 16);
                atomic_store_explicit(&g_spurs_job_env_cache_enabled, jobenv, memory_order_relaxed);
#endif
#ifdef DSIGN_SPURS_JOB_DIRECT_STAGE
                stage = !!(enabled & 32);
                atomic_store_explicit(&g_spurs_job_stage_direct_enabled, stage, memory_order_relaxed);
#endif
#ifdef DSIGN_SPU_WORKLOAD_COMPARE_CACHE
                workload = !!(enabled & 64);
                atomic_store_explicit(&g_spu_workload_compare_cache_enabled, workload, memory_order_relaxed);
#endif
#ifdef DSIGN_PRECISE_GUEST_SLEEP
                sleep = !!(enabled & 128);
                guest_clock_set_precise_sleep(sleep);
#endif
                fprintf(stderr, "[ignition] geometry leaf control=%d eligible=%d vbmi=%d wide=%d jobenv=%d stage=%d workload=%d sleep=%d\n", enabled, !g_spu_ls_rdiag && !g_spu_ls_wdiag, vbmi, wide, jobenv, stage, workload, sleep);
            }
        }
    }
    return enabled;
}

static int dsign_geometry_leaf_enabled(void)
{
    /* Preserve intermediate-register visibility when LS diagnostics are armed. */
    return (dsign_geometry_mode() & 1) && !g_spu_ls_rdiag && !g_spu_ls_wdiag;
}

static int dsign_geometry_caller_enabled(void)
{
    return (dsign_geometry_mode() & 4) && !g_spu_ls_rdiag && !g_spu_ls_wdiag;
}
#endif
