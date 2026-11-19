#include "movie_overlay.h"
#include "movie_cues.hpp"
#include "rsx_rgba_overlay.h"
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <vector>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <bcrypt.h>
#pragma comment(lib,"bcrypt.lib")

extern "C" uint8_t* vm_base;
struct MovieOverlayState {
    std::vector<uint8_t> bytes;
    std::vector<ignition::MovieCue> cues;
    uint64_t last_key=0;
};

static bool verified_elf(const char* path)
{
    std::ifstream stream(path,std::ios::binary);
    if (!stream) return false;
    BCRYPT_ALG_HANDLE algorithm=nullptr;
    BCRYPT_HASH_HANDLE hash=nullptr;
    DWORD length=0, copied=0;
    bool ok=false;
    if (BCryptOpenAlgorithmProvider(&algorithm,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0) return false;
    struct AlgorithmOwner {
        BCRYPT_ALG_HANDLE value;
        ~AlgorithmOwner() { BCryptCloseAlgorithmProvider(value,0); }
    } owner{algorithm};
    if (BCryptGetProperty(algorithm,BCRYPT_OBJECT_LENGTH,reinterpret_cast<PUCHAR>(&length),sizeof length,&copied,0)>=0) {
        std::vector<uint8_t> object(length);
        if (BCryptCreateHash(algorithm,&hash,object.data(),length,nullptr,0,0)>=0) {
            char block[65536];
            ok=true;
            while (stream) {
                stream.read(block,sizeof block);
                if (stream.gcount() && BCryptHashData(hash,reinterpret_cast<PUCHAR>(block),static_cast<ULONG>(stream.gcount()),0)<0) {ok=false;break;}
            }
            std::array<uint8_t,32> digest{};
            if (stream.bad() || BCryptFinishHash(hash,digest.data(),static_cast<ULONG>(digest.size()),0)<0 || digest!=ignition::movie_elf_sha) ok=false;
            BCryptDestroyHash(hash);
        }
    }
    return ok;
}

static uint32_t guest_be32(uint32_t address)
{
    const volatile uint8_t* p=vm_base+address;
    return uint32_t(p[0])<<24 | uint32_t(p[1])<<16 | uint32_t(p[2])<<8 | uint32_t(p[3]);
}

static uint8_t guest_byte(uint32_t address)
{
    return *static_cast<volatile uint8_t*>(vm_base+address);
}

static int movie_overlay(void* user,uint32_t width,uint32_t height,rsx_rgba_overlay_view* view)
{
    auto& state=*static_cast<MovieOverlayState*>(user);
    const ignition::MovieCue* cue=nullptr;
    if (vm_base && guest_be32(0x0027c408)==0x002c6f10 && guest_byte(0x002c6f18)==1) {
        uint32_t handle=guest_be32(0x002c6f1c);
        if (handle>=0x10000 && uint64_t(handle)+0x80<=0x20000000) {
            uint32_t completed_before=guest_be32(handle+16);
            ignition::MovieCueState movie{};
            movie.active=true;
            const uint32_t offsets[6]={0,4,8,20,24,40};
            for (size_t i=0;i<6;i++) movie.signature[i]=guest_be32(handle+offsets[i]);
            movie.frame_number=guest_be32(handle+12);
            movie.previous_frame_number=guest_be32(handle+16);
            /* Manager identity is checked again to avoid using a closing or
             * replaced decoder. Native main memory remains mapped; no writes. */
            if (guest_byte(0x002c6f18)==1 && guest_be32(0x002c6f1c)==handle &&
                completed_before==movie.previous_frame_number && guest_be32(handle+16)==movie.previous_frame_number)
                cue=ignition::select_movie_cue(state.cues,movie);
        }
    }
    uint64_t key=cue ? cue->key : 0;
    if (key!=state.last_key) {
        fprintf(stderr,"[IGNITION-MOVIE-CUE] key=%llu\n",static_cast<unsigned long long>(key));
        state.last_key=key;
    }
    if (!cue) return 0;
    view->key=cue->key;view->rgba=cue->rgba;
    view->width=cue->width;view->height=cue->height;
    view->x=float(cue->x)*width/cue->signature[0];
    view->y=float(cue->y)*height/cue->signature[1];
    view->draw_width=float(cue->width)*width/cue->signature[0];
    view->draw_height=float(cue->height)*height/cue->signature[1];
    return 1;
}

void ignition_movie_overlay_install(const char* elf_path)
{
    const char* path=std::getenv("DSIGN_MOVIE_CUE_FILE");
    if (!path || !*path) return;
    try {
        const char* persistent=std::getenv("D3D12_PERSIST_DISPLAY");
        if (!persistent || std::strcmp(persistent,"1")) throw std::runtime_error("requires persistent native display compositing");
        if (!verified_elf(elf_path)) throw std::runtime_error("original EBOOT SHA differs");
        auto owned=std::make_unique<MovieOverlayState>();
        std::ifstream input(path,std::ios::binary|std::ios::ate);
        if (!input) throw std::runtime_error("cue sidecar missing");
        auto size=input.tellg();
        if (size<64 || size>64*1024*1024) throw std::runtime_error("cue sidecar length unsupported");
        owned->bytes.resize(static_cast<size_t>(size));
        input.seekg(0);
        input.read(reinterpret_cast<char*>(owned->bytes.data()),size);
        if (!input) throw std::runtime_error("cue sidecar truncated");
        const char* draft=std::getenv("DSIGN_MOVIE_CUE_ALLOW_DRAFT");
        const char* synthetic=std::getenv("DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC");
        if (!ignition::parse_movie_cues(owned->bytes.data(),owned->bytes.size(),draft && !std::strcmp(draft,"1"),
            synthetic && !std::strcmp(synthetic,"1"),owned->cues)) throw std::runtime_error("cue identity, bounds, flags or timing invalid");
        /* The runner exits while its frame thread can still be alive. Keep the
         * bounded immutable backing bytes process-owned, rather than running a
         * static vector destructor before Windows terminates that thread.
         * Installation is once, before thread creation; the OS reclaims this
         * state at process termination, after all providers stop executing. */
        auto* state=owned.release();
        rsx_rgba_overlay_set_provider(movie_overlay,state);
        fprintf(stderr,"[IGNITION-MOVIE-CUE] loaded %zu immutable cues from %s\n",state->cues.size(),path);
    } catch (const std::exception& error) {
        fprintf(stderr,"[IGNITION-MOVIE-CUE] disabled: %s\n",error.what());
    }
}
#else
void ignition_movie_overlay_install(const char* elf_path) { (void)elf_path; }
#endif
