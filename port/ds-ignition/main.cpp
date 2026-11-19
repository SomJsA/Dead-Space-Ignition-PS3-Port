/*
 * ps3recomp game project -- entry point template.
 *
 * This is the runner. It boots a lifted title through the toolkit's PPU
 * scaffold: allocate the flat guest VM, load the PPU ELF named on the command
 * line, register the lifted function table and the HLE NID handlers, start a
 * frame clock, and dispatch the entry OPD.
 *
 * The scaffold does the work; nothing below reimplements it. ppu_load_elf,
 * ppu_recomp_register, ppu_hle_init, ppu_sysprx_register, ppu_fs_register,
 * lv2_init_syscalls and ppu_run all come from the toolkit, compiled into this
 * project from PS3RECOMP_DIR (see CMakeLists.txt). What is left here is the
 * part a port owns: which backend to present through, how the frame clock is
 * paced, and whatever diagnostics the title turns out to need.
 *
 * runtime/ppu/tests/boot_main.cpp in the toolkit is the same boot in its
 * fully-instrumented form -- crash filter, hang watchdog, guest-PC sampling
 * profiler. Read it when a boot goes wrong; copy from it what the title
 * needs. It is deliberately not what a fresh project starts with.
 *
 * The one part that IS duplicated from it is the frame clock below, because a
 * port is expected to change its pacing and a shared one would be the wrong
 * shape for that. It was copied faithfully, comments and all. If a pacing bug
 * is fixed in one of the two, look at the other.
 *
 * This builds on Windows, macOS and Linux. CI builds and runs it against the
 * boot smoke title on the last two, and compile-checks it against clang-cl on
 * the first (tools/check_ppu_scaffold.py).
 */

/* The lifter's generated header, which declares ppu_context and the function
 * table. It comes first: everything below is written against that struct. */
#include "ppu_recomp.h"

/* The Win32 names -- Sleep, GetTickCount64, CreateThread, InterlockedIncrement,
 * VirtualAlloc, the scalar typedefs -- from one place. On Windows this is a
 * passthrough to <windows.h>; off Windows the toolkit's shim supplies the same
 * names over pthreads and mmap, so the call sites below are written once. */
#include "win32_compat.h"
#include "guest_clock.h"
#include "movie_overlay.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(__ANDROID__)
#include <android/log.h>
#include <jni.h>
#include <unistd.h>
#include <sys/stat.h>
#include <errno.h>
#define DSIGN_ANDROID_LOG(...) __android_log_print(ANDROID_LOG_INFO, "DSIgnition", __VA_ARGS__)
#else
#define DSIGN_ANDROID_LOG(...) ((void)0)
#endif

#ifndef _WIN32
#include <sys/mman.h>   /* mmap: the guest arena, see alloc_guest_vm */
#endif

#if defined(__APPLE__)
#include <CoreFoundation/CoreFoundation.h>   /* the main thread's run loop, see run_guest */
#include <pthread.h>
#endif

#ifdef _WIN32
/* timeBeginPeriod: <windows.h> arrives with WIN32_LEAN_AND_MEAN set, which
 * excludes the multimedia timer API, so it is asked for by name -- and after
 * windows.h, since timeapi.h uses UINT. No shim exists off Windows because
 * there is nothing to shim: the 15.6 ms default timer granularity this works
 * around is a Windows problem. */
#include <timeapi.h>
void ps3_sampler_start(void); /* ppu_loader.cpp uses C++ linkage, Windows only */
#endif

/* ---------------------------------------------------------------------------
 * What the scaffold gives this file
 * -----------------------------------------------------------------------*/
extern "C" {
uint32_t ppu_load_elf(const char* path);      /* ELF -> guest RAM, returns entry OPD */
void     ppu_recomp_register(void);           /* generated: lifted table -> address map */
void     ppu_hle_init(void);                  /* firmware import NID -> HLE handler */
void     ppu_sysprx_register(void);           /* boot-critical CRT (sys_initialize_tls, ...) */
void     ppu_fs_register(void);               /* cellFs over the real game directory */
void     lv2_init_syscalls(void);             /* the lv2 syscall table */
int      ppu_run(uint32_t entry_opd, uint32_t stack_top);
void     ppu_report_guest_lrs(void);
extern uint32_t g_sc_inflight[64];

/* This project's own: load whatever real system PRX modules the title needs
 * into guest RAM and register their exports. stubs.cpp has the empty version
 * a game with no lifted PRX wants. */
void     ps3_load_prx_modules(void);

extern const char* ppu_vfs_root;              /* host dir the PS3 mount points map into */
extern "C" void cellGame_init_from_paramsfo(const char* sfo_path);
void     ps3_host_quit(const char* why);      /* cellSysutil.c: REQUEST_EXITGAME, then exit 0 */

/* sys_ppu_thread.c: the main thread's stack, as sys_ppu_thread_get_stack_information
 * reports it. Left at 0 it names VM_STACK_BASE, the first created thread's stack. */
extern uint32_t g_ppu_main_stack_addr;
extern uint32_t g_ppu_main_stack_size;

/* The status the guest handed to sys_process_exit. A title that exits that way
 * never returns through ppu_run, so this is only read on the path where the
 * entry function unwound instead. */
extern int     g_sys_process_exit_called;
extern int32_t g_sys_process_exit_code;

/* Host-provided symbols the runtime and the HLE libraries link against. */
uint8_t* vm_base = nullptr;
extern uint32_t ppu_vm_size;                  /* ppu_loader.cpp: the OOB guard */

/* Guest-callback dispatch. g_ps3_guest_caller is the hook the HLE runtime
 * calls back into recompiled code through -- cellSysutil events and the GCM
 * vblank/flip handlers. ppu_guest_call does the OPD -> dispatch. */
typedef void (*ps3_guest_caller_fn)(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t,
                                    uint64_t, uint64_t, uint64_t, uint64_t);
extern ps3_guest_caller_fn g_ps3_guest_caller;
uint64_t ppu_guest_call(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t,
                        uint64_t, uint64_t, uint64_t, uint64_t);

/* The GCM half of the frame clock. */
void     cellGcmTickVBlank(void);
void     cellGcmTickFlip(void);
int      cellGcm_take_flip_pending(void);
void     cellGcm_rsx_process_fifo(void);      /* drain get -> put */
void     cellGcm_fifo_kick_wait(unsigned ms);
extern volatile int g_gcm_fifo_idle;
unsigned cellGcm_flip_request_count(void);
}

