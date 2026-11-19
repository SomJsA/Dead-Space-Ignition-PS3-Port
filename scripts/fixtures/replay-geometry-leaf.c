/* Full-state comparison of the original native leaf and local-register copy. */
#define main unused_sdk_handoff_main
#include "test_spu_interpreter_handoff.c"
#undef main
#include <time.h>
#ifdef _WIN32
#include <windows.h>
/* Keep a failed CPU-only comparison in stderr; never display a CRT dialog. */
#undef assert
#define assert(c) do { if (!(c)) { fprintf(stderr, "CHECK failed: %s at %d\n", #c, __LINE__); exit(2); } } while (0)
#endif

extern void dsign_geometry_leaf_reference(spu_context*);
extern void dsign_geometry_leaf_local(spu_context*);
extern void spujob_21C3442AD039099A_56320_spu_func_00008318(spu_context*);
static spu_context seed, baseline, candidate;

static double seconds_now(void) {
#ifdef _WIN32
    LARGE_INTEGER ticks, frequency;
    QueryPerformanceCounter(&ticks); QueryPerformanceFrequency(&frequency);
    return (double)ticks.QuadPart / (double)frequency.QuadPart;
#else
    return (double)clock() / CLOCKS_PER_SEC;
#endif
}

static void read_exact(const char* path, void* data, size_t size) {
    FILE* f = fopen(path, "rb");
    assert(f && fread(data, 1, size, f) == size && fgetc(f) == EOF);
    fclose(f);
}
static unsigned differences(const void* a, const void* b, size_t size) {
    const unsigned char* x = a; const unsigned char* y = b;
    unsigned count = 0;
    for (size_t i = 0; i < size; ++i) count += x[i] != y[i];
    return count;
}
static void restore(spu_context* c) {
    memcpy(c->ls, seed.ls, SPU_LS_SIZE);
    memcpy(c->gpr, seed.gpr, sizeof c->gpr);
    c->image_id = seed.image_id; c->pc = seed.pc; c->status = seed.status;
    c->host_depth = seed.host_depth; c->int_enable = seed.int_enable;
    c->event_status = seed.event_status; c->event_mask = seed.event_mask;
    c->srr0 = 0; c->stop_code = 0;
    g_spu_ls_rdiag = g_spu_ls_wdiag = 0;
    g_spu_trampoline_fn = NULL;
}
static void compare(unsigned mode) {
    restore(&baseline); restore(&candidate);
    if (mode == 1) {
        baseline.int_enable = candidate.int_enable = 1;
        baseline.event_status = candidate.event_status = 1;
        baseline.event_mask = candidate.event_mask = 1;
    }
    if (mode == 2) baseline.host_depth = candidate.host_depth = 0;
    dsign_geometry_leaf_reference(&baseline);
    void (*expected_trampoline)(spu_context*) = g_spu_trampoline_fn;
    g_spu_trampoline_fn = NULL;
    if (mode == 3) spujob_21C3442AD039099A_56320_spu_func_00008318(&candidate);
    else if (mode == 4) {
        g_spu_ls_rdiag = 1; /* wrapper must retain original diagnostic visibility */
        spujob_21C3442AD039099A_56320_spu_func_00008318(&candidate);
    } else dsign_geometry_leaf_local(&candidate);
    const unsigned regs = differences(baseline.gpr, candidate.gpr, sizeof baseline.gpr);
    const unsigned local = differences(baseline.ls, candidate.ls, SPU_LS_SIZE);
    assert(!regs && !local);
    assert(baseline.pc == candidate.pc && baseline.status == candidate.status);
    assert(baseline.host_depth == candidate.host_depth && baseline.int_enable == candidate.int_enable);
    assert(baseline.event_mask == candidate.event_mask && baseline.event_status == candidate.event_status);
    assert(expected_trampoline == g_spu_trampoline_fn);
    printf("{\"case\":%u,\"register_byte_differences\":%u,\"local_store_byte_differences\":%u,\"return_pc\":%u}\n", mode, regs, local, candidate.pc);
}
int main(int argc, char** argv) {
    assert(argc == 11);
    spu_context_init(&seed, 0); spu_context_init(&baseline, 0); spu_context_init(&candidate, 0);
    assert(seed.ls != baseline.ls && baseline.ls != candidate.ls);
    read_exact(argv[1], seed.ls, SPU_LS_SIZE); read_exact(argv[2], seed.gpr, sizeof seed.gpr);
    seed.image_id = 202; seed.pc = strtoul(argv[3], NULL, 0); seed.status = strtoul(argv[4], NULL, 0);
    seed.host_depth = strtoul(argv[5], NULL, 0); seed.int_enable = strtoul(argv[6], NULL, 0);
    seed.event_status = strtoul(argv[7], NULL, 0); seed.event_mask = strtoul(argv[8], NULL, 0);
    const unsigned rounds = strtoul(argv[9], NULL, 0);
    assert(rounds && rounds <= 10000);
    for (unsigned mode = 0; mode < 5; ++mode) compare(mode);
    double before = 0, after = 0;
    for (unsigned i = 0; i < rounds; ++i) {
        restore(&baseline); const double a = seconds_now();
        dsign_geometry_leaf_reference(&baseline); const double b = seconds_now();
        before += b - a;
        restore(&candidate); const double c = seconds_now();
        dsign_geometry_leaf_local(&candidate); const double d = seconds_now();
        after += d - c;
    }
    FILE* report = fopen(argv[10], "wb"); assert(report);
    fprintf(report, "{\"rounds\":%u,\"reference_seconds\":%.9f,\"local_seconds\":%.9f,\"full_state_cases\":5,\"clock\":\"%s\"}\n", rounds, before, after,
#ifdef _WIN32
            "Windows QPC wall time"
#else
            "POSIX process CPU time"
#endif
    );
    fclose(report);
    return 0;
}
