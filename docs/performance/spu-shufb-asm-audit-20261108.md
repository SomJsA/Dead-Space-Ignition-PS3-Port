# `spu_shufb` host-order 汇编审计（2026-11-08）

针对 v25 之前栈采样中的 `spu_shufb` 热点，使用当前 Clang-cl、`/O2`、AVX2/FMA/SSSE3 和 `SPU_SHUFB_HOST_ORDER=1` 编译一个 noinline wrapper 检查汇编。

结果：输入/输出的 `memcpy` 已被编译成寄存器级 `vmovdqu`；主体是两次 `vpshufb`、`vpblendvb` 和 selector 特殊值的 `vpmaxub`/blend 修正，没有残留 memcpy 调用、逐字节循环或额外的整向量字节序交换。当前实现已经是直接 host-order SIMD 热路径，本轮没有证据支持继续改动它。

该审计不改变源码和正式入口。后续性能判断仍以 v5/v16/v22/v24/v25 的三款小游戏真实游玩 A/B 为准。