/* ---------------------------------------------------------------------------
 * RSX present backend
 * -----------------------------------------------------------------------*/
/* D3D12 on Windows, Metal on Apple, opt-in Vulkan on POSIX, and the null
 * backend's headless software path otherwise. All expose the same entry points,
 * so the frame clock below is backend-agnostic. */
#if defined(_WIN32)
extern "C" int  rsx_d3d12_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_d3d12_backend_present(void);
extern "C" int  rsx_d3d12_backend_pump_messages(void);
#  define rsx_backend_init    rsx_d3d12_backend_init
#  define rsx_backend_present rsx_d3d12_backend_present
#  define rsx_backend_pump    rsx_d3d12_backend_pump_messages
#  define RSX_BACKEND_NAME    "D3D12"
#elif defined(__APPLE__)
extern "C" int  rsx_metal_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_metal_backend_present(void);
extern "C" int  rsx_metal_backend_pump_messages(void);
#  define rsx_backend_init    rsx_metal_backend_init
#  define rsx_backend_present rsx_metal_backend_present
#  define rsx_backend_pump    rsx_metal_backend_pump_messages
#  define RSX_BACKEND_NAME    "Metal"
#elif defined(PS3RECOMP_RSX_VULKAN)
extern "C" int  rsx_vulkan_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_vulkan_backend_present(void);
extern "C" int  rsx_vulkan_backend_pump_messages(void);
extern "C" uint32_t rsx_vulkan_backend_guest_draws(void);
extern "C" uint32_t rsx_vulkan_backend_readback_center(void);
extern "C" uint32_t rsx_vulkan_backend_presented_center(void);
extern "C" uint32_t rsx_vulkan_backend_debug_color(void);
#  define rsx_backend_init    rsx_vulkan_backend_init
#  define rsx_backend_present rsx_vulkan_backend_present
#  define rsx_backend_pump    rsx_vulkan_backend_pump_messages
#  define RSX_BACKEND_NAME    "Vulkan"
#else
extern "C" int  rsx_null_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_null_backend_present(void);
extern "C" int  rsx_null_backend_pump_messages(void);
#  define rsx_backend_init    rsx_null_backend_init
#  define rsx_backend_present rsx_null_backend_present
#  define rsx_backend_pump    rsx_null_backend_pump_messages
#  define RSX_BACKEND_NAME    "null (headless software)"
#endif

/* ---------------------------------------------------------------------------
 * Configuration
 * -----------------------------------------------------------------------*/
/* The flat VM must span every region the PS3 memory map uses, not just the
 * game image: sys_ppu_thread_create puts thread stacks at 0xD0000000, so a
 * smaller arena makes every spawned thread's stack access out of bounds. */
#define VM_SIZE       0x100010000ull   /* the full 32-bit guest space + a 64K guard */
#define STACK_TOP     0x0FF00000u      /* main-thread stack, below the 0x10000000 segment */
#define STACK_SIZE    0x00100000u      /* what the main thread is told it has */
#define WINDOW_WIDTH  1280
#define WINDOW_HEIGHT 720

/* Android can keep the guest's 1280x720 display semantics while asking the
 * host renderer to use a smaller 16:9 offscreen target.  This is deliberately
 * opt-in so the existing candidate remains bit-for-bit unchanged unless the
 * launcher/test profile sets DSIGN_ANDROID_RENDER_SIZE=WxH. */
static void render_dimensions(uint32_t* width, uint32_t* height)
{
    *width = WINDOW_WIDTH;
    *height = WINDOW_HEIGHT;
#if defined(__ANDROID__)
#if defined(DSIGN_ANDROID_RENDER_TEST_640)
    *width = 640;
    *height = 360;
    return;
#endif
#if defined(DSIGN_ANDROID_RENDER_TEST_960)
    *width = 960;
    *height = 540;
    return;
#endif
    const char* e = getenv("DSIGN_ANDROID_RENDER_SIZE");
    if (!e || !*e) return;
    unsigned w = 0, h = 0;
    if (sscanf(e, "%ux%u", &w, &h) != 2 || !w || !h ||
        w > WINDOW_WIDTH || h > WINDOW_HEIGHT ||
        (uint64_t)w * WINDOW_HEIGHT != (uint64_t)h * WINDOW_WIDTH)
        return;
    *width = w;
    *height = h;
#endif
}

/* ---------------------------------------------------------------------------
 * Frame clock
 * -----------------------------------------------------------------------*/
/* On real hardware the RSX raises a vblank interrupt about 60 times a second
 * and that is what drives the game's frame loop. With no RSX it is synthesized
 * here: a host thread calls cellGcmTickVBlank/TickFlip, which invoke the
 * handlers the guest registered, and drains the GCM FIFO. Without this the
 * title initialises, registers its handlers and then waits forever.
 *
 * The ticks are driven off real elapsed time rather than off how long present()
 * took. A hidden or occluded window makes present block hard, and pacing the
 * ticks behind it paces the whole game behind it. */
static volatile LONG g_frames_presented = 0;

