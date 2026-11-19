#pragma once
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <vector>

namespace ignition {
inline constexpr std::array<uint8_t,32> movie_elf_sha = {
    0x9b,0x91,0x2b,0x56,0x8c,0x10,0x5e,0x18,0xb5,0x1b,0x22,0x19,0x9d,0x4e,0x37,0xa6,
    0x1e,0x98,0x59,0xef,0x7f,0x90,0x3e,0x47,0xfe,0xe4,0xc2,0x80,0x82,0xc4,0xc1,0x40};
inline uint32_t cue_le32(const uint8_t* p) {
    return uint32_t(p[0]) | uint32_t(p[1])<<8 | uint32_t(p[2])<<16 | uint32_t(p[3])<<24;
}
struct MovieCue {
    std::array<uint32_t,6> signature;
    uint32_t first, end, x, y, width, height, flags;
    const uint8_t* rgba;
    uint64_t key;
};
struct MovieCueState {
    bool active;
    std::array<uint32_t,6> signature;
    uint32_t frame_number, previous_frame_number;
};

/* The input buffer stays owned and immutable until the renderer shuts down.
 * Reject unsupported versions, offsets, overlapping payloads/cues and unknown
 * flags before registering any provider. No guest file or memory is modified. */
inline bool parse_movie_cues(const uint8_t* data, size_t size, bool allow_draft,
                             bool allow_synthetic, std::vector<MovieCue>& out) {
    out.clear();
    if (!data || size < 64 || size > 64u*1024*1024 || std::memcmp(data,"IGCUE001",8) ||
        cue_le32(data+8)!=size || cue_le32(data+16)!=64 || cue_le32(data+20)!=64 ||
        std::memcmp(data+32,movie_elf_sha.data(),32)) return false;
    uint32_t count=cue_le32(data+12), blob=cue_le32(data+24), flags=cue_le32(data+28);
    if (!count || count>32 || blob!=64+count*64 || blob>size || flags&~3u ||
        ((flags&1u) && !allow_draft) || ((flags&2u) && !allow_synthetic)) return false;
    std::vector<MovieCue> parsed;
    uint64_t previous_end=blob;
    uint32_t combined_flags=0;
    for (uint32_t i=0;i<count;i++) {
        const uint8_t* p=data+64+i*64;
        MovieCue cue{};
        for (size_t j=0;j<6;j++) cue.signature[j]=cue_le32(p+j*4);
        cue.first=cue_le32(p+24);cue.end=cue_le32(p+28);
        cue.x=cue_le32(p+32);cue.y=cue_le32(p+36);
        cue.width=cue_le32(p+40);cue.height=cue_le32(p+44);
        uint32_t offset=cue_le32(p+48), bytes=cue_le32(p+52);
        cue.flags=cue_le32(p+56);
        if (!cue.signature[0] || !cue.signature[1] || !cue.signature[2] || !cue.signature[3] ||
            !cue.signature[4] || cue.signature[5]<32 || cue.first>=cue.end || cue.end>cue.signature[2] ||
            !cue.width || !cue.height || cue.width>4096 || cue.height>512 ||
            uint64_t(cue.x)+cue.width>cue.signature[0] || uint64_t(cue.y)+cue.height>cue.signature[1] ||
            uint64_t(cue.width)*cue.height*4!=bytes || offset<previous_end || offset%64 ||
            uint64_t(offset)+bytes>size || cue.flags&~3u || cue_le32(p+60)) return false;
        for (const auto& other:parsed)
            if (cue.signature==other.signature && cue.first<other.end && other.first<cue.end) return false;
        previous_end=uint64_t(offset)+bytes;
        combined_flags|=cue.flags;
        cue.rgba=data+offset;cue.key=i+1;
        parsed.push_back(cue);
    }
    if (combined_flags!=flags || previous_end!=size) return false;
    out.swap(parsed);
    return true;
}

inline const MovieCue* select_movie_cue(const std::vector<MovieCue>& cues, const MovieCueState& movie) {
    if (!movie.active || !movie.previous_frame_number || !movie.signature[2] ||
        movie.frame_number<1 || uint64_t(movie.frame_number)>uint64_t(movie.signature[2])+1 ||
        movie.previous_frame_number>movie.signature[2] || movie.previous_frame_number>movie.frame_number) return nullptr;
    /* Two independently frozen final frames matched previous-1. Running
     * asynchronous presentation alignment remains an explicit validation item. */
    uint32_t frame=movie.previous_frame_number-1;
    for (const auto& cue:cues)
        if (cue.signature==movie.signature && frame>=cue.first && frame<cue.end) return &cue;
    return nullptr;
}
}
