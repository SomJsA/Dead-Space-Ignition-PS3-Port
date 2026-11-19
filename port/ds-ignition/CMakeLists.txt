cmake_minimum_required(VERSION 3.20)
project(DSIgnitionRecomp
    VERSION 0.1.0
    LANGUAGES C CXX
    DESCRIPTION "Dead Space Ignition (NPUB30269) static recompilation for native PC"
)

# ---------------------------------------------------------------------------
# Standards
# ---------------------------------------------------------------------------
set(CMAKE_C_STANDARD 17)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Prefer Ninja if available
if(NOT CMAKE_GENERATOR MATCHES "Ninja" AND NOT DEFINED ENV{CMAKE_GENERATOR})
    message(STATUS "Tip: use -G Ninja for faster builds")
endif()

# ---------------------------------------------------------------------------
# The two directories this project is built from
# ---------------------------------------------------------------------------
# PS3RECOMP_DIR is the toolkit checkout: include/, runtime/, libs/, tools/.
# RECOMP_DIR is where the lifter's output for THIS game lives. They are
# separate on purpose -- a port keeps its generated code in its own tree and
# points at whatever toolkit checkout it is building against:
#
#   cmake -B build -G Ninja \
#         -DPS3RECOMP_DIR=/path/to/ps3recomp \
#         -DRECOMP_DIR=/path/to/my_game/recompiled
#
if(NOT DEFINED PS3RECOMP_DIR)
    # Default: tools/ps3recomp from this workspace root.
    get_filename_component(PS3RECOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../tools/ps3recomp" ABSOLUTE)
endif()
get_filename_component(PS3RECOMP_DIR "${PS3RECOMP_DIR}" ABSOLUTE)

# Android's SDL2 Java activity and native library are shipped by the APK
# project under android/.  Expose the source tree to the SDK before adding it
# so cellPad/cellAudio and the Vulkan window backend all share one SDL build.
if(ANDROID AND NOT DEFINED PS3RECOMP_SDL2_SOURCE_DIR)
    get_filename_component(PS3RECOMP_SDL2_SOURCE_DIR
        "${CMAKE_CURRENT_SOURCE_DIR}/../../third_party/SDL2" ABSOLUTE)
endif()

set(RECOMP_DIR "${CMAKE_CURRENT_SOURCE_DIR}/recompiled" CACHE PATH
    "Directory holding the lifter's output: ppu_recomp.h and the lifted sources")
get_filename_component(RECOMP_DIR "${RECOMP_DIR}" ABSOLUTE)

message(STATUS "ps3recomp SDK:   ${PS3RECOMP_DIR}")
message(STATUS "Lifted output:   ${RECOMP_DIR}")

if(NOT EXISTS "${RECOMP_DIR}/ppu_recomp.h")
    message(FATAL_ERROR
        "No ppu_recomp.h in ${RECOMP_DIR}.\n"
        "That header and the lifted sources beside it are what "
        "tools/ppu_lifter.py writes. Run the lifter, drop its output there, "
        "or point -DRECOMP_DIR= at wherever it already is.")
endif()

# The lifted translation units. A game's lift is hundreds of generated files,
# so they are globbed rather than listed; re-run CMake after a fresh lift.
file(GLOB RECOMP_SOURCES CONFIGURE_DEPENDS
    "${RECOMP_DIR}/*.c"
    "${RECOMP_DIR}/*.cpp"
)
if(NOT RECOMP_SOURCES)
    message(FATAL_ERROR
        "${RECOMP_DIR} has a ppu_recomp.h but no .c or .cpp beside it. The "
        "lifted functions and the function table live in those; without them "
        "there is nothing to run.")
endif()
list(LENGTH RECOMP_SOURCES RECOMP_SOURCE_COUNT)
message(STATUS "Lifted sources:  ${RECOMP_SOURCE_COUNT} file(s)")

# ---------------------------------------------------------------------------
# ps3recomp runtime library
# ---------------------------------------------------------------------------
# Built from source as a subdirectory rather than imported as a prebuilt
# archive. A static library carries none of its own link requirements, so an
# imported one arrives without SDL2, pthreads, the Metal frameworks or the
# Winsock/XInput imports -- the link then fails on every platform for a
# different reason. add_subdirectory hands all of that over with the target.
add_subdirectory("${PS3RECOMP_DIR}" "${CMAKE_BINARY_DIR}/ps3recomp_sdk"
                 EXCLUDE_FROM_ALL)

option(PORT_PROFILE_RUNTIME "Optimize the runtime while retaining the Debug guest build" OFF)
option(PORT_OPTIMIZE_GUEST "Compile lifted PPU code at O1, including Debug builds" OFF)
option(PORT_SPU_AVX2 "Use AVX2/FMA SPU helpers (requires a compatible host CPU)" OFF)
option(PORT_RSX_VERTEX_SIMD "Benchmark exact SSSE3 packed vertex decode" OFF)
option(PORT_RSX_VERTEX_PACKED_SIMD "Research strict-FP packed UB/S1 normalization; requires vertex SIMD" OFF)
option(PORT_RSX_SMALL_INDEX_SET "Unvalidated small-index-set research prototype" OFF)
option(PORT_RSX_PACKET_CAPTURE "Bounded real-draw snapshot diagnostics; invalidates performance timings" OFF)
option(PORT_RSX_FRAME_LINEAGE "Bounded frame provenance diagnostics; invalidates performance timings" OFF)
option(PORT_RSX_FIFO_KICK_WAIT "Research: wake the port polling loop through the existing FIFO kick event" OFF)
if(PORT_RSX_FIFO_KICK_WAIT)
    if(NOT WIN32)
        message(FATAL_ERROR "FIFO kick wait research requires Windows")
    endif()
    set_property(SOURCE main.cpp APPEND PROPERTY COMPILE_DEFINITIONS RSX_FIFO_KICK_WAIT=1)
endif()
if(PORT_RSX_FRAME_LINEAGE)
    if(NOT WIN32)
        message(FATAL_ERROR "Frame lineage observer requires the Windows D3D12 backend")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/libs/video/rsx_d3d12_backend.c"
                 "${PS3RECOMP_DIR}/libs/video/cellGcmSys.c"
                 "${PS3RECOMP_DIR}/runtime/syscalls/sys_timer.c"
                 TARGET_DIRECTORY ps3recomp_runtime APPEND PROPERTY COMPILE_DEFINITIONS RSX_FRAME_LINEAGE=1)
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/syscalls/sys_timer.c"
                 TARGET_DIRECTORY ps3recomp_runtime APPEND PROPERTY INCLUDE_DIRECTORIES "${PS3RECOMP_DIR}/libs/video")
    # sysprx is an INTERFACE source compiled with this port's generated context
    # in the executable directory, not in ps3recomp_runtime's directory.
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/ppu/ppu_sysprx.cpp" APPEND PROPERTY COMPILE_DEFINITIONS RSX_FRAME_LINEAGE=1)
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/ppu/ppu_sysprx.cpp" APPEND PROPERTY INCLUDE_DIRECTORIES "${PS3RECOMP_DIR}/libs/video")
    set_property(SOURCE main.cpp APPEND PROPERTY COMPILE_DEFINITIONS RSX_FRAME_LINEAGE=1)
    set_property(SOURCE main.cpp APPEND PROPERTY INCLUDE_DIRECTORIES "${PS3RECOMP_DIR}/libs/video")