#if defined(__ANDROID__)
extern "C" JNIEXPORT jlong JNICALL
Java_com_hleig_dsignition_DeadSpaceIgnitionActivity_nativePresentedFrames(JNIEnv*, jclass)
{
    return (jlong)__atomic_load_n(&g_frames_presented, __ATOMIC_RELAXED);
}
#endif


/* Read-only guest memory probe for debugger-free inspection of native handles
 * and command holes. Marker: hex address + hex byte count (at most 4 MiB).
 * It never generates pad/keyboard input or executes guest code. */
/* Performance probes may service this explicitly non-atomic read-only snapshot
 * on the control worker. The default retains the original render-poll point. */
static bool debug_memory_async(void)
{
    static const bool enabled=[](){const char* value=getenv("DSIGN_MEM_ASYNC");return value&&value[0]=='1';}();
    return enabled;
}
static void poll_debug_memory(void)
{
    static bool initialized = false;
    static const char* trigger = nullptr;
    static ULONGLONG next_poll;
    if (!initialized) { initialized = true; trigger = getenv("DSIGN_MEM_TRIGGER"); }
    if (!trigger || !*trigger || !vm_base) return;
    ULONGLONG now = GetTickCount64();
    if (now < next_poll) return;
    next_poll = now + 100;
    FILE* f = fopen(trigger, "rb");
    if (!f) return;
    unsigned address = 0, bytes = 0;
    int fields = fscanf(f, "%x %x", &address, &bytes);
    fclose(f);
    if (fields != 2 || !bytes || bytes > 0x400000u ||
        (uint64_t)address + bytes > 0x100000000ull) return;
    if (remove(trigger) != 0) return;
    char path[2048];
    int n = snprintf(path, sizeof path, "%s.bin", trigger);
    if (n <= 0 || (size_t)n >= sizeof path) return;
    f = fopen(path, "wb");
    if (f) {
        fwrite(vm_base + address, 1, bytes, f); fclose(f);
        fprintf(stderr, "[mem-probe] 0x%08X +0x%X -> %s\n", address, bytes, path);
    }
}

/* File IO and Win32 keyboard queries can block independently of rendering.
 * Keep them on a control worker; the FIFO owner only consumes a tiny mailbox.
 * Hidden/no-host probes never query the desktop keyboard at all. */
static volatile LONG g_speed_requested;
static DWORD WINAPI speed_control_worker(LPVOID)
{
    const char* path = getenv("PS3_SPEED_FILE");
#ifdef _WIN32
    const char* no_host=getenv("PAD_NO_HOST");
    const char* no_keyboard=getenv("PAD_NO_KEYBOARD");
    const char* hidden=getenv("D3D12_WINDOW_HIDDEN");
    const bool hotkeys = !(no_host&&no_host[0]=='1') && !(no_keyboard&&no_keyboard[0]=='1') && !(hidden&&hidden[0]=='1');
#else
    const bool hotkeys = false;
#endif
    unsigned last_file = 0;
    ULONGLONG next_poll = 0;
    unsigned control_poll_ms = 16;
    if (const char* e = getenv("DSIGN_CONTROL_POLL_MS")) {
        unsigned value = (unsigned)strtoul(e, nullptr, 10);
        if (value >= 4 && value <= 100) control_poll_ms = value;
    }
#ifdef _WIN32
    bool was_cycle = false, was_reset = false, was_foreground = false;
#endif
    fprintf(stderr,"[speed] control worker; hotkeys=%s; file=%s; poll=%u ms\n",
            hotkeys?"focused window":"disabled",path?path:"(disabled)",control_poll_ms);
    for (;;) {
        unsigned requested = 0;
        if(debug_memory_async())poll_debug_memory();
        ULONGLONG now = GetTickCount64();
        if (path && now >= next_poll) {
            next_poll = now + 100;
            FILE* f = fopen(path, "rb");
            if (f) {
                unsigned value = 0;
                char extra = 0;
                int fields = fscanf(f, "%u %c", &value, &extra);
                fclose(f);
                if (fields == 1 && (value == 1 || value == 2 || value == 4) && value != last_file) {
                    requested = value;
                    last_file = value;
                }
            }
        }
#ifdef _WIN32
        if (hotkeys) {
            DWORD foreground_pid = 0;
            GetWindowThreadProcessId(GetForegroundWindow(), &foreground_pid);
            bool focused = foreground_pid == GetCurrentProcessId();
            if (focused) {
                bool cycle = (GetAsyncKeyState(VK_F6) & 0x8000) != 0;
                bool reset = (GetAsyncKeyState(VK_F7) & 0x8000) != 0;
                bool changed = false;
                if (was_foreground && cycle && !was_cycle) {
                    unsigned speed = requested ? requested : (unsigned)InterlockedCompareExchange(&g_speed_requested,0,0);
                    if (!speed) speed = guest_clock_scale();
                    requested = speed == 4 ? 1 : speed * 2;
                    changed = true;
                }
                if (was_foreground && reset && !was_reset) { requested = 1; changed = true; }
                if (changed && path) {
                    FILE* f = fopen(path, "wb");
                    if (f) { fprintf(f, "%u\n", requested); fclose(f); last_file = requested; }
                }
                was_cycle = cycle;was_reset = reset;
            }
            was_foreground = focused;
        }
#endif
        if (requested) InterlockedExchange(&g_speed_requested,(LONG)requested);
        Sleep(control_poll_ms);
    }
}

