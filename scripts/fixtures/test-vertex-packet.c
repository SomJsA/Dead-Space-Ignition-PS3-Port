#include <stdio.h>
#include <fenv.h>
#include <limits.h>
#ifdef _WIN32
#include <windows.h>
#endif
#include "vertex-packet-corpus.h"
#define CHECK(x) do { if (!(x)) {fprintf(stderr,"FAIL line=%d expression=%s\n",__LINE__,#x); return 1;} } while(0)
static packet_corpus ctx;
static u8 arena[65536 + 32];
static float expected[65][16][4];
static unsigned long long vertices, packets, fallbacks[7], bytes_copied;

static int differential(int nofreq) {
    const int rounding[] = {FE_TONEAREST,FE_DOWNWARD,FE_UPWARD,FE_TOWARDZERO};
    for (u32 draw = 0; draw < 4096; ++draw) {
        u32 mode = (draw / 4) % 4;
        CHECK(!fesetround(rounding[mode]));
        packet_corpus_draw(&ctx, draw);
        packet_corpus_expected(&ctx, expected);
        memset(arena, 0xa5, sizeof arena);
        rsx_vertex_packet packet;
        rsx_vertex_packet_status status = rsx_vertex_packet_build(&packet, &ctx.state, ctx.indices, ctx.count,
            ctx.mask, mode, nofreq, arena + 16, 65536, packet_corpus_read, &ctx);
        for (u32 i = 0; i < 16; ++i) CHECK(arena[i] == 0xa5 && arena[65536 + 16 + i] == 0xa5);
        if (status != RSX_PACKET_OK) {
            CHECK((unsigned)status < 7); ++fallbacks[status]; CHECK(!packet.magic); continue;
        }
        ++packets; bytes_copied += packet.raw_bytes;
        CHECK(packet.magic == RSX_VERTEX_PACKET_MAGIC && packet.raw_bytes <= 65536 && !(packet.raw_bytes & 3));
        // Later guest/default/index/mapping changes must not alter the owned packet.
        memset(ctx.state.vertex_data4f, 0x3c, sizeof ctx.state.vertex_data4f);
        memset(ctx.indices, 0xff, sizeof ctx.indices);
        ctx.state.inline_vertex_data = NULL;
        for (u32 k = 0; k < 64; ++k) { ctx.memory[k * 257] ^= 0xff; ctx.inline_data[k] ^= 0xff; }
        for (u32 page = 0; page < PACKET_BANK_BYTES / PACKET_PAGE_BYTES; ++page) ctx.pages[0][page] = 0;
        for (u32 k = 0; k < packet.vertex_count; ++k) {
            float actual[16][4];
            CHECK(packet_corpus_decode(&ctx, &packet, arena + 16, k, actual));
            if (memcmp(actual, expected[k], sizeof actual)) {
                fprintf(stderr,"DIFF draw=%u ordinal=%u round=%u nofreq=%d\n",draw,k,mode,nofreq);
                for (u32 a=0;a<16;++a) if(memcmp(actual[a],expected[k][a],16))
                    fprintf(stderr," attribute=%u format=%08x\n",a,packet.attribs[a].format);
                return 1;
            }
            ++vertices;
        }
    }
    CHECK(!fesetround(FE_TONEAREST));
    CHECK(packets > 2000 && vertices > 50000);
    return 0;
}