endif()
option(PORT_RSX_VERTEX_COMPUTE "Experimental owned vertex snapshots and D3D12 compute; not a play release" OFF)
if(PORT_RSX_VERTEX_COMPUTE)
    if(NOT WIN32)
        message(FATAL_ERROR "The vertex compute experiment requires D3D12 on Windows")
    endif()
    set(_vertex_shader_dir "${CMAKE_CURRENT_SOURCE_DIR}/../../scripts/fixtures")
    file(READ "${_vertex_shader_dir}/gpu-vertex-decode.hlsl" _vertex_formats)
    file(READ "${_vertex_shader_dir}/gpu-vertex-packet.hlsl" _vertex_packet)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${_vertex_shader_dir}/gpu-vertex-decode.hlsl" "${_vertex_shader_dir}/gpu-vertex-packet.hlsl")
    string(REPLACE "#include \"gpu-vertex-decode.hlsl\"" "${_vertex_formats}" _vertex_shader "${_vertex_packet}")
    string(SHA256 _vertex_shader_hash "${_vertex_shader}")
    string(REPLACE "\\" "\\\\" _vertex_shader "${_vertex_shader}")
    string(REPLACE "\"" "\\\"" _vertex_shader "${_vertex_shader}")
    string(REPLACE "\r" "" _vertex_shader "${_vertex_shader}")
    string(REPLACE "\n" "\\n\"\n\"" _vertex_shader "${_vertex_shader}")
    file(GENERATE OUTPUT "${CMAKE_BINARY_DIR}/rsx_vertex_compute_shader.h" CONTENT
        "/* Generated from the frozen research HLSL, never loaded from cwd. */\n#define VCOMP_SHADER_SHA256 \"${_vertex_shader_hash}\"\nstatic const char s_vcomp_shader_source[] = \"${_vertex_shader}\";\n")
    target_include_directories(ps3recomp_runtime PRIVATE "${CMAKE_BINARY_DIR}")
    set_property(SOURCE "${PS3RECOMP_DIR}/libs/video/rsx_d3d12_backend.c"
                 TARGET_DIRECTORY ps3recomp_runtime APPEND PROPERTY COMPILE_DEFINITIONS RSX_VERTEX_COMPUTE=1)
endif()
if(PORT_RSX_PACKET_CAPTURE)
    set_property(SOURCE "${PS3RECOMP_DIR}/libs/video/rsx_d3d12_backend.c"
                 "${PS3RECOMP_DIR}/libs/video/rsx_vertex_packet_capture.c"
                 TARGET_DIRECTORY ps3recomp_runtime APPEND PROPERTY COMPILE_DEFINITIONS RSX_VERTEX_PACKET_CAPTURE=1)
endif()
if(PORT_RSX_SMALL_INDEX_SET)
    set_property(SOURCE "${PS3RECOMP_DIR}/libs/video/rsx_d3d12_backend.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS RSX_INDEX_SMALL_SET_EXPERIMENT=1)
endif()
if(PORT_RSX_VERTEX_SIMD)
    if(NOT CMAKE_C_COMPILER_ID MATCHES "Clang|GNU")
        message(FATAL_ERROR "SSSE3 vertex experiment requires the validated Clang/GNU toolchain")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/libs/video/rsx_vertex_fetch.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_OPTIONS -mssse3)
    set_property(SOURCE "${PS3RECOMP_DIR}/libs/video/rsx_vertex_fetch.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS RSX_VERTEX_FETCH_SIMD=1)
endif()
if(PORT_RSX_VERTEX_PACKED_SIMD)
    if(NOT PORT_RSX_VERTEX_SIMD OR NOT CMAKE_C_COMPILER_ID MATCHES "Clang")
        message(FATAL_ERROR "Packed normalization requires the validated Clang vertex SIMD build")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/libs/video/rsx_vertex_fetch.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS RSX_VERTEX_PACKED_SIMD=1)
endif()
option(PORT_SPU_AVX512_RZ "Use AVX-512 embedded RTZ SPU helpers (compatible CPU required)" OFF)
option(PORT_SPU_RUNTIME_SIMD "Use selected SPU SIMD helpers in runtime interpreter/channels too" OFF)
option(PORT_SPU_SHUFB_HOST_ORDER "Experimental exact SSE4.1 shuffle without byte-order round trips" OFF)
option(PORT_SPU_LS_SIMD "Use SSSE3 byte-shuffle local-store quadword loads/stores" OFF)
if(PORT_SPU_SHUFB_HOST_ORDER AND (NOT PORT_SPU_AVX2 OR NOT PORT_SPU_RUNTIME_SIMD))
    message(FATAL_ERROR "Host-order shuffle experiment requires the AVX2 and runtime SIMD configurations")
endif()
option(PORT_SPU_X86_FLOAT_RZ "Experiment with scoped x86 SPU round-toward-zero float helpers" OFF)
option(PORT_SPU_X86_FLOAT_RZ_FORCE "Private candidate: assume the scoped x86 RZ mode is always active" OFF)
option(PORT_PERF_O3 "Compile the runtime target at O3 for performance experiments" OFF)
option(PORT_PERF_LTO "Use whole-program LTO for performance experiments" OFF)
option(PORT_PERF_PGO_GENERATE "Instrument runtime and lifted code for LLVM PGO" OFF)
option(PORT_PERF_PGO_USE "Optimize runtime and lifted code with an LLVM PGO profile" OFF)
option(PORT_PERF_PGO_USE_PPU "Optimize only lifted PPU code with an LLVM PGO profile" OFF)
option(PORT_PERF_NATIVE_ARCH "Compile runtime and lifted code for the host CPU (-march=native)" OFF)
option(PORT_PPU_PROFILING "Retain PPU callsite profiler breadcrumbs in HLE/syscall dispatch" ON)
set(PORT_PERF_MARCH "" CACHE STRING "Compile runtime and lifted code for an explicit LLVM -march value")
if(PORT_PERF_NATIVE_ARCH AND PORT_PERF_MARCH)
    message(FATAL_ERROR "Select either PORT_PERF_NATIVE_ARCH or PORT_PERF_MARCH")
endif()
set(PORT_PERF_PGO_PROFILE "" CACHE FILEPATH "llvm-profdata merged profile for PORT_PERF_PGO_USE")
if(PORT_PERF_PGO_GENERATE AND (PORT_PERF_PGO_USE OR PORT_PERF_PGO_USE_PPU))
    message(FATAL_ERROR "PGO generate and use are separate build modes")