static void poll_guest_speed(void)
{
    static bool initialized = false;
    if (!initialized) {
        initialized = true;
        const char* initial = getenv("PS3_SPEED");
        if (initial) InterlockedExchange(&g_speed_requested,(LONG)strtoul(initial,nullptr,10));
        HANDLE worker = CreateThread(NULL,0,speed_control_worker,NULL,0,NULL);
        if (worker) CloseHandle(worker);
        else fprintf(stderr,"[speed] could not start control worker (%lu)\n",(unsigned long)GetLastError());
    }
    const unsigned requested = (unsigned)InterlockedExchange(&g_speed_requested,0);
    if (requested && requested != guest_clock_scale() && guest_clock_set_scale(requested)) {
        fprintf(stderr, "[speed] guest pacing %ux (rendering capacity unchanged)\n", requested);
    }
}

/* Calls handed to the backend after consuming a pending guest FLIP marker.
 * The backend may skip Present; this counter does not prove unique game frames.
 * The presents made before the guest's first flip, so
 * a fresh window is not left blank through a long boot, carry no guest frame
 * and are deliberately not counted. */
extern "C" unsigned ppu_boot_frames_presented(void)
{
    return (unsigned)g_frames_presented;
}

#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
#include "rsx_frame_lineage.h"
#endif
static void present_guest_frame(void)
{
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
    const uint64_t lineage_previous=rsx_frame_lineage_call_begin(RSX_LINEAGE_GUEST_CALL);
#endif
    rsx_backend_present();
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
    rsx_frame_lineage_call_end(lineage_previous);
#endif
    /* This thread increments and guest threads read, so interlocked rather
     * than a volatile ++, which on arm64 is neither atomic nor a fence. */
    InterlockedIncrement(&g_frames_presented);
}

#ifdef PORT_PERF_PGO_GENERATE
extern "C" int __llvm_profile_write_file(void);
static void maybe_write_pgo_profile(void)
{
    static ULONGLONG started;
    static int written;
    if (written) return;
    const ULONGLONG now = GetTickCount64();
    if (!started) { started = now; return; }
    if (now - started < 5000) return;
    const int result = __llvm_profile_write_file();
    written = 1;
    fprintf(stderr, "[pgo] profile flush %s (%d)\n", result == 0 ? "OK" : "FAILED", result);
}
#endif

static DWORD WINAPI frame_clock(LPVOID)
{
    const char* title = getenv("PS3_TITLE");
    if (!title || !*title) title = "Dead Space Ignition (NPUB30269)";

    uint32_t render_w = WINDOW_WIDTH, render_h = WINDOW_HEIGHT;
    render_dimensions(&render_w, &render_h);
    DSIGN_ANDROID_LOG("frame clock: render target=%ux%u", render_w, render_h);
    int rsx_ok = (rsx_backend_init(render_w, render_h, title) == 0);
    DSIGN_ANDROID_LOG("frame clock: Vulkan backend init=%d", rsx_ok);
    fprintf(stderr, "[rsx] %s backend init %s\n", RSX_BACKEND_NAME,
            rsx_ok ? "OK -- window open" : "FAILED");

    poll_guest_speed();
    unsigned poll_ms = 1;
    if (const char* e = getenv("RSX_POLL_MS")) {
        unsigned value = (unsigned)strtoul(e, nullptr, 10);
        if (value >= 1 && value <= 16) poll_ms = value;
    }
    fprintf(stderr, "[rsx] FIFO poll interval=%u ms\n", poll_ms);
    uint64_t next_tick = guest_clock_now_ns();
    unsigned idle_ticks = 0;
    unsigned idle_poll_ms = 2;
    if (const char* e = getenv("RSX_IDLE_POLL_MS")) {
        unsigned value = (unsigned)strtoul(e, nullptr, 10);
        if (value >= 1 && value <= 16) idle_poll_ms = value;
    }
    fprintf(stderr, "[rsx] idle FIFO poll interval=%u ms\n", idle_poll_ms);

    for (;;) {
#ifdef PORT_PERF_PGO_GENERATE
        maybe_write_pgo_profile();
#endif
        const unsigned sleep_ms = (poll_ms == 1 && idle_ticks >= 4)
                                ? idle_poll_ms : poll_ms;
#if defined(RSX_FIFO_KICK_WAIT) && RSX_FIFO_KICK_WAIT
        cellGcm_fifo_kick_wait(sleep_ms);
#else
        Sleep(sleep_ms);
#endif
        poll_guest_speed();
        if(!debug_memory_async())poll_debug_memory();
        uint64_t now = guest_clock_now_ns();

        int fired = 0;
        while ((long long)(now - next_tick) >= 0 && fired < 240) {
            /* A slow WARP present can leave many ticks to catch up. Allow a
             * reset during that catch-up rather than after hundreds of ticks. */
            /* Speed/control-file and debug-memory polling already ran once at
             * the top of this outer iteration. Repeating them for every
             * catch-up tick only adds host-side work when the renderer is
             * behind; the next outer iteration observes any new request. */
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
            rsx_frame_lineage_event(RSX_LINEAGE_CLOCK,now,next_tick,(unsigned)fired,0);
#endif
            cellGcmTickVBlank();
            cellGcmTickFlip();
            /* Present a pending flip BEFORE draining any further. The flip
             * fires at a get==put frame boundary on the guest thread, so the
             * batch held right now is exactly the completed frame; presenting
             * after the drain races the guest's next-frame writes and shows a
             * mixed one. */
            if (rsx_ok && cellGcm_take_flip_pending()) {
                present_guest_frame();
            }
            /* Drain the FIFO every tick. This is what writes the RSX sync-fence
             * labels the game's per-frame logic blocks on, so it has to keep
             * advancing at 60 Hz even while present() throttles. */
            if (rsx_ok) cellGcm_rsx_process_fifo();
            if (g_gcm_fifo_idle) {
                if (idle_ticks < 8) idle_ticks++;
            } else idle_ticks = 0;
            next_tick += 16666667ull;    /* 60 Hz, independent of monitor refresh */
            fired++;
        }
        if (fired >= 240) next_tick = now;   /* fell too far behind -- resync */

#if defined(__ANDROID__)
        static uint64_t android_next_heartbeat;
        static unsigned android_heartbeat;
        if (now >= android_next_heartbeat) {
            android_next_heartbeat = now + 2000000000ull;
            ++android_heartbeat;
            DSIGN_ANDROID_LOG("heartbeat flips=%u presents=%u fifo_idle=%d",
                              cellGcm_flip_request_count(),
                              (unsigned)g_frames_presented, g_gcm_fifo_idle);
            if (android_heartbeat % 5 == 0) ppu_report_guest_lrs();
            DSIGN_ANDROID_LOG("vk draws=%u center=0x%08X clear=0x%08X",
                              rsx_vulkan_backend_guest_draws(),
                              rsx_vulkan_backend_presented_center(),
                              rsx_vulkan_backend_debug_color());
            auto be32 = [](uint32_t a) {
                const volatile uint8_t* p = vm_base + a;
                return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 |
                       uint32_t(p[2]) << 8 | uint32_t(p[3]);
            };
            if (vm_base && be32(0x0027C408) == 0x002C6F10) {
                uint32_t handle = be32(0x002C6F1C);
                if (handle >= 0x10000 && handle < 0x1FFFFF80)
                    DSIGN_ANDROID_LOG("movie active=%u frame=%u/%u completed=%u rate=%u/%u",
                        vm_base[0x002C6F18], be32(handle + 12), be32(handle + 8),
                        be32(handle + 16), be32(handle + 20), be32(handle + 24));
            }
        }
#endif

        /* Drain at the outer cadence too, not only on the 16 ms tick: titles
         * fence every render pass on a label the drain writes, and one wave of
         * those at 16 ms apiece paces the guest into single-figure frame rates.
         * The real RSX writes them in microseconds. */
        if (rsx_ok) {
            if (cellGcm_take_flip_pending()) {
                present_guest_frame();
            }
            cellGcm_rsx_process_fifo();
            if (g_gcm_fifo_idle) {
                if (idle_ticks < 8) idle_ticks++;
            } else idle_ticks = 0;

            if (rsx_backend_pump() != 0) {
                rsx_ok = 0;              /* window closed */
                /* ...so quit, as the console's Quit Game does, instead of
                 * leaving the game running with no window. */
                ps3_host_quit("window closed");
                continue;
            }
            /* Present on a guest flip. A present on a fixed clock can catch the
             * drain mid-frame and flash a partial one. Before the first flip
             * present freely, so the window is not blank during boot. */
            /* Claim the marker emitted by the drain. Comparing the request
             * counter without claiming this marker presented again next loop. */
            if (cellGcm_take_flip_pending()) {
                present_guest_frame();
            } else if (cellGcm_flip_request_count() == 0) {
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
                const uint64_t lineage_previous=rsx_frame_lineage_call_begin(RSX_LINEAGE_BOOT_CALL);
#endif
                rsx_backend_present();
#if defined(RSX_FRAME_LINEAGE) && RSX_FRAME_LINEAGE
                rsx_frame_lineage_call_end(lineage_previous);
#endif
            }
        }
    }
    return 0;
}

