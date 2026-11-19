#pragma once
/* Optional, explicit opt-in. Call after the original ELF is loaded and before
 * creating the frame/render thread. A failed sidecar never changes guest state. */
void ignition_movie_overlay_install(const char* elf_path);