endif()
if((PORT_PERF_PGO_USE OR PORT_PERF_PGO_USE_PPU) AND NOT PORT_PERF_PGO_PROFILE)
    message(FATAL_ERROR "PGO use requires PORT_PERF_PGO_PROFILE")
endif()
if(PORT_PERF_LTO)
    set(CMAKE_INTERPROCEDURAL_OPTIMIZATION ON)
endif()
if(PORT_SPU_X86_FLOAT_RZ)
    if(NOT PORT_SPU_AVX2 OR NOT PORT_SPU_RUNTIME_SIMD OR PORT_SPU_AVX512_RZ OR PORT_SPU_VBMI)
        message(FATAL_ERROR "Scoped x86 float mode requires AVX2 runtime SIMD without AVX-512/VBMI")
    endif()
    if(NOT CMAKE_C_COMPILER_ID MATCHES "Clang|GNU")
        message(FATAL_ERROR "Scoped x86 float mode requires the validated Clang/GNU toolchain")
    endif()
    foreach(unit IN ITEMS spu_interp.c spu_channels.c)
        set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/${unit}" TARGET_DIRECTORY ps3recomp_runtime
                     APPEND PROPERTY COMPILE_DEFINITIONS SPU_X86_FLOAT_RZ=1)
        if(PORT_SPU_X86_FLOAT_RZ_FORCE)
            set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/${unit}" TARGET_DIRECTORY ps3recomp_runtime
                         APPEND PROPERTY COMPILE_DEFINITIONS SPU_X86_FLOAT_RZ_FORCE=1)
        endif()
    endforeach()
endif()
if(PORT_SPU_X86_FLOAT_RZ_FORCE AND NOT PORT_SPU_X86_FLOAT_RZ)
    message(FATAL_ERROR "Forced x86 RZ mode requires PORT_SPU_X86_FLOAT_RZ")
endif()
option(PORT_SPU_VBMI "Use exact AVX-512VBMI byte shuffle helpers (compatible CPU required)" OFF)
option(PORT_SPU_VBMI_RUNTIME "Benchmark old/VBMI shuffles using the isolated geometry control" OFF)
option(PORT_SPU_WIDE_REPAIR "Benchmark exact full-range AVX-512 repair through isolated geometry control" OFF)
option(PORT_SPURS_JOB_ENV_CACHE "Benchmark per-worker startup diagnostic config cache" OFF)
option(PORT_SPURS_JOB_DIRECT_STAGE "Benchmark staging jobs directly in context LS" OFF)
option(PORT_SPURS_JOB_LS_SNAPSHOT "Retain completed SPURS job LS for sys_spu_thread_read_ls" ON)
option(PORT_SPURS_JOB_CONTEXT_REUSE "Reuse a zeroed page-backed local store per SPURS worker" OFF)
option(PORT_SPURS_JOB_REUSE_LS_MEMSET "Research: reset reused SPURS LS with memset instead of discard" OFF)
option(PORT_SPU_WORKLOAD_COMPARE_CACHE "Benchmark bounded exact workload byte snapshots" OFF)
option(PORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE "Always enable the exact workload byte snapshot cache" OFF)
option(PORT_PRECISE_GUEST_SLEEP "Benchmark high-resolution waits without changing guest clock" OFF)
if(PORT_PRECISE_GUEST_SLEEP)
    if(NOT WIN32 OR NOT PORT_GEOMETRY_LEAF_REGS)
        message(FATAL_ERROR "Precise sleep comparison requires Windows and isolated geometry control")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/platform/guest_clock.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS GUEST_CLOCK_PRECISE_SLEEP=1)
endif()
if(PORT_SPU_WORKLOAD_COMPARE_CACHE)
    if(NOT PORT_GEOMETRY_LEAF_REGS)
        message(FATAL_ERROR "Workload comparison cache requires the isolated geometry control")
    endif()
    if(PORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE)
        set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spu_workload.c" TARGET_DIRECTORY ps3recomp_runtime
                     APPEND PROPERTY COMPILE_DEFINITIONS SPU_WORKLOAD_COMPARE_CACHE=1 SPU_WORKLOAD_COMPARE_CACHE_RUNTIME=1 SPU_WORKLOAD_COMPARE_CACHE_FORCE=1)
    else()
        set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spu_workload.c" TARGET_DIRECTORY ps3recomp_runtime
                     APPEND PROPERTY COMPILE_DEFINITIONS SPU_WORKLOAD_COMPARE_CACHE=1 SPU_WORKLOAD_COMPARE_CACHE_RUNTIME=1)
    endif()
endif()
if(PORT_SPURS_JOB_DIRECT_STAGE)
    if(NOT PORT_GEOMETRY_LEAF_REGS)
        message(FATAL_ERROR "Direct job staging comparison requires the isolated geometry control")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spurs_job.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS SPURS_JOB_STAGE_DIRECT=1 SPURS_JOB_STAGE_DIRECT_RUNTIME=1)
endif()
if(NOT PORT_SPURS_JOB_LS_SNAPSHOT)
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spurs_job.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS SPURS_JOB_LS_SNAPSHOT=0)
endif()
if(PORT_SPURS_JOB_CONTEXT_REUSE)
    if(NOT WIN32 OR NOT PORT_GEOMETRY_LEAF_REGS)
        message(FATAL_ERROR "SPURS job context reuse requires Windows and the isolated geometry control")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spurs_job.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS SPURS_JOB_CONTEXT_REUSE=1)
endif()
if(PORT_SPURS_JOB_REUSE_LS_MEMSET)
    if(NOT PORT_SPURS_JOB_CONTEXT_REUSE OR NOT PORT_SPURS_JOB_LS_SNAPSHOT)
        message(FATAL_ERROR "SPURS memset reset requires context reuse and completed LS snapshots")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spurs_job.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS SPURS_JOB_REUSE_LS_MEMSET=1)
endif()
if(PORT_SPURS_JOB_ENV_CACHE)
    if(NOT PORT_GEOMETRY_LEAF_REGS)
        message(FATAL_ERROR "Job environment cache comparison requires the isolated geometry control")
    endif()
    set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spurs_job.c" TARGET_DIRECTORY ps3recomp_runtime
                 APPEND PROPERTY COMPILE_DEFINITIONS SPURS_JOB_ENV_CACHE=1 SPURS_JOB_ENV_CACHE_RUNTIME=1)
endif()
if(PORT_SPU_WIDE_REPAIR AND (NOT PORT_SPU_AVX512_RZ OR NOT PORT_GEOMETRY_LEAF_REGS))
    message(FATAL_ERROR "Wide SPU repair requires AVX-512 RTZ and the isolated geometry control")
