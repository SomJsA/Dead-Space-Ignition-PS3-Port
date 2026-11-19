cmake_minimum_required(VERSION 3.22)
project(DSIgnitionAndroid LANGUAGES C CXX)

set(PS3RECOMP_SDL2_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../third_party/SDL2"
    CACHE PATH "SDL2 source bundled with the Android application")
set(PS3RECOMP_RSX_VULKAN ON CACHE BOOL "Use the SDL2 Vulkan RSX backend" FORCE)
set(PORT_EXECUTABLE_NAME main CACHE STRING "Android shared object name" FORCE)
set(SPU_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../port/ds-ignition/spu/lifted"
    CACHE PATH "Lifted SPU images used by the game" FORCE)
set(PORT_PPU_PROFILING OFF CACHE BOOL "Disable desktop profiling in the APK" FORCE)
set(PORT_OPTIMIZE_GUEST ON CACHE BOOL "Optimize lifted guest code" FORCE)
set(PORT_PROFILE_RUNTIME ON CACHE BOOL "Optimize RSX, HLE and SPU runtime" FORCE)
set(PORT_DYNAMIC_KERNEL ON CACHE BOOL "Compile guarded Ignition SPU kernels" FORCE)
set(PORT_DYNAMIC_KERNEL_SNAPSHOT
    "${CMAKE_CURRENT_SOURCE_DIR}/../artifacts/spu-image2-softwarehack-20261107.ls.bin"
    CACHE FILEPATH "Verified image-2 local-store snapshot" FORCE)
set(PORT_DYNAMIC_KERNEL_MANIFEST
    "${CMAKE_CURRENT_SOURCE_DIR}/../port/ds-ignition/dynamic-kernel-image2-33348-36498-36e58.json"
    CACHE FILEPATH "Verified portable image-2 kernel manifest" FORCE)
set(PS3RECOMP_BUILD_TESTS OFF CACHE BOOL "Do not build SDK tests" FORCE)
set(PS3RECOMP_FFMPEG_RUNTIME OFF CACHE BOOL "Use callback-only media decoders" FORCE)
set(PS3RECOMP_SPU_INTERP_DECODE_CACHE_FORCE ON CACHE BOOL
    "Keep the validated SPU decode cache policy branch-free on Android" FORCE)
set(PS3RECOMP_SPU_MFC_LOOKUP_CACHE_FORCE ON CACHE BOOL
    "Keep the validated SPU MFC owner cache branch-free on Android" FORCE)

add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/../port/ds-ignition"
                 "${CMAKE_BINARY_DIR}/dsignition" EXCLUDE_FROM_ALL)
target_sources(DSIgnitionRecomp PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/../port/ds-ignition/android_profile.cpp")

# Android performance probes keep guest display semantics at 720p while
# selecting a 16:9 host offscreen target.  The default remains the validated
# 960x540 probe; use -DDSIGN_ANDROID_RENDER_TARGET=640x360 for the lower-cost
# comparison without editing source files.
set(DSIGN_ANDROID_RENDER_TARGET "960x540" CACHE STRING
    "Android host offscreen target (1280x720, 960x540 or 640x360)")
if(DSIGN_ANDROID_RENDER_TARGET STREQUAL "640x360")
    target_compile_definitions(DSIgnitionRecomp PRIVATE DSIGN_ANDROID_RENDER_TEST_640=1)
elseif(DSIGN_ANDROID_RENDER_TARGET STREQUAL "960x540")
    target_compile_definitions(DSIgnitionRecomp PRIVATE DSIGN_ANDROID_RENDER_TEST_960=1)
elseif(NOT DSIGN_ANDROID_RENDER_TARGET STREQUAL "1280x720")
    message(FATAL_ERROR "Unsupported DSIGN_ANDROID_RENDER_TARGET=${DSIGN_ANDROID_RENDER_TARGET}")
endif()

# Keep the very large generated PPU units at their explicit O1 setting;
# optimize the small dispatch/HLE scaffold even in the debuggable APK.
set_property(SOURCE
    "${CMAKE_CURRENT_SOURCE_DIR}/../port/ds-ignition/main.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../port/ds-ignition/stubs.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../port/ds-ignition/movie_overlay.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../tools/ps3recomp/runtime/ppu/ppu_loader.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../tools/ps3recomp/runtime/ppu/ppu_hle.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../tools/ps3recomp/runtime/ppu/ppu_fs.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/../tools/ps3recomp/runtime/ppu/ppu_sysprx.cpp"
    TARGET_DIRECTORY DSIgnitionRecomp APPEND PROPERTY COMPILE_OPTIONS -O2)
