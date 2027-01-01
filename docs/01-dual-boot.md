# 第一步 · 免解 BL 绿锁刷入 Kubuntu 26.04 双系统（保留 Android）

[返回首页](../README.md)　/　[参考机实录](00-case.md)　/　[离线脚本说明](../dualboot/README.md)　/　[已有 Linux，直接复刻桌面](02-components.md)

本页记录并整理了在 **联想拯救者 Y700 三代（国行 `TB321FU` / `SM8650P` / `ZUXOS 1.5.10.184` / CSOT 面板 / 活动槽 `_a`）** 上，**无需解锁 Bootloader、无需清空 Android 数据**，通过原厂 AVB 绿锁信任链 + 9008 通道部署 **Android 16 + Kubuntu 26.04 LTS 双系统**的完整技术原理、离线打包工具与分步安全流程。

> **安全红线与适用边界（动手前必读）**
> 1. **必须先备份个人数据**：F2FS 在线缩容与 GPT 改写虽不清空 Android 数据，但任何分区表操作前都必须在电脑本地保存照片、文档、聊天记录与双重验证恢复信息，并确认本机对应的[联想官方恢复渠道](https://support.lenovo.com/)。
> 2. **只操作活动槽 `_a`，严禁切到 B 槽**：参考机实测 B 槽为旧版系统且 `slot-unbootable=yes`，动态分区映射落在 A 槽。请务必先核对本机当前槽位，**不要**盲目切换槽位。
> 3. **严禁直接照搬上游单系统安装步骤**：上游 [GUF296/ubuntu-y700-build-ci](https://github.com/GUF296/ubuntu-y700-build-ci/releases/tag/tb321fu-kubuntu2604-fcitx5-plasma-keyboard-clean-20260629) 的默认 `grub.img` 将 Linux 根分区指向 `PARTLABEL=userdata`，直接写入会覆盖 Android 的 `/data`。双系统必须先改写为独立的 `linxroot`。
> 4. **零专有二进制分发**：本仓库仅提供开源参考脚本与说明（见 [dualboot/](../dualboot/README.md)），**不包含**高通 9008 引导（`.melf`）、`QSaharaServer.exe` / `fh_loader.exe`、系统镜像、固件或签名密钥。海外版、非 CSOT 面板与其他固件版本均需先执行第 2 节只读体检，**不要套用参考机的 LBA 与回滚索引**。

---

## 1　核心原理：为什么可以免解 BL 保持绿锁双系统？

这套方案之所以能做到**不解 BL、不清盘、冷启动 3 秒选系统**，依赖四个互相咬合的工程条件：

1. **原厂绿锁 AVB 信任链（前置决定条件）**：参考机 `ZUXOS 1.5.10.184` 的 `abl_a` 与 `vbmeta_a` 对 `boot` 分区直接信任 **AOSP 公开 `testkey_rsa4096`**（公钥 SHA-1：`2597c218aae470a130f61162feaae70afd97f011`，`SHA256_RSA4096`，`rollback_index = 1770249600`）。只要新打包的 `boot_a` 严格满足精确 `96.00 MiB`（`100,663,296 B`）、GKI Boot v4、`AVBf` 页脚、相同公钥和相同/不低于原厂的 `rollback_index`，锁 BL 状态下 ABL 会直接放行并维持绿锁启动。
2. **单分区 `boot_a` 裸机双系统引导器（`TB32DB01`）**：把一段 64 KiB 无重定位 ARM64 裸机引导器（源码见 [dualboot/stub/](../dualboot/stub/)）作为内核入口打进 96 MiB 的 `boot_a`，紧随其后放置 72 字节 `TB32DB01` 清单、**Payload 0（Kubuntu 解压后的 ARM64 UEFI）** 和 **Payload 1（LZ4 压缩的原厂或 SukiSU Android 内核，带 IEEE CRC32 校验）**。开机过绿锁后在 `Display_Reserved` 帧缓冲绘制 3 秒选单，通过 SPMI 读取音量/电源键；检测到 Recovery 或关机充电模式时零延迟透传 Android。
3. **无损缩容 + 尾部独立双分区**：先用 Android 内核原生的 `F2FS_IOC_RESIZE_FS` ioctl 将 `sda16 (userdata)` 尾部腾出空间，再通过 9008 改写 LUN0 主/备 GPT（`sda1..sda15` 保护分区逐字节不动），把尾部拆为独立 EFI 分区 `sda17 (linux_esp)` 与根分区 `sda18 (linxroot)`。
4. **GRUB 等长改标**：`userdata` 与 `linxroot` 恰好同为 **8 字节 ASCII**，离线把上游 `grub.img` 中全部 `PARTLABEL=userdata` 与 `root_partlabel=userdata`（包括 `QCOMRAMP.EFI` 内嵌 `ustar`）精准等长替换为 `linxroot`，零偏移破坏。

最终 LUN0（4K 扇区）分区布局示意（以 512 GiB 机型划出 150 GiB 为例）：

```text
LUN0 (/dev/block/sda, 4096 B/sector)
├─ sda1 .. sda15   [保护红线 · 逐字节不动]  proinfo / lenovolock / persist / super / vbmeta_system ...
├─ sda16 userdata  [无损缩容至 ~306.8 GiB]  Android 16 应用与数据（原样保留）
├─ sda17 linux_esp [256 MiB · FAT32 ESP]    改造后的 GRUB（PARTLABEL=linxroot）
└─ sda18 linxroot  [149.75 GiB · ext4]      Kubuntu 26.04 LTS 根文件系统（首启在线 resize2fs 扩满）

LUN4 (/dev/block/sde)
└─ sde11 boot_a    [96.00 MiB · AVB 绿锁]   64 KiB 裸机双系统菜单 + Kubuntu UEFI + LZ4 Android 内核
```

```text
开机启动链
ABL (锁 BL · AVB 绿锁验签 boot_a)
  └─ 64 KiB 裸机双系统菜单（3 秒，Vol+/Vol- 切换，Power 确认；Recovery/充电自动直通 Android）
       ├─ [默认] Kubuntu 26.04 UEFI ──► sda17 (linux_esp / GRUB) ──► sda18 (linxroot)
       │                                    ├─ 7.2.6-12-tb321fu（升级后默认，见 kernel/README.md）
       │                                    └─ 7.1.1-g5df8e852ea72（基础镜像原版备用）
       └─ [切换] LZ4 解压 + CRC32 校验 ──► Android 16 原厂 / SukiSU 内核 ──► sda16 (userdata)
```

---

## 2　阶段 0 · 硬件与绿锁前置体检（100% 只读）

在电脑安装 Python 3.10+ 和 [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)，仅连接目标平板并授权 USB 调试。

### 2.1 记录 Android 启动属性基线

```powershell
python tools/check-device.py android --save android-before.json
```

核对机型为 `TB321FU` 及三项初始属性（参考机为 `flash.locked=1`、`device_state=locked`、`verifiedbootstate=green`）。该文件留作日后回到 Android 时用 `--compare android-before.json` 对照，**不要提交到 Git**。

### 2.2 核对活动槽位、B 槽状态与存储空间

```bash
adb shell getprop ro.boot.slot_suffix   # 参考机为 _a；若为 _b 请勿照抄 LUN4 LBA
adb shell df -h /data                   # 确认 /data 剩余空间充足（划 150 GiB 建议剩余 >= 180 GiB）
```

### 2.3 提取本机关键只读备份（用于离线规划与 3 秒回滚）

如果你已有 Root（如已通过 9008 刷入绿锁 GKI SukiSU）或可直接通过 9008 回读，请先将以下 **5 份本机原厂文件**备份到电脑的 `backups/` 目录（**切勿公开上传**）：

| 备份文件 | 来源（参考机路径） | 用途 |
|---|---|---|
| `backups/boot_a_live.img` | `/dev/block/by-name/boot_a`（精确 96 MiB） | 打包进双系统的 Android 侧内核 + 3 秒一键回滚镜像 |
| `backups/vbmeta_a_live.img` | `/dev/block/by-name/vbmeta_a`（64 KiB） | 交叉核验本机 `abl_a` 信任的 `boot` 链公钥 |
| `backups/sda-gpt-primary.bin` | LUN0 `LBA 0..5`（24,576 B） | 离线 GPT 划区输入 + 原厂 GPT 恢复备份 |
| `backups/sda-gpt-backup.bin` | LUN0 尾 5 个 4K 扇区（20,480 B） | 离线 GPT 划区输入 + 原厂 GPT 恢复备份 |
| `LUN4 boot_a 起始扇区号` | 核对 `sde` GPT 中 `boot_a` 的 `start_sector` | 参考机为 `112006`（4K LBA）；不同固件必须现场核对，不可盲猜 |

若具备 ADB Root，可用纯只读命令导出前四份并查看 `boot_a` 起始 LBA：

```bash
adb shell "su -c 'dd if=/dev/block/by-name/boot_a of=/data/local/tmp/boot_a_live.img bs=4096'"
adb shell "su -c 'dd if=/dev/block/by-name/vbmeta_a of=/data/local/tmp/vbmeta_a_live.img bs=4096'"
adb shell "su -c 'dd if=/dev/block/sda of=/data/local/tmp/sda-gpt-primary.bin bs=4096 count=6'"
# 计算总 4K 扇区数并导出尾 5 扇区（Backup GPT）
adb shell "su -c 'TOT=\$(( \$(blockdev --getsize64 /dev/block/sda) / 4096 )); dd if=/dev/block/sda of=/data/local/tmp/sda-gpt-backup.bin bs=4096 skip=\$((TOT-5)) count=5'"
# 读取 LUN4 boot_a (sde11) 的精确 4K 起始扇区（sysfs start 单位为 512B，除以 8 得 4K LBA）
adb shell "su -c 'P=\$(basename \$(readlink -f /dev/block/by-name/boot_a)); echo \$P start_4k=\$(( \$(cat /sys/class/block/\$P/start) / 8 )) size_4k=\$(( \$(cat /sys/class/block/\$P/size) / 8 ))'"
```

把 4 个文件 `adb pull` 回电脑 `backups/`（并清理 `/data/local/tmp/` 临时副本）后，立刻用本仓库纯 Python 工具检查你的固件是否具备绿锁免解条件：

```bash
python3 dualboot/pack_dualboot.py inspect \
  --boot backups/boot_a_live.img \
  --vbmeta backups/vbmeta_a_live.img
```

**放行判定（Gate 0）**：
- `boot.algorithm` 为 `SHA256_RSA4096`、`boot.header_version == 4`、`boot.size_bytes == 100663296`；
- `boot.matches_aosp_testkey` 与 `vbmeta.boot_pubkey_in_vbmeta` 均为 `true`（公钥 SHA-1 为 `2597c218aae470a130f61162feaae70afd97f011`）；
- 记下本机输出的 `boot.rollback_index`（参考机 `ZUXOS 1.5.10.184` 为 `1770249600`）。

> **若 `matches_aosp_testkey` 为 `false`**：说明你的固件未使用 AOSP 公开 testkey 验签 `boot_a`，**请在此停下**，不要继续向锁 BL 设备刷入自签 `boot_a`（会被 ABL 绿锁拒绝）。

---

## 3　阶段 1 · 准备上游素材与全离线构建（0 写入平板）

### 3.1 需要用户自备的外部文件

以下文件均不随本仓库分发，请按各自上游渠道自行获取并核对校验值：

| 类别 | 获取来源与核对要点 |
|---|---|
| Kubuntu 26.04 基础镜像（4 个分卷） | 从 [GUF296/ubuntu-y700-build-ci Release](https://github.com/GUF296/ubuntu-y700-build-ci/releases/tag/tb321fu-kubuntu2604-fcitx5-plasma-keyboard-clean-20260629) 下载 `boot.img.7z`、`grub.img.7z`、`rootfs.img.7z.000`、`rootfs.img.7z.001`，核对 SHA-256 与 [dualboot/reference.json](../dualboot/reference.json) 完全一致后解压得到 `boot.img`、`grub.img`（256 MiB）、`rootfs.img`（20 GiB ext4） |
| AOSP AVB 工具与公钥对应私钥 | 从 [AOSP `platform/external/avb`](https://android.googlesource.com/platform/external/avb/) 获取 `avbtool.py` 与 `test/data/testkey_rsa4096.pem`（以及 OpenSSL，Windows 可用 Git 自带 `openssl`） |
| 交叉编译工具链（用于编译 `stub.bin` 与 `f2fs-shrink`） | `clang` + `ld.lld` + `llvm-objcopy` + `llvm-readelf`（编译 64 KiB 裸机菜单），以及 `zig cc -target aarch64-linux-musl` 或 `aarch64-linux-musl-gcc`（静态编译 ARM64 `f2fs-shrink`） |
| 高通 9008 工具与 SM8650 引导 | 用户自备 `QSaharaServer.exe`、`fh_loader.exe`（或对应平台的开源 EDL 工具）与适用于 TB321FU（SM8650）的 Firehose `.melf` 引导文件；Windows 需安装高通 HS-USB QDLoader 9008 驱动 |

### 3.2 离线生成 LUN0 GPT 方案与一键恢复 XML

以从 512 GiB `userdata` 尾部划出 **150 GiB**（`256 MiB linux_esp` + `149.75 GiB linxroot`）为例（256 GiB 机型可酌情改为 `--linux-gib 64` 或 `80`）：

```bash
python3 dualboot/plan_gpt.py \
  --primary backups/sda-gpt-primary.bin \
  --backup backups/sda-gpt-backup.bin \
  --out-dir out/gpt \
  --linux-gib 150
```

脚本会自动断言 `sda1..sda15` 逐字节不变、重算主/备 GPT 全部 CRC32，并输出：
- `out/gpt/linux-gpt-plan.json`（记下里面的 **`sda16_userdata.safe_f2fs_shrink_4k_blocks`**，已预留 16 MiB 安全余量！）
- `out/gpt/gpt-primary.linux.bin`、`out/gpt/gpt-backup.linux.bin`
- `out/gpt/rawprogram0_gpt_apply.xml` 与 **`out/gpt/rawprogram0_gpt_restore.xml`**（恢复原厂 GPT 用）

### 3.3 离线改造 GRUB ESP 镜像（`userdata` → `linxroot`）

```bash
python3 dualboot/patch_grub.py \
  --in work/grub.img \
  --out out/grub_linxroot.img
```

确认输出 JSON 中 `replaced_partlabel >= 4`、`has_ustar == true` 且文件长度保持 `268,435,456 B`（256 MiB）一字节不差。

### 3.4 编译 64 KiB 裸机双系统菜单并打包、签发、验签 `boot_a`

```bash
# 1. 从 dualboot/stub/ 源码编译 64 KiB 无重定位 ARM64 引导器
python3 dualboot/pack_dualboot.py build-stub --out out/stub.bin

# 2. 打包 96 MiB Boot v4 双系统 boot_a，并使用 AOSP avbtool 签绿锁 + 交叉验签
#    请将 --rollback-index 与 --boot-start-sector 替换为你阶段 0 实测的数值
python3 dualboot/pack_dualboot.py pack \
  --stub out/stub.bin \
  --kubuntu-boot work/boot.img \
  --android-boot backups/boot_a_live.img \
  --out out/dualboot_boot_a.img \
  --default-os linux \
  --timeout-ms 3000 \
  --avbtool /path/to/avbtool.py \
  --key /path/to/testkey_rsa4096.pem \
  --rollback-index 1770249600 \
  --vbmeta backups/vbmeta_a_live.img \
  --boot-start-sector 112006 \
  --xml-out out/rawprogram4_boot_a.xml
```

> 若在 Windows 遇到 OpenSSL 中文路径问题，`pack_dualboot.py` 已自动在纯 ASCII 临时目录执行签名，且签完后自动运行纯 Python 独立验签。你也可以随时手动复核：
>
> ```bash
> python3 dualboot/pack_dualboot.py verify \
>   --image out/dualboot_boot_a.img \
>   --vbmeta backups/vbmeta_a_live.img \
>   --expected-pubkey-sha1 2597c218aae470a130f61162feaae70afd97f011 \
>   --expected-rollback 1770249600
> ```

### 3.5 切分 `rootfs.img` 并生成纯 ASCII 9008 暂存目录

32 位 `fh_loader.exe` 对单个待写文件存在 `< 2 GiB` 限制且对非 ASCII 路径敏感。使用 `stage_9008.py` 校验 `rootfs.img` 的 ext4 超级块（`0xEF53`）并按 `1.5 GiB` 分片（同时把原厂 `boot_a_live.img` 一并放进去做 3 秒回滚兜底）：

```bash
python3 dualboot/stage_9008.py \
  --plan out/gpt/linux-gpt-plan.json \
  --gpt-primary out/gpt/gpt-primary.linux.bin \
  --gpt-backup out/gpt/gpt-backup.linux.bin \
  --grub out/grub_linxroot.img \
  --rootfs work/rootfs.img \
  --boot-a out/dualboot_boot_a.img \
  --restore-boot-a backups/boot_a_live.img \
  --boot-a-start-sector 112006 \
  --out-dir C:/y700_9008_stage
```

---

## 4　阶段 2 · 零数据风险冒烟（先只刷 `boot_a`，不动分区表）

**强烈建议先做这一步！** 本阶段完全不缩容 `/data`、不改 LUN0 GPT，仅写入 96 MiB 的 `LUN4 boot_a`，专门用来验证最关键的未知项：**锁 BL 绿锁能否放行我们签出的 `boot_a` 并弹出 3 秒双系统菜单，且切回 Android 一切正常**。

1. 确认平板电量 `>= 50%`，先在 Windows 跑一次默认 Dry-Run 核对清单 SHA-256：
   ```powershell
   powershell -ExecutionPolicy Bypass -File dualboot/flash_9008.ps1 `
     -StageDir C:\y700_9008_stage `
     -ToolsDir C:\path\to\9008_tools `
     -Programmer C:\path\to\sm8650_prog.melf `
     -Mode SmokeBootOnly
   ```
2. 让平板进入高通 9008 模式（彻底关机 → 按住**音量上键**插**主 USB-C 口**直连电脑主板 USB 口，设备管理器出现 `Qualcomm HS-USB QDLoader 9008 (COMx)`；或有 Root 时可执行 `adb reboot edl`）。
3. 加上 `-Apply` 仅刷 `boot_a` 并做 SHA-256 回读校验后自动重启：
   ```powershell
   powershell -ExecutionPolicy Bypass -File dualboot/flash_9008.ps1 `
     -StageDir C:\y700_9008_stage `
     -ToolsDir C:\path\to\9008_tools `
     -Programmer C:\path\to\sm8650_prog.melf `
     -Mode SmokeBootOnly -Apply
   ```
4. **实机验收**：
   - 开机通过绿锁后，屏幕下方应弹出 **3 秒双系统菜单**；
   - 在 3 秒内按**音量下键**选中 **Android 16** 并按**电源键**确认（此时尚未创建 Linux 分区，先不要进入 Kubuntu）；
   - 回到 Android 桌面后，再次运行 `python tools/check-device.py android --compare android-before.json`，确认仍为锁定绿锁状态且数据与 Root 完好。
   - 若绿锁拦截或黑屏：强关进 9008，用 `-Mode RestoreBoot -Apply` 刷回原 `boot_a_live.img` 即可 3 秒无损复原。

---

## 5　阶段 3 · 无损缩容 `/data`（F2FS）并 9008 落盘 Kubuntu

仅在阶段 2 冒烟通过后执行本节。

### 5.1 静态编译 ARM64 `f2fs-shrink`

源码位于 [dualboot/src/f2fs-shrink.c](../dualboot/src/f2fs-shrink.c)，先在宿主跑舍入自检，再静态交叉编译为 ARM64 可执行文件：

```bash
# 使用 zig（Windows/Linux/macOS 通用，零外部 sysroot）
zig cc -O2 -DF2FS_SELF_TEST_ONLY dualboot/src/f2fs-shrink.c -o out/f2fs-self-test && ./out/f2fs-self-test self-test
zig cc -target aarch64-linux-musl -static -O2 dualboot/src/f2fs-shrink.c -o out/f2fs-shrink-arm64
```

### 5.2 清理已解压 APEX 缓存 + 在线缩容 `/data`

```bash
# 1. 推送并执行只读探测，核对当前 F2FS 块数、可用空间与分区字节数
adb push out/f2fs-shrink-arm64 /data/local/tmp/f2fs-shrink
adb shell "su -c 'chmod 755 /data/local/tmp/f2fs-shrink && /data/local/tmp/f2fs-shrink probe /dev/block/by-name/userdata'"

# 2. 清理已解压 APEX 缓存（防缩容后 dm-verity 触发重启循环）
adb shell "su -c 'rm -rf /data/apex/decompressed/*.decompressed.apex'"

# 3. 执行 F2FS 在线缩容：
#    PART_BYTES 与 OLD_BLOCKS 填上面 probe 输出的 partition_bytes / blocks
#    LIMIT_BLOCKS 填 out/gpt/linux-gpt-plan.json 中的 sda16_userdata.safe_f2fs_shrink_4k_blocks
adb shell "su -c '/data/local/tmp/f2fs-shrink shrink /dev/block/by-name/userdata <PART_BYTES> <OLD_BLOCKS> <LIMIT_BLOCKS>'"
```

确认终端输出 `VERIFIED: both F2FS superblocks fit the planned partition` 后，**立刻进入下一步**。

> **核心铁律：缩容成功后严禁重启回 Android！**
> 必须**立刻直接关机或 `adb reboot edl` 进入 9008**。如果此时重启回 Android，`fs_mgr` 会在挂载 `/data` 前检测到底层 `sda16` 分区仍为旧大小，从而把刚缩好的 F2FS 重新撑满，导致下一步写新 GPT 时截断文件系统！

### 5.3 9008 全量写入 GPT + `linux_esp` + `linxroot` + `boot_a`

在平板处于 9008 模式后，执行完整刷写（全过程约 8～12 分钟，取决于 USB 线与主板接口速度）：

```powershell
powershell -ExecutionPolicy Bypass -File dualboot/flash_9008.ps1 `
  -StageDir C:\y700_9008_stage `
  -ToolsDir C:\path\to\9008_tools `
  -Programmer C:\path\to\sm8650_prog.melf `
  -Mode FullLinux -Apply
```

脚本按顺序执行：
1. Sahara v3 上传 SM8650 Firehose 引导；
2. Firehose 写入 LUN0：`BackupGPT` → `PrimaryGPT` → `sda17 (linux_esp, 256 MiB)` → `sda18 (linxroot, 20 GiB 分片)`（`sda1..sda16` 全程只读未写）；
3. Firehose 写入 LUN4：`boot_a`（96 MiB 绿锁双系统镜像）；
4. **强制回读校验**：从平板回读 `PrimaryGPT`（24 KiB）与 `boot_a`（96 MiB），与 `stage_manifest.json` 的 SHA-256 做 **100% 逐字节比对**，全部一致后才发送 `--reset` 复位重启。

---

## 6　阶段 4 · 首次进入 Kubuntu 扩容与双侧验收

复位后开机默认 3 秒自动进入 Kubuntu 26.04 LTS KDE Wayland 桌面。

### 6.1 在线扩满 `linxroot` 根分区（20 GiB → 目标容量）

刚刷入的 `rootfs.img` 内部 ext4 文件系统为 20 GiB，在 Kubuntu 终端（Konsole）执行在线无损扩容即可用满整个 `sda18`：

```bash
ROOT_DEV="$(findmnt -no SOURCE /)"
sudo resize2fs "$ROOT_DEV"
df -h /
```

### 6.2 推荐的平板基础调优（按需手动配置）

- **关闭 SM8650 硬件旋转防画面接缝掉线**：在 `/etc/environment.d/90-tb321fu-tablet.conf` 加入 `KWIN_ENABLE_HW_ROTATION=0`、`MOZ_ENABLE_WAYLAND=1`、`MOZ_USE_XINPUT2=1`。
- **WCN7850 Wi-Fi 稳连**：在 `/etc/NetworkManager/conf.d/22-tb321fu-wifi.conf` 关闭随机 MAC 与 Wi-Fi 省电（`wifi.powersave=2`）。
- **低电 3% 强制安全关机**：在 `/etc/UPower/UPower.conf.d/70-tb321fu-low-battery.conf` 设置 `PercentageAction=3.0` 与 `CriticalPowerAction=PowerOff`，避免 s2idle 耗干死机。
- **内存与开发上限**：可按需启用 zstd zram 或 swap，并将 `fs.inotify.max_user_watches` 调至 `524288`。
- **升级 7.2.6-12 内核修复 CSOT 息屏唤醒花屏**：参见 [7.2.6 内核构建与核对说明](../kernel/README.md)（建议始终保留原 7.1.1 内核作为 GRUB 备用项）。

### 6.3 双侧冷启动与分区验收

在 Kubuntu 终端进入本项目目录运行只读验收（无需 root）：

```bash
python3 tools/check-device.py ubuntu
findmnt -n -o TARGET,MAJ:MIN,FSTYPE /
uname -r
kscreen-doctor -o
```

参考机为 `TB321FU`、`aarch64`、CSOT 面板，`userdata`、`linux_esp`、`linxroot` 三个分区标签均独立可见且 `root_is_linxroot` 为 `true`。请在方便现场操作时完成以下验收清单：

- [ ] 冷启动分别进入 Kubuntu 与 Android，核对 Android 照片、应用与联网完好，并在 Android 下运行 `python tools/check-device.py android --compare android-before.json` 对照锁状态。
- [ ] Linux 默认入口进入桌面，`uname -r` 与所选内核一致，GRUB 备用内核入口可用。
- [ ] 横屏 2560×1600、60 Hz，短按电源键熄屏 10 秒后再短按唤醒，直接观察实物画面（不要仅看截图）。
- [ ] 记录 Wi-Fi、音频、旋转、充电与唤醒表现，确认基础双系统稳定后再进入第二步安装触屏桌面组件。

---

## 7　阶段 5 · 无损回滚与应急恢复

- **3 秒回到原厂单系统 Android（保留数据，不改分区）**：进入 9008 模式，运行 `flash_9008.ps1 -Mode RestoreBoot -Apply`（或直接用 9008 工具把 `backups/boot_a_live.img` 刷回 LUN4 `boot_a`）。
- **彻底回收 Linux 空间恢复原厂满容量 `userdata`**：先按上一步刷回原厂 `boot_a` 确认能正常进 Android，再进 9008 刷入 `out/gpt/rawprogram0_gpt_restore.xml`（回写 `gpt-primary.before.bin` 与 `gpt-backup.before.bin`）；Android 下次启动时 `fs_mgr` 会自动按原分区表重新扩展 F2FS。
- **Linux 新内核无法启动**：在 GRUB 菜单选择保留的备用内核进入桌面；若 Android 正常而 Linux 异常，先备份 Android 再排查，**不要在 Android 或未知工具下直接删除未知分区**。本仓库的 `install.py remove` 仅管理第二步的用户级桌面文件。

[继续第二步：复刻触屏桌面 →](02-components.md)
