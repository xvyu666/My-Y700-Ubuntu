# 第一步 · 保留 Android，核对 Kubuntu 双系统

[返回首页](../README.md)　/　[已有 Linux，直接复刻桌面](02-components.md)

**首次双系统菜单出现并回到安卓后，实际读数仍为 `flash.locked=1` 和 `green`。** 当时另一边是 macOS，详见[原机实录和两次设备输出](00-case.md)。缺少第二系统换成 Kubuntu 后的 Android 状态对照，也没有确认适用于原厂锁定 TB321FU 的厂商双系统安装入口。因此这里提供案例、检查工具和验收流程。只装有 Android 的读者请在第 2 节结束时停下。项目不提供绕过签名验证或安全启动的方法，不写入任何分区。

## 1　先看自己手上是哪台机器

“Y700 三代”是商品名。先在 Android 的「关于平板」核对型号，再记录销售地区、系统版本、剩余空间和能否正常更新。请勿公开序列号、IMEI、设备 ID、Wi-Fi 地址或账号。海外版、不同面板、不同引导固件都要独立验证。

建议在电脑本地保存照片与文档、应用内导出数据、双重验证恢复信息。随机打开几份备份确认可读，核实本机型号对应的[联想官方支持与恢复渠道](https://support.lenovo.com/)。没有可验证的备份、无法确认恢复方案时，保持原状。

## 2　只读记录 Android 状态

电脑安装 Python 3.10+ 和 [Android Platform Tools](https://developer.android.com/tools/releases/platform-tools)。只连接目标平板，在自己信任的电脑上按 [ADB 文档](https://developer.android.com/tools/adb)授权调试。打开解压后的项目目录，在终端执行以下命令。

```powershell
python tools/check-device.py android --save android-before.json
```

脚本仅读取机型、设备代号、Android 版本及下表三项，结果显示在本地，带 `--save` 会在电脑新建一份 JSON 记录，已有同名文件时停止。去掉选项则只显示。测试结束后可以关闭 USB 调试并撤销电脑授权。若提示多台设备、未授权或 unknown，请停止判断。

| 属性 | 参考机操作前 | 含义 |
|---|---|---|
| `ro.boot.flash.locked` | `1` | 系统报告刷写锁定 |
| `ro.boot.vbmeta.device_state` | `locked` | 启动链报告设备锁定 |
| `ro.boot.verifiedbootstate` | `green` | 当前启动验证状态为绿色 |

这些字段记录的是**当次 Android 启动**。相同读数不能证明可以新增系统，也不能还原安装过程。参见 [Android Verified Boot 启动流程](https://source.android.com/docs/security/features/verifiedboot/boot-flow)。

若已有安装前的读数，回到同一台平板的 Android 后用 `python tools/check-device.py android --compare android-before.json` 对照。没有原始记录时请保持未知，不能拿另一台机器代替。该工具不读取序列号，无法自动区分同型号设备。

> **到这里仍只有 Android？请不要继续执行 Linux 命令。** 本项目没有适用于该机型的原厂免解 BL 安装程序。若厂商或维护者提供适配该地区、固件、面板且受支持的安装流程，先确认它明确支持保留 Android，并备妥恢复介质。只有进入独立 Kubuntu 后才能继续。

## 3　这台参考机经历了什么

| 阶段 | 可确认的事实 |
|---|---|
| 2026-12-30 | Android 返回上面三项读数 |
| 2026-12-31 早期 | 05:08 机主确认菜单与 Android 桌面可用，设备再次返回 `green` 和 `1`。该次未查询 `vbmeta.device_state`，另一边为 macOS |
| 2026-12-31 后期 | 归档先前的第二系统，沿用已有双系统结构，换成 Kubuntu 26.04，进入 KDE 桌面 |
| 2027-01-01 | Linux 侧读到分开的 Android 数据、Linux 启动和根文件系统标签。默认内核与备用内核均保留 |

系统来源可参阅 [TB321FU Linux 项目](https://github.com/GUF296/tb321fu-linux) 和 [Kubuntu 26.04 基础发行记录](https://github.com/GUF296/ubuntu-y700-build-ci/releases/tag/tb321fu-kubuntu2604-fcitx5-plasma-keyboard-clean-20260629)。**该发行说明使用了 Android 的 `userdata`，与本机共存布局冲突。照搬会危及安卓数据。** 这里只用于追溯版本，不能将其当成本项目双系统安装步骤。

## 4　已有两个系统时怎么验收

进入 Kubuntu 后在项目目录运行以下命令。检查过程不需要 root。

```bash
python3 tools/check-device.py ubuntu
findmnt -n -o TARGET,MAJ:MIN,FSTYPE /
uname -r
kscreen-doctor -o
```

参考机为 `TB321FU`、`aarch64`、CSOT 面板。`userdata`、`linux_esp`、`linxroot` 三个标签均可见，`root_is_linxroot` 为 `true`。工具比较根挂载点和分区的设备号。标签存在不代表分区内容完整，其他布局、加密卷或权限不足也可能显示不匹配。遇到差异时不要修改标签来让检查通过。

```text
系统选择
├─ Android                 原应用和数据
└─ Kubuntu
   ├─ 7.2.6-12-tb321fu     参考机默认
   └─ 7.1.1-g5df8e852ea72  参考机备用
```

两个内核共用一个 Kubuntu。实际菜单名称可能不同。只在有恢复方案、保存工作且方便现场操作时做以下测试。

- [ ] 冷启动分别进入两边，核对 Android 的照片、应用和联网，重复第 2 节并在本地对照。
- [ ] Linux 默认入口进入桌面，`uname -r` 与所选内核一致。备用入口可用。
- [ ] 横屏 2560×1600、60 Hz。短按熄屏，等待 10 秒，再短按一次。直接观察实物，检查颜色、条纹、重影和触摸。
- [ ] 记录 Wi-Fi、声音、旋转、充电和唤醒异常，确认基础系统稳定后再装组件。

若新内核无法启动且菜单仍可用，选原有备用内核。若 Android 可用而 Linux 不可用，先备份 Android，再联系对应系统维护者。若菜单也不可达，走本机官方恢复渠道，先询问恢复是否会清除数据。不要通过删除未知分区尝试卸载。本仓库的 `remove` 只管理第二步的用户文件。

[继续第二步 →](02-components.md)
