// Host shims for the real ppu_hle.cpp unit test. Unexpected guest execution
// aborts rather than fabricating success. Only the ABI TOC save is expected.
#define PPU_NO_INLINE_LOADS
#include "ppu_recomp.h"
#include <cstdlib>
#include <cstring>
extern "C" {
unsigned char* vm_base = nullptr;
uint32_t g_ydkj_real_spurs_ea, g_ydkj_real_taskset_ea;
static unsigned char abi_stack[4096];
void vm_write64(uint64_t address, uint64_t value) {
    if (address+8 > sizeof abi_stack) std::abort();
    std::memcpy(abi_stack+address, &value, 8);
}
void vm_write32(uint64_t, uint32_t) { std::abort(); }
uint32_t vm_read32(uint64_t) { std::abort(); }
uint64_t vm_read64(uint64_t) { std::abort(); }
uint32_t prx_resolve_export(uint32_t) { return 0; }
void ps3_indirect_call(ppu_context*) { std::abort(); }
uint64_t ppu_guest_call(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t,
                        uint64_t, uint64_t, uint64_t, uint64_t) { std::abort(); }
void ppu_prof_stamp(void*, unsigned) {}
uint32_t ppu_prof_resolve_host(void*) { return 0; }
void ppu_dump_guest_stack(ppu_context*, const char*) { std::abort(); }
void ppu_dump_bctrl_ring(uint32_t, const char*) { std::abort(); }
void ppu_guest_callstack(const char*) { std::abort(); }
void ps3_msf(const char*, ...) {}
}