/* ---------------------------------------------------------------------------
 * VFS root
 * -----------------------------------------------------------------------*/
/* Derive the directory holding PS3_GAME from the EBOOT path
 * <root>/PS3_GAME/USRDIR/EBOOT.elf -> <root>. $PS3_VFS_ROOT overrides. */
static char s_vfs_root[1024];

static void derive_vfs_root(const char* eboot)
{
    const char* env = getenv("PS3_VFS_ROOT");
    if (env && *env) { ppu_vfs_root = env; return; }

    strncpy(s_vfs_root, eboot, sizeof s_vfs_root - 1);
    for (char* p = s_vfs_root; *p; p++) if (*p == '\\') *p = '/';
    /* strip EBOOT.elf, USRDIR and PS3_GAME */
    for (int i = 0; i < 3; i++) { char* s = strrchr(s_vfs_root, '/'); if (s) *s = 0; }
    if (!s_vfs_root[0]) strcpy(s_vfs_root, ".");
    ppu_vfs_root = s_vfs_root;
}

/* ---------------------------------------------------------------------------
 * Guest VM
 * -----------------------------------------------------------------------*/
#ifdef _WIN32
/* Demand-paging for the flat VM: reserve the whole 4 GB guest space, which
 * costs no commit, and commit each 64 KB page on first access. Every 32-bit
 * guest offset is then valid, so a garbage guest pointer reads zero instead of
 * killing the process. Faults outside the arena fall through untouched. */
static LONG WINAPI vm_commit_veh(EXCEPTION_POINTERS* ep)
{
    if (ep->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION) {
        ULONG_PTR fault = ep->ExceptionRecord->ExceptionInformation[1];
        uintptr_t base  = (uintptr_t)vm_base;
        if (vm_base && fault >= base && fault < base + VM_SIZE) {
            void* page = (void*)(fault & ~(uintptr_t)0xFFFF);
            if (VirtualAlloc(page, 0x10000, MEM_COMMIT, PAGE_READWRITE))
                return EXCEPTION_CONTINUE_EXECUTION;
        }
    }
    return EXCEPTION_CONTINUE_SEARCH;
}
#endif

