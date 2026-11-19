/* Pure interpreter replay of a native snapshot, no game or rendering process. */
#define main unused_sdk_handoff_main
#include "test_spu_interpreter_handoff.c"
#undef main
#include <time.h>
extern uint64_t g_spu_interp_steps;

static void read_file(const char* name, void* data, size_t size) {
    FILE* file = fopen(name, "rb");
    assert(file && fread(data, 1, size, file) == size && fgetc(file) == EOF);
    fclose(file);
}
static void write_file(const char* prefix, const char* suffix, const void* data, size_t size) {
    char path[4096];
    assert(snprintf(path, sizeof path, "%s%s", prefix, suffix) < (int)sizeof path);
    FILE* file = fopen(path, "wb");
    assert(file && fwrite(data, 1, size, file) == size);
    assert(!fclose(file));
}
int main(int argc, char** argv) {
    assert(argc == 7);
    spu_context_init(&ctx, 0);
    read_file(argv[1], ctx.ls, SPU_LS_SIZE);
    read_file(argv[2], ctx.gpr, sizeof ctx.gpr);
    ctx.image_id = -1;
    ctx.status = SPU_STATUS_RUNNING;
    const uint32_t start = strtoul(argv[3], NULL, 0), stop = strtoul(argv[4], NULL, 0);
    const clock_t begin = clock();
    const uint32_t returned = spu_interp_run_until(&ctx, start, stop);
    const double seconds = (double)(clock() - begin) / CLOCKS_PER_SEC;
    assert(returned == stop && ctx.pc == stop && ctx.status == SPU_STATUS_RUNNING);
    write_file(argv[5], ".ls.bin", ctx.ls, SPU_LS_SIZE);
    write_file(argv[5], ".gpr.bin", ctx.gpr, sizeof ctx.gpr);
    FILE* report = fopen(argv[6], "w");
    assert(report);
    fprintf(report, "{\"returned\":%u,\"status\":%u,\"steps\":%llu,\"cpu_seconds\":%.9f}\n",
            returned, ctx.status, (unsigned long long)g_spu_interp_steps, seconds);
    fclose(report);
    return 0;
}
