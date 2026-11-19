/* Offline adapter to the actual backend decompilers. No window or GPU state. */
#include "rsx_vp_decompiler.h"
#include "rsx_fp_decompiler.h"
#include "rsx_fp_snapshot.h"

__declspec(dllexport) unsigned rtsc_fp_snapshot(const unsigned char* source,
    unsigned readable, unsigned capacity, unsigned char* destination)
{
    return rsx_fp_snapshot_copy(destination, capacity, source, readable);
}
__declspec(dllexport) unsigned rtsc_fp_size(const unsigned char* source, unsigned readable)
{
    return rsx_fp_program_size(source, readable);
}
__declspec(dllexport) unsigned rtsc_fp_hash(const unsigned char* source, unsigned readable)
{
    return rsx_fp_code_hash(source, readable);
}
__declspec(dllexport) unsigned rtsc_fp_constants(const unsigned char* source, unsigned readable, float* values)
{
    return rsx_fp_extract_consts(source, readable, values, 128);
}

__declspec(dllexport) int rtsc_decompile(unsigned stage, const unsigned char* raw,
    unsigned bytes, unsigned ctrl, unsigned slot, char* out, unsigned capacity)
{
    if (stage == 0) {
        rsx_vp_set_branch_base(slot);
        rsx_vp_set_branch_bits(0);
        if (rsx_vp_program_size_instrs(raw, bytes) * 16 != bytes) return -2;
        return rsx_vp_decompile(raw, bytes, out, capacity);
    }
    if (stage != 1 || rsx_fp_program_size(raw, bytes) != bytes) return -2;
    return rsx_fp_decompile_buffered_ex(raw, bytes, ctrl, 0, out, capacity, 0);
}
