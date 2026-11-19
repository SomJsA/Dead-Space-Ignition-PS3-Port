/* Synthetic VM model shared by independent CPU/GPU packet oracles. */
#ifndef IGNITION_VERTEX_PACKET_CORPUS_H
#define IGNITION_VERTEX_PACKET_CORPUS_H
#include "rsx_vertex_packet.h"
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define PACKET_BANK_BYTES 262144u
#define PACKET_PAGE_BYTES 4096u
typedef struct packet_corpus {
    rsx_state state;
    u8* memory;
    u8 inline_data[4128];
    u32 pages[2][PACKET_BANK_BYTES / PACKET_PAGE_BYTES];
    u32 indices[65];
    u32 count, mask;
    int direct, force_failure;
    u64 reads, source_bytes;
} packet_corpus;
static packet_corpus* packet_active;
static u64 packet_random_state = 0x87b95a340e26fc1dull;
static u32 packet_random(void) {
    packet_random_state ^= packet_random_state << 13;
    packet_random_state ^= packet_random_state >> 7;
    packet_random_state ^= packet_random_state << 17;
    return (u32)packet_random_state;
}

#ifdef __cplusplus
extern "C" {
#endif
u8* vm_base;
u32 cellGcmResolveLocated(int local, u32 offset) {
    if (packet_active->direct) return offset;
    offset &= PACKET_BANK_BYTES - 1;
    return (local ? 0 : PACKET_BANK_BYTES) +
        packet_active->pages[local ? 1 : 0][offset / PACKET_PAGE_BYTES] * PACKET_PAGE_BYTES + offset % PACKET_PAGE_BYTES;
}
u32 cellGcmResolveOffset(u32 offset) { return cellGcmResolveLocated(0, offset); }
#ifdef __cplusplus
}
#endif

static int packet_corpus_init(packet_corpus* ctx) {
    memset(ctx, 0, sizeof *ctx);
    ctx->memory = (u8*)malloc(PACKET_BANK_BYTES * 2 + 64);
    if (!ctx->memory) return 0;
    for (u32 i = 0; i < PACKET_BANK_BYTES * 2 + 64; ++i) ctx->memory[i] = (u8)packet_random();
    for (u32 i = 0; i < sizeof ctx->inline_data; ++i) ctx->inline_data[i] = (u8)packet_random();
    packet_active = ctx; vm_base = ctx->memory;
    return 1;
}

static int packet_corpus_read(void* user, int location, u64 offset, u32 bytes, void* destination) {
    packet_corpus* ctx = (packet_corpus*)user;
    ++ctx->reads; ctx->source_bytes += bytes;
    if (ctx->force_failure) return 0;
    if (location == 2) {
        const u64 declared = (u64)ctx->state.inline_word_count * 4;
        if (offset > declared || bytes > declared - offset || offset + bytes > sizeof ctx->inline_data) return 0;
        memcpy(destination, ctx->inline_data + (size_t)offset, bytes);
        return 1;
    }
    if (location < 0 || location > 1 || offset > PACKET_BANK_BYTES || bytes > PACKET_BANK_BYTES - offset) return 0;
    const u32 physical = cellGcmResolveLocated(location, (u32)offset);
    /* A disjoint logical-page walk would differ from legacy per-element
     * resolved-pointer reads. Certify the entire span as contiguous instead. */
    for (u64 page = (offset / PACKET_PAGE_BYTES + 1) * PACKET_PAGE_BYTES; page < offset + bytes; page += PACKET_PAGE_BYTES)
        if (cellGcmResolveLocated(location, (u32)page) != physical + page - offset) return 0;
    memcpy(destination, ctx->memory + physical, bytes);
    return 1;
}

