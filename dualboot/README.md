# TB321FU 免解 BL 绿锁双系统 · 离线构建与校验工具集

[返回第一步教程](../docs/01-dual-boot.md)　/　[参考机实录](../docs/00-case.md)　/　[项目首页](../README.md)

本目录存放将 **联想拯救者 Y700 三代（TB321FU / SM8650P）** 从原厂锁 BL 绿锁 Android 部署为 **Android + Kubuntu 26.04 双系统**所需的脱敏参考脚本与开源组件源码。

> **零专有二进制边界**：本目录**不包含**任何高通 9008 引导（`.melf`）、`QSaharaServer.exe` / `fh_loader.exe`、系统镜像、专有固件、私人签名密钥或设备备份。所有 Python 工具均为 **100% 离线、纯 Python 标准库实现**，不会直接连接或写入平板；`flash_9008.ps1` 默认以干跑（Dry-Run）模式运行，仅在显式传入 `-Apply` 时才会通信 9008 端口。

## 文件清单

| 文件 | 许可 | 作用 |
|---|---|---|
| `reference.json` | GPL-3.0-only | 参考机实测指纹（GUF296 镜像 SHA-256、AOSP `testkey_rsa4096` 公钥 SHA-1、GPT 分区 GUID 与 `TB32DB01` 布局参数） |
| `plan_gpt.py` | GPL-3.0-only | 离线 LUN0 GPT 划区：锁定 `sda1..sda15` 逐字节不动，从 `sda16 (userdata)` 尾部划出 `sda17 (linux_esp)` 与 `sda18 (linxroot)`，重算主/备 CRC32，输出 `apply` / `restore` 9008 XML 与 `f2fs-shrink` 目标块数 |
| `patch_grub.py` | GPL-3.0-only | 离线 GRUB ESP 改造：等长 8 字节替换 `PARTLABEL=userdata` → `PARTLABEL=linxroot` 与 `root_partlabel=userdata` → `root_partlabel=linxroot`，保证 `QCOMRAMP.EFI` 内嵌 `ustar` 偏移不变 |
| `pack_dualboot.py` | GPL-3.0-only | 四合一工具：`inspect`（纯 Python 检查本机 `boot_a`/`vbmeta_a` AVB 信任链）、`build-stub`（编译 64 KiB 裸机双系统菜单）、`pack`（打包 96 MiB Boot v4 双系统 `boot_a` 并可选调用 `avbtool.py` 签名）、`verify`（独立纯 Python RSA-4096 + `HashDescriptor` + `vbmeta_a` 交叉验签） |
| `stage_9008.py` | GPL-3.0-only | 离线 9008 暂存打包：校验 `rootfs.img` 的 ext4 超级块（`0xEF53`），按 `<= 1.5 GiB` 切分（规避 32 位 `fh_loader.exe` 的 2 GiB 单文件上限），强制纯 ASCII 目录并生成 `rawprogram0` / `rawprogram4` / `readback_verify` XML 与 SHA-256 清单 |
| `flash_9008.ps1` | GPL-3.0-only | Windows 9008 刷写参考脚本：默认 Dry-Run，支持 `SmokeBootOnly`（零数据风险冒烟）、`FullLinux`（完整刷入）与 `RestoreBoot`（一键回滚），复位前强制对 Primary GPT 与 `boot_a` 执行 SHA-256 回读校验 |
| `stub/` | BSD-2-Clause-Patent | 64 KiB 裸机 ARM64 双系统引导器源码（`start.S`、`main.c`、`dualboot_core.h`、`font8x16.h`、`stub.ld`），渲染 3 秒选单、读取 SPMI 音量/电源键、原生透传 Recovery 与关机充电模式 |
| `src/f2fs-shrink.c` | BSD-2-Clause-Patent | 通过 Linux 内核 `F2FS_IOC_RESIZE_FS` ioctl 执行安全在线缩容的最小化 C 工具（自带 `self-test` 舍入校验） |
| `LICENSES/BSD-2-Clause-Patent` | BSD-2-Clause-Patent | `stub/` 与 `src/f2fs-shrink.c` 的完整上游许可文本 |

## 命令速查

```bash
# 1. 只读检查本机导出的 boot_a.img 与 vbmeta_a.img（确认是否信任 AOSP testkey 及 rollback_index）
python3 dualboot/pack_dualboot.py inspect --boot backups/boot_a_live.img --vbmeta backups/vbmeta_a_live.img

# 2. 离线规划 LUN0 GPT（以划出 150 GiB 给 Kubuntu 为例）
python3 dualboot/plan_gpt.py --primary backups/sda-gpt-primary.bin --backup backups/sda-gpt-backup.bin --out-dir out/gpt --linux-gib 150

# 3. 离线改造上游 grub.img，将根分区标签从 userdata 改为 linxroot
python3 dualboot/patch_grub.py --in work/grub.img --out out/grub_linxroot.img

# 4. 编译 64 KiB 裸机双系统菜单（需要 clang / ld.lld / llvm-objcopy / llvm-readelf）
python3 dualboot/pack_dualboot.py build-stub --out out/stub.bin

# 5. 打包 96 MiB 单分区双系统 boot_a（加上 --avbtool / --key / --rollback-index 可一步签发并交叉验签）
python3 dualboot/pack_dualboot.py pack \
  --stub out/stub.bin \
  --kubuntu-boot work/boot.img \
  --android-boot backups/boot_a_live.img \
  --out out/dualboot_boot_a.img \
  --avbtool /path/to/avbtool.py \
  --key /path/to/testkey_rsa4096.pem \
  --rollback-index 1770249600 \
  --vbmeta backups/vbmeta_a_live.img

# 6. 独立纯 Python AVB 复核（零外部工具依赖）
python3 dualboot/pack_dualboot.py verify \
  --image out/dualboot_boot_a.img \
  --vbmeta backups/vbmeta_a_live.img \
  --expected-pubkey-sha1 2597c218aae470a130f61162feaae70afd97f011 \
  --expected-rollback 1770249600

# 7. 切分 rootfs.img 并打包到纯 ASCII 9008 暂存目录
python3 dualboot/stage_9008.py \
  --plan out/gpt/linux-gpt-plan.json \
  --gpt-primary out/gpt/gpt-primary.linux.bin \
  --gpt-backup out/gpt/gpt-backup.linux.bin \
  --grub out/grub_linxroot.img \
  --rootfs work/rootfs.img \
  --boot-a out/dualboot_boot_a.img \
  --restore-boot-a backups/boot_a_live.img \
  --out-dir C:/y700_9008_stage
```

完整的原理、前置安全检查、Stage 2 零数据风险冒烟、`f2fs-shrink` 在线缩容红线、9008 刷写与无损回滚流程，请务必通读 [第一步完整教程](../docs/01-dual-boot.md) 后再动手操作。