endif()
if(PORT_SPU_VBMI_RUNTIME AND (NOT PORT_SPU_VBMI OR NOT PORT_GEOMETRY_LEAF_REGS))
    message(FATAL_ERROR "Runtime VBMI comparison requires VBMI and the isolated geometry control")
endif()
if(PORT_PERF_O3)
    if(CMAKE_C_COMPILER_ID STREQUAL "Clang" AND CMAKE_C_COMPILER_FRONTEND_VARIANT STREQUAL "MSVC")
        # Bare -O3 is unused by clang-cl. CL /O2 already selects LLVM O3 in
        # optimized configs, but Debug /Od would otherwise remain at O0.
        target_compile_options(ps3recomp_runtime PRIVATE /clang:-O3)
    elseif(CMAKE_C_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(ps3recomp_runtime PRIVATE -O3)
    elseif(MSVC)
        target_compile_options(ps3recomp_runtime PRIVATE /O2)
    endif()
elseif(PORT_PROFILE_RUNTIME)
    if(CMAKE_C_COMPILER_ID MATCHES "Clang|GNU")
        target_compile_options(ps3recomp_runtime PRIVATE -O2)
    elseif(MSVC)
        target_compile_options(ps3recomp_runtime PRIVATE /O2)
    endif()
endif()

set(PORT_PERF_PGO_COMPILE_OPTIONS)
set(PORT_PERF_PGO_LINK_OPTIONS)
set(PORT_PERF_PPU_PGO_COMPILE_OPTIONS)
if(PORT_PERF_PGO_GENERATE)
    list(APPEND PORT_PERF_PGO_COMPILE_OPTIONS -fprofile-instr-generate)
    list(APPEND PORT_PERF_PGO_LINK_OPTIONS -fprofile-instr-generate)
elseif(PORT_PERF_PGO_USE)
    list(APPEND PORT_PERF_PGO_COMPILE_OPTIONS "-fprofile-instr-use=${PORT_PERF_PGO_PROFILE}")
endif()
if(PORT_PERF_PGO_USE_PPU)
    list(APPEND PORT_PERF_PPU_PGO_COMPILE_OPTIONS "-fprofile-instr-use=${PORT_PERF_PGO_PROFILE}")
endif()
if(PORT_PERF_PGO_COMPILE_OPTIONS)
    target_compile_options(ps3recomp_runtime PRIVATE ${PORT_PERF_PGO_COMPILE_OPTIONS})
endif()
if(PORT_PERF_NATIVE_ARCH)
    target_compile_options(ps3recomp_runtime PRIVATE -march=native)
elseif(PORT_PERF_MARCH)
    target_compile_options(ps3recomp_runtime PRIVATE "-march=${PORT_PERF_MARCH}")
endif()

if(PORT_SPU_RUNTIME_SIMD)
    if(NOT PORT_SPU_AVX2 AND NOT PORT_SPU_AVX512_RZ AND NOT PORT_SPU_VBMI)
        message(FATAL_ERROR "Runtime SPU SIMD requires an explicitly selected compatible SPU SIMD target")
    endif()
    # Source properties belong to the SDK target's directory, not this parent.
    # Keep PPU code and unrelated HLE units on their existing baseline ISA.
    foreach(unit IN ITEMS spu_interp.c spu_channels.c)
        set(runtime_spu_source "${PS3RECOMP_DIR}/runtime/spu/${unit}")
        if(PORT_SPU_SHUFB_HOST_ORDER)
            set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                         APPEND PROPERTY COMPILE_DEFINITIONS SPU_SHUFB_HOST_ORDER=1)
        endif()
        if(PORT_SPU_LS_SIMD)
            set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                         APPEND PROPERTY COMPILE_DEFINITIONS SPU_LS_SIMD=1)
        endif()
        if(PORT_SPU_AVX2)
            set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                         APPEND PROPERTY COMPILE_OPTIONS -mavx2 -mfma)
        endif()
        if(PORT_SPU_AVX512_RZ)
            set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                         APPEND PROPERTY COMPILE_OPTIONS -mavx512f -mavx512vl)
            set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                         APPEND PROPERTY COMPILE_DEFINITIONS SPU_AVX512_RZ=1)
            if(PORT_SPU_WIDE_REPAIR)
                set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                             APPEND PROPERTY COMPILE_DEFINITIONS SPU_AVX512_WIDE_FIX=1 SPU_WIDE_FIX_RUNTIME=1)
            endif()
        endif()
        if(PORT_SPU_VBMI)
            set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                         APPEND PROPERTY COMPILE_OPTIONS -mavx512vbmi -mavx512vl -mavx512bw)
            if(PORT_SPU_VBMI_RUNTIME)
                set_property(SOURCE "${runtime_spu_source}" TARGET_DIRECTORY ps3recomp_runtime
                             APPEND PROPERTY COMPILE_DEFINITIONS SPU_SHUFB_VBMI_RUNTIME=1)
            endif()
        endif()
    endforeach()
endif()

# ---------------------------------------------------------------------------
# The HLE NID table
# ---------------------------------------------------------------------------
# Maps each firmware import NID onto the handler in the runtime that answers
# it. A port may keep a hand-curated one beside its lift; otherwise generate
# the canonical every-module table, which is what the toolkit's own boot
# harness uses.
if(EXISTS "${RECOMP_DIR}/ppu_hle_nids.cpp")
    set(HLE_NID_TABLE "${RECOMP_DIR}/ppu_hle_nids.cpp")
    message(STATUS "HLE NID table:   ${HLE_NID_TABLE}")
else()
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(HLE_NID_TABLE "${CMAKE_CURRENT_BINARY_DIR}/ppu_hle_nids.cpp")
    # The generator discovers handlers from library definitions. Rebuild when
    # an existing module changes, and reconfigure when a new module is added.
    file(GLOB_RECURSE HLE_NID_SOURCES CONFIGURE_DEPENDS
        "${PS3RECOMP_DIR}/libs/*.c")
    # A removed input cannot make the output older than a remaining dependency.
    # Track the list itself so deletions also remove stale handler references.
    set(HLE_NID_SOURCE_LIST "${CMAKE_CURRENT_BINARY_DIR}/hle_nid_sources.txt")
    file(GENERATE OUTPUT "${HLE_NID_SOURCE_LIST}" CONTENT "${HLE_NID_SOURCES}\n")
    add_custom_command(
        OUTPUT "${HLE_NID_TABLE}"
        COMMAND "${Python3_EXECUTABLE}"
                "${PS3RECOMP_DIR}/tools/gen_hle_nids.py"
                --out "${HLE_NID_TABLE}" --all
        DEPENDS "${PS3RECOMP_DIR}/tools/gen_hle_nids.py"
                "${PS3RECOMP_DIR}/tools/nid_database.py"
                ${HLE_NID_SOURCES} "${HLE_NID_SOURCE_LIST}"
        COMMENT "Generating the HLE NID -> handler table")
    message(STATUS "HLE NID table:   generated (every module)")
endif()

