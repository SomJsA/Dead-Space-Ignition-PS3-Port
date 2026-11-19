// Draw descriptors and snapshots are independent of the original live VM/state.
#define RSX_GPU_FORMAT_FUNCTIONS_ONLY 1
#include "gpu-vertex-decode.hlsl"
ByteAddressBuffer packets : register(t0);
ByteAddressBuffer raw_bytes : register(t1);
ByteAddressBuffer jobs : register(t2);
RWByteAddressBuffer output : register(u0);
RWByteAddressBuffer failures : register(u1);
cbuffer Batch : register(b0) { uint job_count, packet_count, raw_count, job_bytes; };

void reject(uint bit) { uint unused; failures.InterlockedOr(0, bit, unused); }
uint4 source_words(uint address) {
    uint aligned = address & ~3u;
    uint shift = (address & 3u) * 8;
    uint4 words = raw_bytes.Load4(aligned);
    if (shift) {
        uint extra = raw_bytes.Load(aligned + 16);
        words = uint4((words.x >> shift) | (words.y << (32 - shift)),
                      (words.y >> shift) | (words.z << (32 - shift)),
                      (words.z >> shift) | (words.w << (32 - shift)),
                      (words.w >> shift) | (extra << (32 - shift)));
    }
    return words;
}

[numthreads(64, 1, 1)]
void main(uint3 tid : SV_DispatchThreadID) {
    uint ordinal = tid.x;
    if (ordinal >= job_count) return;
    if (job_count > job_bytes / 8) { reject(1); return; }
    uint2 job = jobs.Load2(ordinal * 8);
    if (job.x >= packet_count) { reject(2); return; }
    uint base = job.x * 800;
    uint4 header = packets.Load4(base);
    uint4 layout = packets.Load4(base + 16);
    if (header.x != 0x31505652 || header.y != 1 || layout.y > 3) { reject(4); return; }
    if (job.y >= header.z) { reject(8); return; }
    uint bytes = layout.x, raw_base = layout.w;
    if ((raw_base & 3) || (bytes & 3) || raw_base > raw_count || bytes > raw_count - raw_base ||
        (layout.z & 3) || layout.z > bytes || header.z > (bytes - layout.z) / 4) { reject(16); return; }
    uint vertex = raw_bytes.Load(raw_base + layout.z + job.y * 4);
    [loop] for (uint slot = 0; slot < 16; ++slot) {
        uint4 result = packets.Load4(base + 32 + slot * 16);
        uint4 address = packets.Load4(base + 288 + slot * 32);
        uint4 attr = packets.Load4(base + 304 + slot * 32);
        uint flags = attr.x;
        if (flags & 0x10000) {
            if (!(header.w & (1u << slot))) { reject(32); return; }
            uint count = (flags >> 8) & 7, mode = (flags >> 12) & 3, type = flags & 255;
            if (count == 0 || count > 4 || mode > 2 || type == 0 || type > 7 ||
                (mode && !address.w) || ((flags & 0x20000) && mode)) { reject(64); return; }
            if (!(flags & 0x20000) || vertex <= attr.y) {
                uint element = vertex;
                if (mode == 1) element /= address.w;
                else if (mode == 2) element %= address.w;
                uint needed = type == 6 ? 4 : count * ((type == 1 || type == 3 || type == 5) ? 2 : (type == 4 || type == 7) ? 1 : 4);
                // Division-based bounds avoid overflowing stride multiplication.
                if (element < address.y || needed > attr.z || (address.x & 3) ||
                    address.x > bytes || attr.z > bytes - address.x ||
                    bytes - address.x - attr.z < 32) { reject(128); return; }
                if (address.z != 0) {
                    if (element - address.y > (attr.z - needed) / address.z) { reject(128); return; }
                }
                uint delta = (element - address.y) * address.z;
                result = rsx_decode_attribute(source_words(raw_base + address.x + delta), result, uint4(type,count,1,layout.y));
            }
        }
        output.Store4(ordinal * 256 + slot * 16, result);
    }
}
