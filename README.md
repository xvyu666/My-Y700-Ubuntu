# 我的 Y700 刷 Ubuntu 系统

**联想拯救者 Y700 三代 · TB321FU · Kubuntu 26.04 · KDE Plasma 6 · ARM64**

我希望在平板上**不解 BL、不清空 Android**，刷入 Kubuntu 26.04 双系统，并在进入桌面后也能顺手用手指打字、切换窗口、翻页和写代码。这个项目完整整理了免解 BL 绿锁双系统的原理与离线参考脚本、7.2.6 内核复建核对方式，以及日常使用的触屏键盘、右侧胶囊和桌面布局源码包。

[交给 AI 的交接提示词](docs/06-agent.md)　·　[AGENTS.md](AGENTS.md)　·　[参考机实录](docs/00-case.md)　·　[离线双系统工具集](dualboot/README.md)　·　[7.2.6 内核构建](kernel/README.md)

[第一步 · 免解 BL 刷入双系统](docs/01-dual-boot.md)　·　[第二步 · 复刻触屏桌面](docs/02-components.md)　·　[手动教程](docs/03-manual.md)　·　[测试记录](docs/05-validation.md)

![参考机键盘和右侧菜单截图组合示意](docs/images/cover.png)

[查看完整键盘截图](docs/images/keyboard.png)　·　[离线交互预览](preview.html)

> **使用范围与安全边界**　免解 BL 绿锁流程在国行 `TB321FU`（SM8650P / CSOT 面板 / `ZUXOS 1.5.10.184` / 活动槽 `_a`）上完成实机验证，不承诺海外版、其他面板或未验证固件版本兼容。仓库**不含**高通 9008 引导（`.melf`）、`QSaharaServer` / `fh_loader`、系统镜像、专有固件或签名私钥；所有 Python 双系统脚本均为离线构建/校验工具，AI 入口 `tools/agent.py` 默认只读且不自动刷机。已经进入 Kubuntu 的用户可直接从第二步开始。

## 先让 AI 识别现场

解压项目后，把[交接卡](docs/06-agent.md)发给能运行终端的 AI。两条命令按当前所在环境二选一，默认只检查。

| 环境 | 只读入口 |
|---|---|
| 电脑连接一台获授权的 Android | `python -B tools/agent.py android` |
| 已进入 Kubuntu 的平板 | `/usr/bin/python3 -B tools/agent.py ubuntu` |

原机已有自定义组件时，返回 `existing_setup` 和退出码 3，提示保留现场。全新账户检查通过后才可按[操作说明](AGENTS.md)安装。`tools/agent.py` 不自动刷写分区或操作系统。

## 01　免解 BL 绿锁刷入 Kubuntu 双系统（保留 Android）

[第一步完整教程](docs/01-dual-boot.md)覆盖从原厂锁 BL Android 到 Kubuntu 26.04 双系统的完整工程闭环，配套脱敏离线工具位于 [dualboot/](dualboot/README.md)：

| 阶段 | 核心动作与配套工具 |
|---|---|
| 阶段 0 · 只读体检 | `tools/check-device.py android` + `dualboot/pack_dualboot.py inspect`，核对机型、活动槽 `_a` 与本机 `vbmeta_a` 是否信任 AOSP `testkey_rsa4096` 及精确 `rollback_index` |
| 阶段 1 · 全离线构建 | `dualboot/plan_gpt.py`（划出 `linux_esp` + `linxroot`，锁定 `sda1..15` 不动）、`dualboot/patch_grub.py`（`PARTLABEL=userdata` → `linxroot`）、`dualboot/pack_dualboot.py`（编译 64 KiB 裸机菜单、打包 96 MiB `boot_a`、签绿锁并纯 Python 独立 RSA-4096 验签）、`dualboot/stage_9008.py`（校验 ext4 并按 `<= 1.5 GiB` 分片） |
| 阶段 2 · 零数据风险冒烟 | 仅刷 `LUN4 boot_a`（`dualboot/flash_9008.ps1 -Mode SmokeBootOnly`），先验通 3 秒双系统菜单与切回 Android，不行 3 秒无损刷回原 `boot_a` |
| 阶段 3 · 缩容与落盘 | 清理 APEX 解压缓存 → `dualboot/src/f2fs-shrink.c` 在线无损缩容 `/data` → **立刻关机进 9008** → 写入 GPT / `linux_esp` / `linxroot` / `boot_a` 并强制 SHA-256 回读校验后重启 |
| 阶段 4 · 首启扩容与验收 | 进入 Kubuntu 执行 `sudo resize2fs`，运行 `python3 tools/check-device.py ubuntu` 核对双侧启动与分区标签 |