static bool alloc_guest_vm(void)
{
#ifdef _WIN32
    AddVectoredExceptionHandler(1, vm_commit_veh);
    vm_base = (uint8_t*)VirtualAlloc(NULL, VM_SIZE, MEM_RESERVE, PAGE_READWRITE);
    ppu_vm_size = 0;              /* the whole space is backed; no OOB guard needed */
#else
    /* No vectored exception handlers off Windows, so the arena is mapped up
     * front and lazily backed by the OS: only pages the title touches cost
     * anything. It spans the whole 32-bit space plus the guard, as on Windows.
     * It used to stop below 0xE0000000, but the raw SPU windows (local store
     * and problem-state registers, runtime/spu/spu_raw.c) live from there up.
     * Every load and store a title made into one was reported as an
     * out-of-bounds access and dropped, so a raw SPU was never loaded or
     * started, and sys_raw_spu_create, which clears the registers through
     * vm_base directly, wrote past the end of the mapping. With the whole
     * space backed, ppu_vm_size 0 also gives the loader's bounds check the
     * one-compare fast path Windows already has.
     *
     * mmap, not calloc: vm_commit() hands vm_base + addr to mprotect, which
     * takes page-aligned addresses only. glibc serves an allocation this big
     * from its own mmap chunk and returns a pointer 16 bytes past the page
     * start, so every commit failed with EINVAL and sys_memory_allocate
     * answered ENOMEM to every call. mmap's base is page-aligned and zeroed. */
    void* p = mmap(NULL, VM_SIZE, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    vm_base = (p == MAP_FAILED) ? nullptr : (uint8_t*)p;
    ppu_vm_size = 0;              /* the whole space is backed; no OOB guard needed */
#endif
    return vm_base != nullptr;
}

/* ---------------------------------------------------------------------------
 * Main
 * -----------------------------------------------------------------------*/
static void harness_guest_caller(uint32_t opd, uint64_t a0, uint64_t a1,
                                 uint64_t a2, uint64_t a3, uint64_t a4,
                                 uint64_t a5, uint64_t a6, uint64_t a7)
{
    ppu_guest_call(opd, a0, a1, a2, a3, a4, a5, a6, a7);
}

/* ---------------------------------------------------------------------------
 * Running the guest
 * -----------------------------------------------------------------------*/
#if defined(__APPLE__)
/* AppKit only runs on the process's main thread. The Metal backend creates
 * its window and pumps its events with dispatch_sync onto the main queue
 * when it is called from any other thread, as it is from the frame clock.
 * With the guest on the main thread nothing ever serviced that queue: the
 * frame clock blocked in its first rsx_backend_init, no vblank or flip was
 * ever delivered and the FIFO never drained. A title that waits for a flip
 * hangs there. So the guest runs on a thread of its own, with the same
 * 256 MB host stack every guest thread gets (sys_ppu_thread.c), and the
 * main thread turns the run loop until ppu_run returns. Headless runs never
 * touch the main queue, which is why CI does not see the difference. */
struct guest_run { uint32_t entry, stack_top; int rc; volatile int done; };

static void* guest_thread(void* arg)
{
    guest_run* g = (guest_run*)arg;
    g->rc = ppu_run(g->entry, g->stack_top);
    __atomic_store_n(&g->done, 1, __ATOMIC_RELEASE);
    CFRunLoopStop(CFRunLoopGetMain());
    return nullptr;
}

static int run_guest(uint32_t entry, uint32_t stack_top)
{
    static guest_run g;
    g.entry = entry; g.stack_top = stack_top; g.rc = 0; g.done = 0;
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstacksize(&attr, 256u * 1024u * 1024u);
    pthread_t th;
    int err = pthread_create(&th, &attr, guest_thread, &g);
    pthread_attr_destroy(&attr);
    if (err != 0) {
        fprintf(stderr, "[boot] could not start the guest thread (%d)\n", err);
        return -1;
    }
    /* Short slices: CFRunLoopStop only ends a run that is already going. */
    while (!__atomic_load_n(&g.done, __ATOMIC_ACQUIRE))
        CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, false);
    pthread_join(th, nullptr);
    return g.rc;
}
#else
static int run_guest(uint32_t entry, uint32_t stack_top) { return ppu_run(entry, stack_top); }
#endif

static DWORD WINAPI guest_watchdog(LPVOID)
{
    for (;;) {
        Sleep(getenv("DSIGN_UNSTICK_FAST") ? 500 : 5000);
        fprintf(stderr, "[DSIGN-WATCHDOG] guest thread snapshot:\n");
        for (unsigned t = 0; t < 64; ++t)
            if (g_sc_inflight[t])
                fprintf(stderr, "[DSIGN-WATCHDOG]   guest-tid %u in lv2 syscall %u\n",
                        t, g_sc_inflight[t]);
        ppu_report_guest_lrs();
        if (vm_base)
            fprintf(stderr, "[DSIGN-WATCHDOG] spinlock-probe "
                    "obj=0x11000C80=%02X%02X%02X%02X byte+40=%02X +628=%02X%02X%02X%02X\n",
                    vm_base[0x11000C80], vm_base[0x11000C81],
                    vm_base[0x11000C82], vm_base[0x11000C83],
                    vm_base[0x11000CC0], vm_base[0x110012A8],
                    vm_base[0x110012A9], vm_base[0x110012AA], vm_base[0x110012AB]);
        if (vm_base && getenv("DSIGN_DUMP_WAITOBJ")) {
            fprintf(stderr, "[DSIGN-WATCHDOG] waitobj 0x11000C80:");
            for (unsigned o = 0; o < 0x80; o += 4)
                fprintf(stderr, " %02X%02X%02X%02X", vm_base[0x11000C80 + o],
                        vm_base[0x11000C81 + o], vm_base[0x11000C82 + o],
                        vm_base[0x11000C83 + o]);
            fprintf(stderr, "\n");
        }
        if (vm_base && getenv("DSIGN_UNSTICK_GATE") &&
            vm_base[0x11000CC0] != 0) {
            vm_base[0x11000CC0] = 0;
            fprintf(stderr, "[DSIGN-WATCHDOG] EXPERIMENT: released gate "
                    "0x11000CC0 once\n");
        }
        if (vm_base && getenv("DSIGN_UNSTICK_GATE") &&
            vm_base[0x110000C0] != 0) {
            vm_base[0x110000C0] = 0;
            fprintf(stderr, "[DSIGN-WATCHDOG] EXPERIMENT: released gate "
                    "0x110000C0 once\n");
        }
        fflush(stderr);
    }
    return 0;
}

