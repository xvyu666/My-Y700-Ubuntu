# 参考机实录 · 从原厂 Android 到免解 BL 绿锁双系统

[项目首页](../README.md)　/　[第一步：双系统完整教程](01-dual-boot.md)　/　[离线脚本说明](../dualboot/README.md)　/　[交给 AI](../AGENTS.md)

本页记录参考机（国行 **Lenovo Legion Y700 三代 / `TB321FU` / 16+512 / CSOT 面板 / `ZUXOS 1.5.10.184` / 活动槽 `_a`**）从原厂锁 BL 绿锁 Android 部署为 **Android 16 + Kubuntu 26.04 LTS 双系统** 的实测时间线、AVB 验链结果与边界说明。

完整的可复现离线打包与刷机流程见 [第一步教程](01-dual-boot.md)；已有 Kubuntu 的读者可以直接进入 [第二步](02-components.md)。

## 当时具体发生了什么

以下均为北京时间。原始资料包含私人信息，本页仅保留与工程复现直接相关的脱敏记录。

| 时间 | 设备或操作记录 | 对复现的意义 |
|---|---|---|
| 2026-12-30 19:51 | Android 只读输出三项启动属性（`flash.locked=1`、`device_state=locked`、`verifiedbootstate=green`），并离线核验本机 `boot_a` 与实时 `vbmeta_a` 均信任 AOSP `testkey_rsa4096`（`2597c218...`，`rollback_index=1770249600`） | 确立免解 BL 绿锁前置基线，确认无需解锁 BL 即可签发同链 `boot_a` |
| 2026-12-31 05:08 | 单分区 `boot_a` 绿锁双系统 3 秒菜单首次点亮，从菜单切回 Android 桌面后，设备再次返回槽位 `_a`、`verifiedbootstate=green`、`flash.locked=1` | 实证锁 BL 绿锁状态下可放行自签 `TB32DB01` 双系统 `boot_a` 并无损切回 Android |
| 2026-12-31 15:02 | 校验 GUF296 Kubuntu 26.04 四个 `.7z` 镜像 SHA-256；离线将 `grub.img` 中 `PARTLABEL=userdata` 等长替换为 `linxroot`，生成 `sda17 (linux_esp, 256 MiB)` + `sda18 (linxroot, 149.75 GiB)` 离线 GPT（`sda1..sda16` 零伤），并签发及独立 RSA-4096 验签 Kubuntu/Android 绿锁 `boot_a` | 完整跑通 Kubuntu 双系统离线构建与纯 Python AVB 交叉验签 |
| 2026-12-31 15:16 至 15:32 | 通过高通 9008（Sahara v3 + Firehose，rootfs 按 `<= 1.5 GiB` 分片）写入 LUN0 与 LUN4 `boot_a`，完成 Primary GPT 与 `boot_a` 100% SHA-256 回读校验并复位；一次点亮 Kubuntu 26.04 KDE 桌面，并在线 `resize2fs` 扩满至 148 GiB | 实证全套 9008 写入、回读校验与 Kubuntu 首次启动扩容闭环 |
| 2027-01-01 | 升级 Linux 默认内核至 `7.2.6-12-tb321fu`（保留原版 `7.1.1` 作为备用项），机主实机确认横屏 60 Hz 自动与短按电源键唤醒显示恢复正常 | 解决原版 7.1.1 在 CSOT 面板上的唤醒花屏问题，详见 [7.2.6 构建记录](../kernel/README.md) |

## 哪些字段有实测值

| Android 属性 | 开始前 | 首次双系统菜单返回安卓 | 落盘 Kubuntu 之后 |
|---|---|---|---|
| `ro.boot.flash.locked` | `1` | `1` | 尚未补采 |
| `ro.boot.vbmeta.device_state` | `locked` | 未查询 | 尚未补采 |
| `ro.boot.verifiedbootstate` | `green` | `green` | 尚未补采 |

三列不互相补值。Linux 侧实机只读检查已确认 `userdata`、`linux_esp`（`vfat`）、`linxroot`（`ext4`）三个分区标签独立存在，且 `/` 挂载设备号与 `linxroot` 一致。单台设备实测不能保证海外版、不同面板或不同固件版本的兼容性，动手前必须先执行 [阶段 0 只读体检](01-dual-boot.md#2阶段-0--硬件与绿锁前置体检100-只读)。

## 如何补采最后一列

下次自行重启回到 Android 后，在已授权的电脑上运行 `python tools/agent.py android`（或 `python tools/check-device.py android --compare android-before.json`），核对机型与三项原始字段并记录日期即可。未获得机主许可时，AI 不得为了补资料而主动重启或切换系统。

[机器可读的脱敏记录](reference.json)仅描述历史样本。AI 必须现场读取目标设备，不能将示例作为检查通过的依据。
