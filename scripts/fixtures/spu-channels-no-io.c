/* Keep real context/channel initialization, while external execution uses the
 * fail-closed channel boundaries supplied by the native caller replay. */
#define spu_rdch dsign_replay_unused_real_rdch
#define spu_wrch dsign_replay_unused_real_wrch
#define spu_rchcnt dsign_replay_unused_real_rchcnt
#include "spu_channels.c"