#if defined(__ANDROID__)
extern "C" void dsign_android_profile_start();
int dsign_android_main(int argc, char** argv)
#else
int main(int argc, char** argv)
#endif
{
    DSIGN_ANDROID_LOG("entry argc=%d arg1=%s", argc,
                      argc > 1 && argv[1] ? argv[1] : "");
#if defined(__ANDROID__)
    /* SDLActivity already owns the Android surface.  The Vulkan backend's
     * desktop default is headless offscreen; select its SDL swapchain path so
     * presents reach the tablet display. Enable the guest HLSL -> SPIR-V path
     * as well; without it the backend can present a valid black swapchain. */
    setenv("PS3RECOMP_VK_WINDOW", "1", 1);
    setenv("PS3_VERBOSE", "0", 1);
    setenv("PS3RECOMP_VK_FULLSCREEN", "1", 1);
    setenv("PS3RECOMP_VK_GUEST_PROGRAMS", "1", 1);
    /* Ignition loads SPU code into local store at runtime. Match the desktop
     * launcher: execute those regions through the interpreter when no static
     * lift is registered for the current bytes. */
    setenv("SPU_INTERP_UNLIFTED", "1", 1);
    setenv("VK_DRAW_BATCH", "1", 1);
    /* Hardware Crack/TR can exceed the old 512-draw submission cap.  The
     * batching pools already reserve 1024 descriptor sets; keeping a whole
     * ~570-draw scene in one submission avoids an avoidable fence boundary.
     * Leave an inherited value untouched so A/B probes can lower it. */
    if (!getenv("VK_DRAW_BATCH_MAX")) setenv("VK_DRAW_BATCH_MAX", "1024", 1);
    /* Keep depth-as-colour conversion on its correctness path. */
    setenv("PS3RECOMP_ENG_DEPTH_STATIC", "0", 1);
    /* Preserve the full ordering barrier for render-to-texture correctness. */
    setenv("PS3RECOMP_VK_DRAW_BARRIER", "1", 1);
    setenv("PS3RECOMP_VK_SCOPED_BARRIER", "0", 1);
    setenv("PS3RECOMP_VK_OPTIMAL_ATTACHMENTS", "0", 1);
    setenv("DSIGN_SHADER_TRACE", "0", 1);
    setenv("DSIGN_FAST_REG_INIT", "1", 1);
    setenv("DSIGN_FAST_VERTEX_REMAP", "0", 1);
    setenv("DSIGN_FAST_CUBE_LOD", "0", 1);
    setenv("DSIGN_GPU_DEPTH_CONVERT", "0", 1);
    setenv("PS3RECOMP_VK_TARGET_BARRIER", "1", 1);
    /* Keep consecutive draws on one framebuffer inside a single render pass;
     * this removes hundreds of begin/end operations in the board scenes. */
    setenv("PS3RECOMP_VK_RENDERPASS_BATCH", "1", 1);
    setenv("PS3RECOMP_VK_FRAME_CACHE", "0", 1);
    /* The RSX engine receives guest 1280x720 surfaces independently of the
     * present target. Scale those main colour/depth targets too, otherwise a
     * 640/960 probe only shrinks the final blit and leaves the heavy draw work
     * at 1280x720. */
    setenv("PS3RECOMP_VK_SCALE_GUEST_TARGETS", "1", 1);
    setenv("VK_PERF", "1", 1);
    setenv("PS3RECOMP_VK_FAST_DEPTH", "0", 1);
    setenv("PS3RECOMP_VK_FAST_BLEND", "0", 1);
    setenv("DSIGN_DYNAMIC_KERNEL", "2", 1);
    setenv("SPU_DISPATCH_NEGATIVE_CACHE", "1", 1);
    setenv("SPU_LOOKUP_ADDRESS_FILTER", "1", 1);
    /* These are process-stable policies. The MFC owner cache removes a
     * shared-lock lookup from every DMA channel access; the decode cache keeps
     * the live instruction word/PC validation while avoiding repeated opcode
     * decoding on interpreter fallback paths. Both are architecture-neutral
     * and therefore apply equally to ARM64 Android and x64 PC builds. */
    setenv("SPU_MFC_LOOKUP_CACHE", "1", 1);
    setenv("SPU_INTERP_DECODE_CACHE", "1", 1);
    setenv("SPU_FLOAT_RZ", "1", 1);
    /* Android's SPU-filled command segments can take longer than the desktop
     * park window to patch their self-JUMP. Keep the walker parked long enough
     * to observe that patch instead of dropping the initialization commands. */
    if (!getenv("GCM_PARK_GRACE_MS")) setenv("GCM_PARK_GRACE_MS", "5000", 1);
    /* Android drops native stdout/stderr by default. Keep the guest/HLE
     * diagnostics beside the staged ELF so an ADB run can be investigated. */
    if (argc > 1 && argv[1]) {
        char log_path[2048];
        int n = snprintf(log_path, sizeof log_path, "%s.runtime.log", argv[1]);
        if (n > 0 && (size_t)n < sizeof log_path && freopen(log_path, "w", stderr)) {
            setvbuf(stderr, NULL, _IONBF, 0);
            dup2(fileno(stderr), STDOUT_FILENO);
            setvbuf(stdout, NULL, _IONBF, 0);
            DSIGN_ANDROID_LOG("native log=%s", log_path);
        }
    }
    if (argc > 2 && !strcmp(argv[2], "--profile-native")) {
        setenv("DSIGN_DEPTH_TRACE", "1", 1);
        dsign_android_profile_start();
    }
#endif
    if (argc < 2) {
        printf("usage: %s <PPU ELF>\n", argv[0]);
        return 2;
    }

#ifdef _WIN32
#pragma comment(lib, "winmm.lib")
    /* 1 ms timer resolution. The default granularity is about 15.6 ms, which
     * inflates every shorter wait the title makes and throttles the whole
     * thing. POSIX timers are already fine-grained. */
    timeBeginPeriod(1);
    setvbuf(stdout, NULL, _IONBF, 0);   /* unbuffered: do not lose prints on a kill */
#endif

    printf("=== ps3recomp game runner ===\n");

    if (!alloc_guest_vm()) {
        DSIGN_ANDROID_LOG("guest VM allocation failed");
        fprintf(stderr, "ERROR: could not allocate the guest address space\n");
        return 1;
    }

    uint32_t entry = ppu_load_elf(argv[1]);
    DSIGN_ANDROID_LOG("ppu_load_elf entry=0x%08X", entry);
    if (!entry) {
        fprintf(stderr, "ERROR: could not load %s\n", argv[1]);
        return 1;
    }
    ignition_movie_overlay_install(argv[1]);

    derive_vfs_root(argv[1]);
#if defined(__ANDROID__)
    /* cellFs uses ppu_vfs_root, whereas raw sys_fs (including Bink's reader)
     * adopts PS3_VFS_ROOT. Publish the derived path before guest threads start
     * so both APIs resolve the same staged PS3_GAME tree. */
    setenv("PS3_VFS_ROOT", ppu_vfs_root, 1);
    ppu_vfs_root = getenv("PS3_VFS_ROOT");
    char android_gamedata[2048];
    snprintf(android_gamedata, sizeof android_gamedata, "%s/gamedata", ppu_vfs_root);
    setenv("PS3_GAMEDATA_ROOT", android_gamedata, 1);
    char android_flash[2048];
    snprintf(android_flash, sizeof android_flash, "%s/dev_flash", ppu_vfs_root);
    setenv("PS3_DEV_FLASH", android_flash, 1);
    char android_shader_cache[2048];
    snprintf(android_shader_cache, sizeof android_shader_cache, "%s/spirv-cache", ppu_vfs_root);
    if (mkdir(android_shader_cache, 0700) == 0 || errno == EEXIST)
        setenv("PS3RECOMP_SPIRV_CACHE", android_shader_cache, 1);
#endif
    DSIGN_ANDROID_LOG("vfs root=%s", ppu_vfs_root);
    printf("[boot] VFS root: %s\n", ppu_vfs_root);
    {
        char sfo_path[1200];
        snprintf(sfo_path, sizeof sfo_path, "%s/PS3_GAME/PARAM.SFO", ppu_vfs_root);
        cellGame_init_from_paramsfo(sfo_path);
    }

    ppu_recomp_register();   /* lifted function table -> address map */
    DSIGN_ANDROID_LOG("ppu_recomp_register done");
    ps3_load_prx_modules();  /* this game's lifted system PRX, if it has any */
    DSIGN_ANDROID_LOG("ps3_load_prx_modules done");
    ppu_hle_init();          /* firmware import NID -> HLE handlers */
    DSIGN_ANDROID_LOG("ppu_hle_init done");
    ppu_sysprx_register();   /* boot-critical CRT */
    DSIGN_ANDROID_LOG("ppu_sysprx_register done");
    ppu_fs_register();       /* cellFs over the game directory */
    DSIGN_ANDROID_LOG("ppu_fs_register done");
    lv2_init_syscalls();     /* the lv2 syscall table */
    DSIGN_ANDROID_LOG("lv2_init_syscalls done");

    /* Install the guest-callback hook, then start the frame clock. It no-ops
     * until the title registers its vblank and flip handlers during init. */
    g_ps3_guest_caller = harness_guest_caller;
#ifdef _WIN32
    if (getenv("PS3_SAMPLE")) ps3_sampler_start();
#endif
    CreateThread(NULL, 4u * 1024 * 1024, frame_clock, NULL, 0, NULL);
    if (getenv("DSIGN_WATCHDOG"))
        CreateThread(NULL, 1u * 1024 * 1024, guest_watchdog, NULL, 0, NULL);

    printf("\n[boot] dispatching entry OPD 0x%08X (stack top 0x%08X)\n\n",
           entry, STACK_TOP);

    /* A title that reads its own stack bounds (to find data its parent left
     * below the top, say) gets the stack it really runs on. */
    g_ppu_main_stack_addr = STACK_TOP - STACK_SIZE;
    g_ppu_main_stack_size = STACK_SIZE;

    DSIGN_ANDROID_LOG("dispatching guest entry");
    int rc = run_guest(entry, STACK_TOP);
    DSIGN_ANDROID_LOG("ppu_run returned rc=%d", rc);
    printf("\n[boot] ppu_run returned %d (entry function unwound)\n", rc);

    /* A title that called sys_process_exit never reaches this line: that path
     * ends in the host exit(). Getting here means the entry function returned
     * instead, so hand back the status the guest published if it published
     * one. Returning a hardcoded 0 would report success for a run that never
     * got anywhere. */
    return g_sys_process_exit_called ? (int)g_sys_process_exit_code : 0;
}

#if defined(__ANDROID__)
extern "C" __attribute__((visibility("default")))
int SDL_main(int argc, char** argv)
{
    return dsign_android_main(argc, argv);
}
#endif
