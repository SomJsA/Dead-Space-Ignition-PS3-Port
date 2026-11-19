/*
 * Raw SPURS job modules captured with SPU_DUMP_MISS and lifted from their
 * exact runtime bytes. Unlike WWS job modules these blobs have no module
 * header, so they enter at LS 0x4000 directly.
 */
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>

#include "spu_workload.h"

extern void spu_begin_image(int image_id);
extern void spu_overlay_register_sig(const uint8_t sig[16], int image_id);
extern int spu_image_of_function(uint32_t addr);
extern uint32_t spu_registry_size(void);

extern void spujob_92894C6E6A67B429_784_spu_func_00004000(spu_context*);
extern void spujob_92894C6E6A67B429_784_spu_recomp_register(void);
extern void spujob_EBB69DFE67342B90_1024_spu_func_00004000(spu_context*);
extern void spujob_EBB69DFE67342B90_1024_spu_recomp_register(void);
extern void spujob_21C3442AD039099A_56320_spu_func_00004000(spu_context*);
extern void spujob_21C3442AD039099A_56320_spu_recomp_register(void);
#ifdef DSIGN_GEOMETRY_EXTRA_ENTRIES
extern void dsign_geometry_extra_spu_recomp_register(void);
#endif

void ds_ignition_jobmods_register_all(void)
{
    {
        static const uint8_t sig[16] = {
            0x42, 0xD4, 0x28, 0x02, 0x42, 0xD5, 0x68, 0x82,
            0x42, 0xE2, 0xC7, 0x02, 0x43, 0x57, 0xBF, 0x82
        };
        spu_begin_image(200);
        spujob_92894C6E6A67B429_784_spu_recomp_register();
        spu_workload_register_img(0x92894C6E6A67B429ULL,
                                  spujob_92894C6E6A67B429_784_spu_func_00004000,
                                  200, "spujob_92894C6E6A67B429_784");
        spu_overlay_register_sig(sig, 200);
    }
    {
        static const uint8_t sig[16] = {
            0x43, 0x72, 0x24, 0x02, 0x42, 0x9C, 0x4A, 0x82,
            0x43, 0x91, 0xBF, 0x02, 0x42, 0x91, 0x21, 0x82
        };
        spu_begin_image(201);
        spujob_EBB69DFE67342B90_1024_spu_recomp_register();
        spu_workload_register_img(0xEBB69DFE67342B90ULL,
                                  spujob_EBB69DFE67342B90_1024_spu_func_00004000,
                                  201, "spujob_EBB69DFE67342B90_1024");
        spu_overlay_register_sig(sig, 201);
    }
    {
        static const uint8_t sig[16] = {
            0x43, 0x61, 0x72, 0x02, 0x42, 0x26, 0xA2, 0x82,
            0x43, 0x1F, 0x59, 0x02, 0x43, 0x3D, 0x8B, 0x82
        };
        spu_begin_image(202);
#ifdef DSIGN_GEOMETRY_EXTRA_ENTRIES
        /* Opt-in while testing: the same binary can retain the original
         * registry for the control run. The registry is first-match-wins, so
         * the supplementary table must precede the original table or its
         * image-202 entry points would remain interpreter-bound. */
        const char* extra = getenv("DSIGN_GEOMETRY_EXTRA");
#ifdef __ANDROID__
        /* Registration runs before SDL_main can set environment variables.
         * Android ships these portable supplementary entry points by default. */
        if (!extra) extra = "1";
#endif
        if (extra && extra[0] == '1') {
            dsign_geometry_extra_spu_recomp_register();
            fprintf(stderr, "[ignition] supplementary image-202 entries enabled\n");
            if (getenv("DSIGN_GEOMETRY_EXTRA_TRACE")) {
                fprintf(stderr,
                        "[ignition] image-202 registry: bc0c->img=%d d1cc->img=%d "
                        "fe8c->img=%d entries=%u\n",
                        spu_image_of_function(0x0BC0C),
                        spu_image_of_function(0x0D1CC),
                        spu_image_of_function(0x0FE8C),
                        (unsigned)spu_registry_size());
            }
        }
#endif
        spujob_21C3442AD039099A_56320_spu_recomp_register();
        spu_workload_register_img(0x21C3442AD039099AULL,
                                  spujob_21C3442AD039099A_56320_spu_func_00004000,
                                  202, "spujob_21C3442AD039099A_56320");
        spu_overlay_register_sig(sig, 202);
    }
    spu_begin_image(0);
}

__attribute__((constructor)) static void ds_ignition_jobmods_register_ctor(void)
{
    ds_ignition_jobmods_register_all();
}