# ---------------------------------------------------------------------------
# The game executable
# ---------------------------------------------------------------------------
# The PPU boot scaffold is compiled here rather than taken from the runtime
# library: every one of these files #includes the lifter's per-game
# ppu_recomp.h, so they can only be built against a particular lift.
set(PS3RECOMP_SCAFFOLD
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_loader.cpp"
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_hle.cpp"
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_fs.cpp"
    "${PS3RECOMP_DIR}/runtime/ppu/ppu_sysprx.cpp"
)

# ---------------------------------------------------------------------------
# Lifted SPU images (optional)
# ---------------------------------------------------------------------------
# A title that runs SPU work gets its images lifted into <SPU_DIR>/<image>/ by
# tools/spu_lifter.py, with a registration TU generated by
# tools/build_spu_workloads.py. cellSpurs dispatches them by content
# fingerprint, so the generated table is keyed to the images THIS build ships:
# a table generated from another release registers signatures that can never
# match, which is worse than shipping none. Both the table and the job-module
# registry self-register from constructors and are therefore optional -- a tree
# that has not lifted its SPU images yet configures and links without them.
set(SPU_DIR "${CMAKE_CURRENT_SOURCE_DIR}/spu" CACHE PATH
    "Directory holding the lifted SPU images (<SPU_DIR>/<image>/spu_recomp.c)")
option(PORT_ENABLE_SPU "Compile and register the title's lifted SPU images" ON)

set(PORT_SPU_INPUTS "" CACHE STRING
    "Input files to scan for all embedded SPU ELF programs (semicolon-separated decrypted ELF/PRX/data paths)")
set(SPU_SOURCES "")
if(PORT_ENABLE_SPU AND PORT_SPU_INPUTS)
    include("${PS3RECOMP_DIR}/cmake/PS3RecompSPU.cmake")
    ps3recomp_generate_spu("${CMAKE_CURRENT_BINARY_DIR}/generated_spu" ${PORT_SPU_INPUTS})
    list(APPEND SPU_SOURCES ${SPU_GENERATED_SOURCES}
         "${PS3RECOMP_DIR}/runtime/spu/spu_dispatch_mt.c")
elseif(PORT_ENABLE_SPU)
    file(GLOB SPU_LIFTED CONFIGURE_DEPENDS "${SPU_DIR}/*/spu_recomp.c")
    if(SPU_LIFTED)
        list(LENGTH SPU_LIFTED SPU_IMAGE_COUNT)
        message(STATUS "Lifted SPU:      ${SPU_IMAGE_COUNT} image(s)")
        # The musttail indirect-branch fast path. Excluded from the runtime
        # library on purpose (see the SDK root CMakeLists): it must be built
        # here, by clang, or the tail call degrades to a plain call and a guest
        # loop that branches indirectly walks the thread stack off its guard
        # page a few thousand iterations in.
        list(APPEND SPU_SOURCES ${SPU_LIFTED}
             "${PS3RECOMP_DIR}/runtime/spu/spu_dispatch_mt.c")
        # Generated beside the lift; each is present only once its generator
        # has been run, so each is included only if it is actually here.
        foreach(gen IN ITEMS spu_workloads.c jobmods_register.c taskset_policy_bytes.c)
            if(EXISTS "${SPU_DIR}/${gen}")
                list(APPEND SPU_SOURCES "${SPU_DIR}/${gen}")
            else()
                message(STATUS "  (no ${gen} -- not registered)")
            endif()
        endforeach()
    else()
        message(STATUS "Lifted SPU:      none found in ${SPU_DIR}")
    endif()
endif()

