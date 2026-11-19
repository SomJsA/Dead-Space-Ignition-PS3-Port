/* Existing actual GCM oracle, with the same absent-graphics world on Windows.
 * These three link dependencies were added after the legacy test fixture;
 * none implements FIFO, flip status, clock or callback behavior. */
#include "../../tools/ps3recomp/libs/video/tests/test_gcm_flip_stream.c"
void sys_rsx_bringup_driver_info(void) {}
void rsx_draw_engine_set_display_buffer(u32 id,u32 location,u32 offset,u32 pitch,u32 width,u32 height)
{ (void)id;(void)location;(void)offset;(void)pitch;(void)width;(void)height; }
void ps3_trace_gcm_reservation(u32 address) { (void)address; }