static int rejected_boundaries(void) {
    packet_corpus_draw(&ctx, 1); vm_base = ctx.memory;
    memset(ctx.state.vertex_attribs,0,sizeof ctx.state.vertex_attribs);
    rsx_vertex_attrib* a = &ctx.state.vertex_attribs[0];
    a->enabled=1;a->type=2;a->size=4;a->stride=16;a->frequency=1;a->offset=0x80000000u;
    ctx.state.inline_active=0;ctx.state.frequency_divider_op=0;ctx.indices[0]=0;
    rsx_vertex_packet p;
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,1,1,0,0,arena,19,packet_corpus_read,&ctx)==RSX_PACKET_CAPACITY && !p.magic);
    memset(arena,0xa5,sizeof arena);
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,1,1,0,0,arena,52,packet_corpus_read,&ctx)==RSX_PACKET_OK);
    CHECK(p.raw_bytes==52 && arena[52]==0xa5);
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,1,1,0,0,arena,51,packet_corpus_read,&ctx)==RSX_PACKET_CAPACITY && !p.magic);
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,UINT32_MAX,1,0,0,arena,64,packet_corpus_read,&ctx)==RSX_PACKET_CAPACITY);
    ctx.indices[0]=UINT32_MAX;
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,1,1,0,0,arena,65536,packet_corpus_read,&ctx)==RSX_PACKET_ADDRESS_WRAP && !p.magic);
    ctx.indices[0]=0;ctx.force_failure=1;
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,1,1,0,0,arena,65536,packet_corpus_read,&ctx)==RSX_PACKET_READ_FAILED && !p.magic);
    ctx.force_failure=0;a->offset=0x80000000u|(PACKET_PAGE_BYTES-8);ctx.indices[1]=1;
    ctx.pages[0][1]=3;ctx.pages[0][3]=1;
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,2,1,0,0,arena,65536,packet_corpus_read,&ctx)==RSX_PACKET_READ_FAILED && !p.magic);
    ctx.state.inline_active=1;ctx.state.inline_vertex_data=ctx.inline_data;
    ctx.state.inline_word_count=1;ctx.state.inline_attrib_offset[0]=1;
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,1,1,0,0,arena,65536,packet_corpus_read,&ctx)==RSX_PACKET_INLINE_TAIL && !p.magic);
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,NULL,0,1,0,0,NULL,0,NULL,NULL)==RSX_PACKET_OK && p.vertex_count==0 && !p.raw_bytes);
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,ctx.indices,1,1,4,0,arena,65536,packet_corpus_read,&ctx)==RSX_PACKET_INVALID);
    CHECK(!strcmp(rsx_vertex_packet_status_name((rsx_vertex_packet_status)-1),"unknown"));
    // Source index aliases the output arena: memmove + owned-index consumption.
    ctx.state.inline_active=0;a->offset=0x80000000u;a->stride=16;ctx.indices[0]=1;
    memcpy(arena+8,ctx.indices,4);
    CHECK(rsx_vertex_packet_build(&p,&ctx.state,(const u32*)(arena+8),1,1,0,0,arena,65536,packet_corpus_read,&ctx)==RSX_PACKET_OK);
    u32 copied;memcpy(&copied,arena,4);CHECK(copied==1);
    return 0;
}

int main(int argc, char** argv) {
    if(argc>2 || (argc==2 && strcmp(argv[1],"--nofreq"))){fprintf(stderr,"usage: vertex-packet-oracle [--nofreq]\n");return 2;}
    const int nofreq = argc == 2 && !strcmp(argv[1],"--nofreq");
#ifdef _WIN32
    /* The reference uses CRT getenv, not GetEnvironmentVariable. */
    CHECK(!_putenv_s("VP_NOFREQ",nofreq?"1":""));
    CHECK(!_putenv_s("VTX_TYPEDBG",""));
#else
    if(nofreq)setenv("VP_NOFREQ","1",1);else unsetenv("VP_NOFREQ");
#endif
    CHECK(packet_corpus_init(&ctx));
    CHECK(!differential(nofreq));CHECK(!rejected_boundaries());
    printf("{\"kind\":\"CPU vertex packet differential oracle\",\"draws\":4096,\"packets\":%llu,\"vertices\":%llu,\"components\":%llu,\"raw_bytes\":%llu,\"nofreq\":%s,\"bit_differences\":0,\"fallback_capacity\":%llu,\"fallback_address_wrap\":%llu,\"fallback_inline_tail\":%llu,\"fallback_read_failed\":%llu,\"boundary_cases_passed\":true,\"owned_snapshot_mutation_test\":true,\"noncontiguous_io_rejected\":true,\"exact_capacity_checked\":true,\"gameplay_performance_validated\":false}\n",
        packets,vertices,vertices*64,bytes_copied,nofreq?"true":"false",fallbacks[RSX_PACKET_CAPACITY],fallbacks[RSX_PACKET_ADDRESS_WRAP],fallbacks[RSX_PACKET_INLINE_TAIL],fallbacks[RSX_PACKET_READ_FAILED]);
    free(ctx.memory);return 0;
}