option(PORT_GEOMETRY_EXTRA_ENTRIES "Build supplementary native image-202 entry points" ON)
set(GEOMETRY_MODULE_ELF "${CMAKE_CURRENT_SOURCE_DIR}/spu/jobmods-wrapped/spujob_21C3442AD039099A_56320.elf")
if(PORT_GEOMETRY_EXTRA_ENTRIES AND SPU_LIFTED AND EXISTS "${GEOMETRY_MODULE_ELF}")
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(GEOMETRY_EXTRA_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated_geometry_entries")
    set(GEOMETRY_EXTRA_SOURCE "${GEOMETRY_EXTRA_DIR}/spu_recomp.c")
    set(GEOMETRY_ENTRY_MANIFEST "${CMAKE_CURRENT_SOURCE_DIR}/geometry-extra-entries.json")
    set(GEOMETRY_ENTRY_GENERATOR "${CMAKE_CURRENT_SOURCE_DIR}/../../scripts/generate-geometry-entries.py")
    add_custom_command(
        OUTPUT "${GEOMETRY_EXTRA_SOURCE}" "${GEOMETRY_EXTRA_DIR}/spu_recomp.h"
               "${GEOMETRY_EXTRA_DIR}/generation-report.json"
        COMMAND "${Python3_EXECUTABLE}" "${GEOMETRY_ENTRY_GENERATOR}"
                --elf "${GEOMETRY_MODULE_ELF}" --manifest "${GEOMETRY_ENTRY_MANIFEST}"
                --sdk-tools "${PS3RECOMP_DIR}/tools" --out "${GEOMETRY_EXTRA_DIR}"
        DEPENDS "${GEOMETRY_MODULE_ELF}" "${GEOMETRY_ENTRY_MANIFEST}" "${GEOMETRY_ENTRY_GENERATOR}"
                "${PS3RECOMP_DIR}/tools/spu_lifter.py" "${PS3RECOMP_DIR}/tools/spu_disasm.py"
                "${PS3RECOMP_DIR}/tools/find_spu_functions.py"
        COMMENT "Lifting observed native geometry entries")
    list(APPEND SPU_SOURCES "${GEOMETRY_EXTRA_SOURCE}")
endif()

option(PORT_GEOMETRY_LEAF_REGS "Build opt-in native geometry leaf register experiment" OFF)
option(PORT_GEOMETRY_LEAF_RZ_HOIST "Use the verified RZ entry guard on existing closed geometry leaf 8318" OFF)
if(PORT_GEOMETRY_LEAF_RZ_HOIST AND (NOT WIN32 OR NOT PORT_GEOMETRY_LEAF_REGS OR NOT PORT_SPU_AVX2 OR NOT PORT_SPU_X86_FLOAT_RZ))
    message(FATAL_ERROR "The RZ leaf guard requires Windows, geometry leaf generation, AVX2 and the scoped RZ helpers")
endif()
if(PORT_GEOMETRY_LEAF_REGS)
    if(NOT PORT_SPU_AVX2 AND NOT PORT_SPU_AVX512_RZ AND NOT PORT_SPU_VBMI)
        message(FATAL_ERROR "The geometry vector-register experiment requires x86 SIMD SPU helpers")
    endif()
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(GEOMETRY_LEAF_ORIGINAL "${SPU_DIR}/spujob_21C3442AD039099A_56320/spu_recomp.c")
    if(NOT EXISTS "${GEOMETRY_LEAF_ORIGINAL}")
        message(FATAL_ERROR "The verified original geometry lift is required for the leaf experiment")
    endif()
    set(GEOMETRY_LEAF_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated_geometry_leaf")
    set(GEOMETRY_LEAF_GENERATOR "${CMAKE_CURRENT_SOURCE_DIR}/../../scripts/generate-geometry-leaf.py")
    set(GEOMETRY_LEAF_GENERATOR_ARGS)
    set(GEOMETRY_LEAF_EXTRA_DEPENDS)
    set(GEOMETRY_LEAF_EXTRA_OUTPUTS)
    if(PORT_GEOMETRY_LEAF_RZ_HOIST)
        # Keep the ordinary generated module intact for adjacent baseline A/B.
        set(GEOMETRY_LEAF_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated_geometry_leaf_rz")
        list(APPEND GEOMETRY_LEAF_EXTRA_DEPENDS "${GEOMETRY_LEAF_GENERATOR}"
             "${CMAKE_CURRENT_SOURCE_DIR}/../../scripts/fixtures/geometry-leaf-rz-known-active.h")
        set(GEOMETRY_LEAF_GENERATOR "${CMAKE_CURRENT_SOURCE_DIR}/../../scripts/prototype-geometry-rz-leaf.py")
        list(APPEND GEOMETRY_LEAF_GENERATOR_ARGS --regenerate)
        list(APPEND GEOMETRY_LEAF_EXTRA_OUTPUTS "${GEOMETRY_LEAF_DIR}/geometry-leaf-rz-known-active.h")
    endif()
    set(GEOMETRY_LEAF_SOURCE "${GEOMETRY_LEAF_DIR}/spu_recomp.c")
    set(GEOMETRY_LEAF_MANIFEST "${CMAKE_CURRENT_SOURCE_DIR}/geometry-leaf-registers.json")
    add_custom_command(
        OUTPUT "${GEOMETRY_LEAF_SOURCE}" "${GEOMETRY_LEAF_DIR}/spu_recomp.h" "${GEOMETRY_LEAF_DIR}/generation-report.json" ${GEOMETRY_LEAF_EXTRA_OUTPUTS}
        COMMAND "${Python3_EXECUTABLE}" "${GEOMETRY_LEAF_GENERATOR}" --source "${GEOMETRY_LEAF_ORIGINAL}"
                --manifest "${GEOMETRY_LEAF_MANIFEST}" --out "${GEOMETRY_LEAF_DIR}" ${GEOMETRY_LEAF_GENERATOR_ARGS}
        DEPENDS "${GEOMETRY_LEAF_ORIGINAL}" "${SPU_DIR}/spujob_21C3442AD039099A_56320/spu_recomp.h"
                "${GEOMETRY_LEAF_GENERATOR}" "${GEOMETRY_LEAF_MANIFEST}" "${CMAKE_CURRENT_SOURCE_DIR}/geometry_leaf_capture.h" ${GEOMETRY_LEAF_EXTRA_DEPENDS}
        COMMENT "Generating guarded native geometry leaf register experiment")
    list(REMOVE_ITEM SPU_SOURCES "${GEOMETRY_LEAF_ORIGINAL}")
    list(APPEND SPU_SOURCES "${GEOMETRY_LEAF_SOURCE}")
endif()

option(PORT_DYNAMIC_KERNEL "Build exact-byte-guarded live image-2 kernel experiment" OFF)
option(PORT_DYNAMIC_KERNEL_HOOK "Enable the per-instruction dynamic kernel experiment callback" ON)
set(PORT_DYNAMIC_KERNEL_SNAPSHOT "${CMAKE_CURRENT_SOURCE_DIR}/../../artifacts/edge-inflate-interpreted.ls.bin"
    CACHE FILEPATH "Verified native LS snapshot for the dynamic kernel experiment")
if(PORT_DYNAMIC_KERNEL)
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(DYNAMIC_KERNEL_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated_dynamic_kernel")
    set(DYNAMIC_KERNEL_GENERATOR "${CMAKE_CURRENT_SOURCE_DIR}/../../scripts/generate-dynamic-kernel.py")
    set(PORT_DYNAMIC_KERNEL_MANIFEST "${CMAKE_CURRENT_SOURCE_DIR}/dynamic-kernel.json" CACHE FILEPATH "Guard manifest for the private live-kernel experiment")
    set(DYNAMIC_KERNEL_MANIFEST "${PORT_DYNAMIC_KERNEL_MANIFEST}")
    add_custom_command(
        OUTPUT "${DYNAMIC_KERNEL_DIR}/spu_recomp.c" "${DYNAMIC_KERNEL_DIR}/spu_recomp.h"
               "${DYNAMIC_KERNEL_DIR}/dynamic_kernel_bytes.h" "${DYNAMIC_KERNEL_DIR}/generation-report.json"
        COMMAND "${Python3_EXECUTABLE}" "${DYNAMIC_KERNEL_GENERATOR}" --snapshot "${PORT_DYNAMIC_KERNEL_SNAPSHOT}"
                --manifest "${DYNAMIC_KERNEL_MANIFEST}" --sdk-tools "${PS3RECOMP_DIR}/tools" --out "${DYNAMIC_KERNEL_DIR}"
        DEPENDS "${PORT_DYNAMIC_KERNEL_SNAPSHOT}" "${DYNAMIC_KERNEL_GENERATOR}" "${DYNAMIC_KERNEL_MANIFEST}"
                "${PS3RECOMP_DIR}/tools/spu_lifter.py" "${PS3RECOMP_DIR}/tools/spu_disasm.py"
        COMMENT "Lifting exact guarded live image-2 kernel")
    list(APPEND SPU_SOURCES "${DYNAMIC_KERNEL_DIR}/spu_recomp.c" "${CMAKE_CURRENT_SOURCE_DIR}/dynamic_kernel.c")
    if(PORT_DYNAMIC_KERNEL_HOOK)
        set_property(SOURCE "${PS3RECOMP_DIR}/runtime/spu/spu_interp.c" TARGET_DIRECTORY ps3recomp_runtime
                     APPEND PROPERTY COMPILE_DEFINITIONS SPU_INTERP_STEP_HOOK=1)
    endif()
endif()

set(PORT_TARGET_SOURCES
    main.cpp
    movie_overlay.cpp
    stubs.cpp
    ${PS3RECOMP_SCAFFOLD}
    ${HLE_NID_TABLE}
    ${RECOMP_SOURCES}
    ${SPU_SOURCES}
)
if(ANDROID)
    add_library(${PROJECT_NAME} SHARED ${PORT_TARGET_SOURCES})
else()
    add_executable(${PROJECT_NAME} ${PORT_TARGET_SOURCES})
endif()
if(PORT_PERF_PGO_COMPILE_OPTIONS OR PORT_PERF_PPU_PGO_COMPILE_OPTIONS)
    target_compile_options(${PROJECT_NAME} PRIVATE
        ${PORT_PERF_PGO_COMPILE_OPTIONS} ${PORT_PERF_PPU_PGO_COMPILE_OPTIONS})
endif()
if(PORT_PERF_NATIVE_ARCH)
    target_compile_options(${PROJECT_NAME} PRIVATE -march=native)
elseif(PORT_PERF_MARCH)
    target_compile_options(${PROJECT_NAME} PRIVATE "-march=${PORT_PERF_MARCH}")
endif()
if(PORT_PERF_PGO_LINK_OPTIONS)
    target_link_options(${PROJECT_NAME} PRIVATE ${PORT_PERF_PGO_LINK_OPTIONS})
endif()
if(PORT_PERF_PGO_GENERATE)
    target_compile_definitions(${PROJECT_NAME} PRIVATE PORT_PERF_PGO_GENERATE=1)
endif()
if(PORT_PPU_PROFILING)
    target_compile_definitions(${PROJECT_NAME} PRIVATE PPU_PROF_ENABLED=1)
else()
    target_compile_definitions(${PROJECT_NAME} PRIVATE PPU_PROF_ENABLED=0)
endif()

set(PORT_EXECUTABLE_NAME "${PROJECT_NAME}" CACHE STRING
    "Executable filename; a probe name can link while the user's game stays open")
if(NOT PORT_EXECUTABLE_NAME MATCHES "^[A-Za-z0-9_-]+$")
    message(FATAL_ERROR "PORT_EXECUTABLE_NAME must be a simple filename without extension")
endif()
set_target_properties(${PROJECT_NAME} PROPERTIES OUTPUT_NAME "${PORT_EXECUTABLE_NAME}")

# The lifted SPU sources use bare #include "spu_context.h". Scope that include
# directory (and their flags) to those TUs alone: adding it to the whole target
# changes the compile command of every lifted PPU TU, and those are large enough
# that the needless rebuild is measured in tens of minutes.
#   SPU_USE_DISPATCH_MT -- route SPU_IB_DISPATCH through the musttail path.
#   -O2                 -- the target-wide -O1 exists for the huge PPU TUs; the
#                          SPU sources are small and decode-hot, so they get
#                          full optimization. The last -O on the line wins.
if(SPU_SOURCES)
    set_source_files_properties(${SPU_SOURCES} PROPERTIES
        INCLUDE_DIRECTORIES "${PS3RECOMP_DIR}/runtime/spu"
        COMPILE_DEFINITIONS SPU_USE_DISPATCH_MT)
    if(PORT_SPU_SHUFB_HOST_ORDER)
        set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS SPU_SHUFB_HOST_ORDER=1)
    endif()
    if(PORT_SPU_LS_SIMD)
        set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS SPU_LS_SIMD=1)
    endif()
    if(PORT_GEOMETRY_LEAF_RZ_HOIST)
        set_property(SOURCE "${GEOMETRY_LEAF_SOURCE}" APPEND PROPERTY COMPILE_DEFINITIONS DSIGN_GEOMETRY_RZ_HOIST=1)
    endif()
    if(PORT_SPU_X86_FLOAT_RZ)
        set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS SPU_X86_FLOAT_RZ=1)
        if(PORT_SPU_X86_FLOAT_RZ_FORCE)
            set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS SPU_X86_FLOAT_RZ_FORCE=1)
        endif()
    endif()
    if(PORT_SPURS_JOB_ENV_CACHE)
        set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS DSIGN_SPURS_JOB_ENV_CACHE=1)
    endif()
    if(PORT_SPURS_JOB_DIRECT_STAGE)
        set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS DSIGN_SPURS_JOB_DIRECT_STAGE=1)
    endif()
    if(PORT_SPU_WORKLOAD_COMPARE_CACHE)
        set_property(SOURCE "${GEOMETRY_LEAF_SOURCE}" APPEND PROPERTY COMPILE_DEFINITIONS DSIGN_SPU_WORKLOAD_COMPARE_CACHE=1)
    endif()
    if(PORT_PRECISE_GUEST_SLEEP)
        set_property(SOURCE "${GEOMETRY_LEAF_SOURCE}" APPEND PROPERTY COMPILE_DEFINITIONS DSIGN_PRECISE_GUEST_SLEEP=1)
    endif()
    if(NOT MSVC OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
        if(CMAKE_C_COMPILER_ID STREQUAL "Clang" AND CMAKE_C_COMPILER_FRONTEND_VARIANT STREQUAL "MSVC")
            set(PORT_SPU_OPT_FLAGS "-O2;/clang:-finline-functions;/clang:-ffp-contract=off")
        else()
            set(PORT_SPU_OPT_FLAGS "-O2;-finline-functions;-ffp-contract=off")
        endif()
        set_source_files_properties(${SPU_SOURCES} PROPERTIES COMPILE_OPTIONS "${PORT_SPU_OPT_FLAGS}")
        if(PORT_SPU_AVX2)
            set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_OPTIONS -mavx2 -mfma)
        endif()
        if(PORT_SPU_AVX512_RZ)
            set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_OPTIONS -mavx512f -mavx512vl)
            set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS SPU_AVX512_RZ=1)
            if(PORT_SPU_WIDE_REPAIR)
                set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS SPU_AVX512_WIDE_FIX=1 SPU_WIDE_FIX_RUNTIME=1)
            endif()
        endif()
        if(PORT_SPU_VBMI)
            set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_OPTIONS -mavx512vbmi -mavx512vl -mavx512bw)
            if(PORT_SPU_VBMI_RUNTIME)
                set_property(SOURCE ${SPU_SOURCES} APPEND PROPERTY COMPILE_DEFINITIONS SPU_SHUFB_VBMI_RUNTIME=1)
            endif()
        endif()
    endif()
