# Generated SPU Lift

SPU 图像、job module、lifting 代码和注册表写在这里。运行期 DMA 生成的
job module 需要先诊断导出，再单独处理。生成物默认被 Git 忽略。

当前结构：

```text
spu/
├─ images/           EBOOT 内静态 SPU ELF
├─ jobmods-wrapped/  运行时 raw blob 包装出的分析用 ELF
├─ misses/           SPU_DUMP_MISS 捕获的原始 job bytes
└─ lifted/
   ├─ spu_.../       3 个静态图像及 2 个 raw job 的 lifted C
   ├─ spu_workloads.c
   └─ jobmods_register.c
```

`jobmods_register.c` 是项目维护的 ABI 适配代码，已从 Git 忽略规则中排除并
纳入版本控制。其余 lifting 产物是生成物。