**绝对红线：严禁将 Linux 根文件系统写入 `userdata`；严禁切到不可用的 B 槽；F2FS 缩容后严禁先重启进 Android，必须立刻进 9008 写新 GPT。**

### 实机案例 · 7.2.6 内核与息屏花屏

原版 7.1.1 在这台 CSOT 平板上出现过唤醒花屏，系统截图看起来却正常。最后采用了 [社区发布的 7.2.6-12 内核](https://github.com/Gervasio1111/archlinux-tb321fu/releases/tag/tb321fu-repo)，保留原内核备用。机主在 60 Hz 下确认自动和按键唤醒恢复正常。暂未定位到单一补丁。

[构建说明](kernel/README.md)包含固定版配方、387 条 Armada 补丁记录和 4 个额外补丁、工具链、CSOT 设备树选择及验证和回退记录。下列命令仅核对当前版本、内核配置及模块文件。桌面安装器不会更换内核。

```bash
python3 -B tools/kernel-reference.py --running
```

## 02　复刻我的触屏桌面

<table>
<tr><td align="center" width="42%"><img src="docs/images/fixed.png" height="310" alt="快捷控制菜单"></td><td align="center" width="42%"><img src="docs/images/shortcuts.png" height="310" alt="可编辑的快捷键"></td><td align="center"><img src="docs/images/wheel-rail.png" height="310" alt="滚轮"></td></tr>
<tr><td align="center">快捷控制</td><td align="center">分类快捷键</td><td align="center">侧边滚轮</td></tr>
</table>

| 组件 | 我改了什么 | 单独安装 |
|---|---|---|
| [改良输入法](components/keyboard) | Fcitx5 触屏键盘，日常、悬浮、开发模式，方向键、组合键和听写入口 | `python3 install.py install keyboard` |
| [右侧小菜单](components/sidebar) | 可拖动胶囊、方向锁、返回桌面、分类快捷键、滚轮和性能入口 | `python3 install.py install sidebar` |
| [桌面布局](components/desktop) | 顶栏 HUD、居中浮动 Dock、无侧栏时显示的辅助球 | `python3 install.py install desktop` |

<img src="docs/images/hud.png" width="352" alt="CPU 0% · GPU 34% · -1.4 W">

左侧数字依次为 CPU 使用率、GPU 频率相对上限的比例和电池端功率。负号表示放电，不能用 GPU 这一项直接判断负载。

### 一次安装三项

先按[依赖和首次设置](docs/02-components.md)准备环境。在平板的 KDE Wayland 终端进入项目目录，用普通账户运行。

```bash
python3 install.py plan all
python3 install.py install all
python3 install.py verify all
```

完成 Fcitx5 设置，保存工作并重新登录。用 `python3 tools/layout.py` 预览面板，确认后用 `python3 tools/layout.py --apply` 添加空闲边缘的面板。已有面板保留，调整方法见[手动布局](docs/03-manual.md#panels)。自动弹键盘、微信语音、性能档位、刷新率和充电保护见[可选增强](docs/04-extras.md)。

### 本地预览与验证

下载源码后双击 [preview.html](preview.html) 可离线切换实机截图、勾选组件、查看对应命令。网页不执行安装。预览图来自参考机的日常版本，新打包版本在临时目录验证过构建和文件回退，仍需全新桌面账户体验测试。

- [实测范围、已知问题和测试命令](docs/05-validation.md)
- [来源、许可和分发范围](NOTICE.md)
- [报告兼容性与保护隐私](CONTRIBUTING.md)

这是个人适配记录，与联想、Canonical、KDE 和微信官方无隶属关系。
