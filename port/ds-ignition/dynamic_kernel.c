/* Private, opt-in lift of an observed live image-2 math body. */
#include "spu_context.h"
#include "spu_interp.h"
#include "spu_helpers.h"
#include "geometry_leaf_capture.h"
#include "dynamic_kernel_bytes.h"
#include <string.h>
#ifndef DSIGN_KERNEL_CODE_START
#define DSIGN_KERNEL_CODE_START DSIGN_KERNEL_ENTRY
#endif

extern void DSIGN_KERNEL_ENTRY_FN(spu_context*);
#ifdef DSIGN_KERNEL_SECONDARY_ENTRY
extern void DSIGN_KERNEL_SECONDARY_ENTRY_FN(spu_context*);
#endif
static SPU_THREAD_LOCAL int s_kernel_suppressed;
static SPU_THREAD_LOCAL int s_kernel_mode = -1;

static int kernel_mode(void)
{
    static SPU_THREAD_LOCAL const char* control;
    static SPU_THREAD_LOCAL uint64_t next_poll;
    if (s_kernel_mode < 0) {
        const char* value = getenv("DSIGN_DYNAMIC_KERNEL");
        s_kernel_mode = value ? atoi(value) : 0;
        if (s_kernel_mode < 0 || s_kernel_mode > 2) s_kernel_mode = 0;
        control = getenv("DSIGN_DYNAMIC_KERNEL_CONTROL");
    }
    if (control) {
        const uint64_t now = dsign_geometry_host_ms();
        if (now >= next_poll) {
            next_poll = now + 100;
            FILE* file = fopen(control, "rb");
            if (file) {
                const int value = fgetc(file); fclose(file);
                if (value >= '0' && value <= '2') s_kernel_mode = value - '0';
            }
        }
    }
    return s_kernel_mode;
}

static void kernel_dispatch(spu_context* ctx, uint32_t entry)
{
    void (*const pending)(spu_context*) = g_spu_trampoline_fn;
    static SPU_THREAD_LOCAL int announced;
    const int first = !announced;
    if (first) {
        announced = 1;
        fprintf(stderr, "[ignition] dynamic kernel dispatch mode=%d pc=%05X depth=%u capture=%s wanted=%s\n",
                s_kernel_mode, ctx->pc, ctx->host_depth,
                getenv("DSIGN_GEOMETRY_CAPTURE") ? getenv("DSIGN_GEOMETRY_CAPTURE") : "unset",
                getenv("DSIGN_GEOMETRY_CAPTURE_PC") ? getenv("DSIGN_GEOMETRY_CAPTURE_PC") : "unset");
    }
    (void)dsign_geometry_leaf_enabled(); /* shared VBMI benchmark switch */
    const int snapshot = dsign_geometry_leaf_capture(ctx, entry);
    if (first) fprintf(stderr, "[ignition] dynamic kernel snapshot=%d target=%05X claimed=%d\n",
                       snapshot, s_geometry_capture_entry, atomic_load(&s_geometry_capture_claimed));
    if (s_kernel_mode == 2) {
        if (entry == DSIGN_KERNEL_ENTRY) {
            DSIGN_KERNEL_ENTRY_FN(ctx);
        }
#ifdef DSIGN_KERNEL_SECONDARY_ENTRY
        else if (entry == DSIGN_KERNEL_SECONDARY_ENTRY) {
            DSIGN_KERNEL_SECONDARY_ENTRY_FN(ctx);
        }
#endif
        else {
            return;
        }
    } else {
        /* Use the interpreter's per-instruction return boundary. The SMC
         * microstep path in a nested drain can pass a mid-function return
         * before reaching its full-interpreter fallback. */
        const uint32_t return_pc = ctx->gpr[0]._u32[0] & SPU_LS_MASK;
        ++s_kernel_suppressed;
        const uint32_t next = spu_interp_run_until(ctx, entry, return_pc);
        --s_kernel_suppressed;
        if (next != return_pc || ctx->pc != return_pc) {
            /* A different lifted callee/stop is a transfer, not a completed
             * reference call. Keep ordinary execution alive and leave the
             * snapshot incomplete instead of claiming an oracle. */
            fprintf(stderr, "[ignition] kernel reference transferred at %05X before %05X; snapshot incomplete\n", ctx->pc, return_pc);
            g_spu_trampoline_fn = pending;
            return;
        }
    }
    /* This is one inline interpreter step, not a host-frame return. Preserve
     * its scheduler slot so the original interpreter continues at return_pc. */
    g_spu_trampoline_fn = pending;
    if (snapshot) dsign_geometry_leaf_capture_finish(ctx, DSIGN_KERNEL_ENTRY);
    if (first) fprintf(stderr, "[ignition] dynamic kernel returned pc=%05X pending=%d\n", ctx->pc, !!g_spu_trampoline_fn);
}

int spu_interp_step_hook(spu_context* ctx)
{
    if (!ctx || s_kernel_suppressed || ctx->image_id != DSIGN_KERNEL_IMAGE)
        return 0;
    const uint32_t entry = ctx->pc;
    if (entry != DSIGN_KERNEL_ENTRY
#ifdef DSIGN_KERNEL_SECONDARY_ENTRY
        && entry != DSIGN_KERNEL_SECONDARY_ENTRY
#endif
       )
        return 0;
    const int mode = kernel_mode();
    const uint32_t ret = ctx->gpr[0]._u32[0];
    const int eligible = !ctx->int_enable && !g_spu_ls_rdiag && !g_spu_ls_wdiag &&
        ret < SPU_LS_SIZE && !(ret & 3u) &&
        (entry != DSIGN_KERNEL_ENTRY || !(ret >= DSIGN_KERNEL_CODE_START && ret < DSIGN_KERNEL_END));
    /* Validate EVERY instruction byte at EVERY dispatch, including literal
     * immediates. An overlay, patch or another code version falls back. */
    const int match = eligible && !memcmp(ctx->ls + DSIGN_KERNEL_CODE_START,
                                         dsign_kernel_expected_code, sizeof dsign_kernel_expected_code);
    static SPU_THREAD_LOCAL int reported_mode = -1, reported_match = -1;
    if (reported_mode != mode || reported_match != match) {
        reported_mode = mode; reported_match = match;
        fprintf(stderr, "[ignition] dynamic kernel control=%d verified=%d pc=%05X int=%u ret=%05X\n",
                mode, match, entry, ctx->int_enable, ret);
    }
    if (!mode || !match) return 0;
    kernel_dispatch(ctx, entry);
    return 1;
}
