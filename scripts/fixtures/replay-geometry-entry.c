/* Replay a native LS/GPR snapshot through the interpreter and the extra lift.
 * Reuse the SDK's CPU-only link boundaries; any unexpected external I/O aborts.
 */
#define main unused_sdk_handoff_main
#include "test_spu_interpreter_handoff.c"
#undef main
#include <stdlib.h>

extern void dsign_geometry_extra_spu_recomp_register(void);
extern void dsign_geometry_extra_spu_func_0000BC0C(spu_context*);
extern void dsign_geometry_extra_spu_func_0000BC44(spu_context*);

static spu_context seed, reference, lifted;

static void read_exact(const char* path, void* data, size_t size) {
    FILE* file = fopen(path, "rb");
    assert(file && fread(data, 1, size, file) == size && fgetc(file) == EOF);
    fclose(file);
}

static unsigned differences(const void* a, const void* b, size_t size) {
    const unsigned char* x = a;
    const unsigned char* y = b;
    unsigned count = 0;
    for (size_t i = 0; i < size; ++i) count += x[i] != y[i];
    return count;
}

int main(int argc, char** argv) {
    assert(argc == 6);
    const uint32_t initial = (uint32_t)strtoul(argv[3], NULL, 0);
    const uint32_t entry_pc = (uint32_t)strtoul(argv[4], NULL, 0);
    const uint32_t return_pc = (uint32_t)strtoul(argv[5], NULL, 0);
    assert(entry_pc == 0xBC0C || entry_pc == 0xBC44);
    spu_context_init(&seed, 0);
    read_exact(argv[1], seed.ls, SPU_LS_SIZE);
    read_exact(argv[2], seed.gpr, sizeof seed.gpr);
    seed.image_id = -1; /* pure interpretation, without registry substitution */
    seed.status = SPU_STATUS_RUNNING;
    if (entry_pc != initial)
        assert(spu_interp_run_until(&seed, initial, entry_pc) == entry_pc);
    spu_context_init(&reference, 0);
    spu_context_init(&lifted, 0);
    assert(seed.ls != reference.ls && reference.ls != lifted.ls && seed.ls != lifted.ls);
    memcpy(reference.ls, seed.ls, SPU_LS_SIZE);
    memcpy(lifted.ls, seed.ls, SPU_LS_SIZE);
    memcpy(reference.gpr, seed.gpr, sizeof seed.gpr);
    memcpy(lifted.gpr, seed.gpr, sizeof seed.gpr);
    reference.image_id = -1;
    reference.status = SPU_STATUS_RUNNING;
    assert(spu_interp_run_until(&reference, entry_pc, return_pc) == return_pc);
    assert(reference.status == SPU_STATUS_RUNNING);

    lifted.image_id = 202;
    lifted.status = SPU_STATUS_RUNNING;
    lifted.host_depth = 1; /* explicit caller owns return_pc */
    lifted.steps = 1;
    lifted.pc = entry_pc;
    spu_begin_image(202);
    dsign_geometry_extra_spu_recomp_register();
    void (*next)(spu_context*) = entry_pc == 0xBC0C
        ? dsign_geometry_extra_spu_func_0000BC0C : dsign_geometry_extra_spu_func_0000BC44;
    unsigned transfers = 0;
    while (next) {
        assert(++transfers < 10000);
        g_spu_trampoline_fn = NULL;
        next(&lifted);
        if ((lifted.pc & SPU_LS_MASK) == return_pc) break;
        next = g_spu_trampoline_fn;
    }
    assert((lifted.pc & SPU_LS_MASK) == return_pc);
    const unsigned regs = differences(reference.gpr, lifted.gpr, sizeof lifted.gpr);
    const unsigned local = differences(reference.ls, lifted.ls, SPU_LS_SIZE);
    printf("{\"entry\":%u,\"return\":%u,\"register_byte_differences\":%u,"
           "\"local_store_byte_differences\":%u,\"transfers\":%u}\n",
           entry_pc, return_pc, regs, local, transfers);
    return regs || local ? 1 : 0;
}