endif()

if(GEOMETRY_EXTRA_SOURCE)
    # Scope the experiment to the registration TU; do not recompile the huge
    # lifted PPU units for a geometry-only change.
    set_property(SOURCE "${SPU_DIR}/jobmods_register.c" APPEND PROPERTY
                 COMPILE_DEFINITIONS DSIGN_GEOMETRY_EXTRA_ENTRIES)
endif()

# app.rc carries the icon, the version block and the manifest, and needs a
# resource compiler. Listing it as a source on a host that has none is not a
# link error, it is a "no rule to make" for a file nothing can consume.
if(WIN32 AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/app.rc")
    target_sources(${PROJECT_NAME} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/app.rc")
endif()

target_include_directories(${PROJECT_NAME} PRIVATE
    "${RECOMP_DIR}"                            # the generated ppu_recomp.h
    "${PS3RECOMP_DIR}/include"
    "${PS3RECOMP_DIR}/runtime/ppu"
    "${PS3RECOMP_DIR}/runtime/spu"
    "${PS3RECOMP_DIR}/runtime/memory"
    "${PS3RECOMP_DIR}/runtime/syscalls"
    "${PS3RECOMP_DIR}/runtime/platform"        # win32_compat.h and friends
    "${PS3RECOMP_DIR}/libs/video"
    "${CMAKE_CURRENT_SOURCE_DIR}"
)

target_link_libraries(${PROJECT_NAME} PRIVATE
    ps3recomp_runtime
)
if(PORT_DYNAMIC_KERNEL)
    target_include_directories(${PROJECT_NAME} PRIVATE "${DYNAMIC_KERNEL_DIR}")
endif()

# The runtime is C++, and on Apple also Objective-C. Letting CMake infer the
# link language from the generated C would leave the C++ standard library out.
set_target_properties(${PROJECT_NAME} PROPERTIES LINKER_LANGUAGE CXX)

# Windows system import libraries. dbghelp symbolizes crash-handler addresses
# against the PDB, user32 and gdi32 are what the backend's window and its GDI
# present are made of, and winmm is timeBeginPeriod. None of the four names
# anything a POSIX linker can find; the D3D12 backend's own imports come in
# through the #pragma comment(lib) in libs/video/rsx_d3d12_backend.c.
if(WIN32)
    target_link_libraries(${PROJECT_NAME} PRIVATE
        dbghelp
        user32
        gdi32
        winmm
    )
elseif(ANDROID)
    target_link_libraries(${PROJECT_NAME} PRIVATE log)
endif()

# ---------------------------------------------------------------------------
# Compiler-specific flags
# ---------------------------------------------------------------------------
if(CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    target_compile_options(${PROJECT_NAME} PRIVATE
        -Wall -Wextra -Wno-unused-parameter
        -fno-strict-aliasing
        # The lift spells PPC arithmetic as signed C arithmetic, which must wrap;
        # without this, clang exploits overflow UB (e.g. folds "x*x < 0" to false).
        -fwrapv
        # The target-wide -O1 the SPU note above relies on, for a build whose
        # configuration sets no optimisation level (no CMAKE_BUILD_TYPE, or one
        # CMake has no defaults for). Without it every lifted PPU TU compiled at
        # -O0: each static inline helper (ppc_rlw64, vmx_w, vm_read32_inl) is a
        # real call that spills to the stack, and those calls were most of the
        # PPU thread's profile. -O1 keeps the huge TUs' build time sane. Debug
        # and the optimised configurations keep their own levels.
        $<$<NOT:$<CONFIG:Debug,Release,RelWithDebInfo,MinSizeRel>>:-O1>
    )
elseif(MSVC)
    target_compile_options(${PROJECT_NAME} PRIVATE
        /W3 /wd4100 /wd4244 /wd4267
        /Zc:__cplusplus         # report correct __cplusplus value
        # ppu_recomp.h defines PPU_FENCE, the lowering of the guest's
        # sync/lwsync/eieio/isync, and in C that is <stdatomic.h>. The lifter
        # writes C++ by default, but --single-file writes ppu_recomp.c, and a
        # port that took it would not compile without this. The runtime's own
        # build already carries the same flag for the same reason.
        /experimental:c11atomics
    )
    target_compile_definitions(${PROJECT_NAME} PRIVATE
        _CRT_SECURE_NO_WARNINGS
    )
endif()

# The lifted translation units are machine-generated and can run to hundreds of
# thousands of lines each, so they get their own flags:
#
#   - warnings off. They are about generated code and nobody will act on them,
#     and at this volume they bury the diagnostics that matter.
#   - no floating-point contraction. arm64 fuses a multiply and an add by
#     default; a PPC fmadd is spelt as one where the lifter means one.
#   - /bigobj on MSVC. A single lifted file routinely passes the 65,536-section
#     limit of the default object format.
if(MSVC)
    if(CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
        set_source_files_properties(${RECOMP_SOURCES} PROPERTIES
            COMPILE_OPTIONS "/w;/bigobj;/clang:-ffp-contract=off")
    else()
        set_source_files_properties(${RECOMP_SOURCES} PROPERTIES
            COMPILE_OPTIONS "/w;/bigobj")
    endif()
else()
    set_source_files_properties(${RECOMP_SOURCES} PROPERTIES
        COMPILE_OPTIONS "-w;-ffp-contract=off")
endif()
if(PORT_OPTIMIZE_GUEST AND CMAKE_CXX_COMPILER_ID MATCHES "Clang|GNU")
    # Append after the generated-code warning options above, which replace
    # the property. Override Debug's disabled inlining as well as /Od.
    if(CMAKE_CXX_COMPILER_ID STREQUAL "Clang" AND CMAKE_CXX_COMPILER_FRONTEND_VARIANT STREQUAL "MSVC")
        set_property(SOURCE ${RECOMP_SOURCES} APPEND PROPERTY COMPILE_OPTIONS
            -O1 /clang:-finline-functions)
    else()
        set_property(SOURCE ${RECOMP_SOURCES} APPEND PROPERTY COMPILE_OPTIONS
            -O1 -finline-functions)
    endif()
endif()

# ---------------------------------------------------------------------------
# Install
# ---------------------------------------------------------------------------
if(ANDROID)
    install(TARGETS ${PROJECT_NAME} LIBRARY DESTINATION lib)
else()
    install(TARGETS ${PROJECT_NAME} RUNTIME DESTINATION bin)
endif()

# ---------------------------------------------------------------------------
# The window launcher (macOS)
# ---------------------------------------------------------------------------
# A title that replaces its executable (sys_game_process_exitspawn, done by a
# port as an exec) loses its window with the old process image. The launcher
# holds the window for the whole session instead: it runs the port with
# PS3RECOMP_HOST_SURFACES set, the Metal backend renders into IOSurfaces it
# shares (libs/video/rsx_host_surface.h), and the image an exec brings up
# attaches to the same window again. One Objective-C file and no runtime
# library, so it builds in seconds:
#
#   ./DSIgnitionRecomp_window [--title T] [--size WxH] -- ./DSIgnitionRecomp <args>
if(APPLE)
    enable_language(OBJC)
    add_executable(${PROJECT_NAME}_window "${PS3RECOMP_DIR}/tools/host_window/host_window.m")
    target_include_directories(${PROJECT_NAME}_window PRIVATE "${PS3RECOMP_DIR}/libs/video")
    target_compile_definitions(${PROJECT_NAME}_window PRIVATE HOST_WINDOW_TITLE="${PROJECT_NAME}")
    target_compile_options(${PROJECT_NAME}_window PRIVATE -fobjc-arc -Wall -Wextra -Wno-unused-parameter)
    target_link_libraries(${PROJECT_NAME}_window PRIVATE
        "-framework AppKit" "-framework Metal" "-framework QuartzCore" "-framework IOSurface")
    install(TARGETS ${PROJECT_NAME}_window RUNTIME DESTINATION bin)
endif()