static void packet_corpus_draw(packet_corpus* ctx, u32 draw) {
    memset(&ctx->state, 0, sizeof ctx->state);
    ctx->direct = ctx->force_failure = 0; ctx->reads = ctx->source_bytes = 0;
    packet_active = ctx; vm_base = draw % 23 ? ctx->memory : NULL;
    for (u32 location = 0; location < 2; ++location)
        for (u32 page = 0; page < PACKET_BANK_BYTES / PACKET_PAGE_BYTES; ++page) ctx->pages[location][page] = page;
    if (draw % 11 == 0) { ctx->pages[0][1] = 3; ctx->pages[0][3] = 1; }
    ctx->state.inline_active = draw % 4 == 0;
    ctx->state.inline_vertex_data = ctx->inline_data;
    ctx->state.inline_word_capacity = 1032;
    ctx->state.inline_word_count = draw % 9 ? 1024 : 16;
    const u32 inline_strides[] = {0, 1, 8, 16, 64};
    ctx->state.inline_stride = inline_strides[draw % 5];
    ctx->state.frequency_divider_op = packet_random();
    const u32 frequencies[] = {0, 1, 2, 3, 7, 31, 65535};
    for (u32 slot = 0; slot < 16; ++slot) {
        u32 defaults[4] = {packet_random(),packet_random(),packet_random(),packet_random()};
        if (slot % 5 == 0) { defaults[0] = 0x7f800001u; defaults[3] = 0x80000000u; }
        memcpy(ctx->state.vertex_data4f[slot], defaults, sizeof defaults);
        rsx_vertex_attrib* a = &ctx->state.vertex_attribs[slot];
        a->enabled = packet_random() % 5 != 0;
        a->type = packet_random() % 12; a->size = packet_random() % 8;
        a->stride = draw % 19 ? packet_random() % 32 + 1 : 0;
        a->offset = (slot * 8192 + packet_random() % 64) | (packet_random() & 1 ? 0x80000000u : 0);
        a->frequency = frequencies[packet_random() % 7];
        ctx->state.inline_attrib_offset[slot] = slot * 16 + packet_random() % 4;
    }
    ctx->count = 1 + packet_random() % 65;
    for (u32 k = 0; k < ctx->count; ++k) ctx->indices[k] = packet_random() % 32;
    const u32 masks[] = {0,1,0x8000,0xffff,0x5555,0xaaaa,0xffff00ff};
    ctx->mask = draw % 8 < 7 ? masks[draw % 8] : packet_random();
    if (draw % 17 == 0) {
        ctx->state.inline_active = 0; ctx->state.frequency_divider_op = 0;
        for (u32 slot = 0; slot < 16; ++slot) ctx->state.vertex_attribs[slot].frequency = UINT32_MAX;
        for (u32 k = 0; k < ctx->count; ++k) ctx->indices[k] = UINT32_MAX - k;
    }
}

static void packet_corpus_expected(packet_corpus* ctx, float (*output)[16][4]) {
    ctx->direct = 0;
    for (u32 k = 0; k < ctx->count; ++k) rsx_fetch_vertex_masked(&ctx->state, ctx->indices[k], ctx->mask, output[k]);
}

/* Consume a packet with the old CPU format decoder. Address/frequency logic
 * here is separate from builder span discovery; baseline expected values are
 * always fetched directly from the original VM/state above. */
static int packet_corpus_decode(packet_corpus* ctx, const rsx_vertex_packet* packet,
    const u8* raw, u32 ordinal, float output[16][4]) {
    static rsx_state copied;
    memset(&copied, 0, sizeof copied);
    memcpy(copied.vertex_data4f, packet->defaults, sizeof packet->defaults);
    if (ordinal >= packet->vertex_count) return 0;
    u32 vertex; memcpy(&vertex, raw + packet->index_offset + (size_t)ordinal * 4, 4);
    for (u32 slot = 0; slot < 16; ++slot) {
        const rsx_vertex_packet_attrib* a = &packet->attribs[slot];
        if (!(a->format & RSX_PACKET_FETCH) || ((a->format & RSX_PACKET_INLINE) && vertex > a->max_vertex)) continue;
        u32 element = vertex;
        if (RSX_PACKET_FREQUENCY_MODE(a->format) == 1) element /= a->frequency;
        if (RSX_PACKET_FREQUENCY_MODE(a->format) == 2) element %= a->frequency;
        if (element < a->first_element) return 0;
        const u64 delta = (u64)(element - a->first_element) * a->stride;
        if (delta >= a->source_bytes) return 0;
        rsx_vertex_attrib* target = &copied.vertex_attribs[slot];
        target->enabled = 1; target->stride = target->frequency = 1;
        target->type = RSX_PACKET_TYPE(a->format); target->size = RSX_PACKET_COMPONENTS(a->format);
        target->offset = 0x80000000u | (a->data_offset + (u32)delta);
    }
    u8* original_vm = vm_base;
    ctx->direct = 1; vm_base = (u8*)raw;
    rsx_fetch_vertex_masked(&copied, 0, 0xffff, output);
    ctx->direct = 0; vm_base = original_vm;
    return 1;
}
#endif
