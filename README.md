# 我的 Y700 刷 Ubuntu 系统

**联想拯救者 Y700 三代 · TB321FU · Kubuntu 26.04 · KDE Plasma 6 · ARM64**

我希望在平板上保留 Android，进入 Ubuntu 后也能用手指打字、切换窗口、翻页和写代码。这个项目记录了我的双系统经历，并把日常使用的键盘、右侧胶囊和桌面布局整理成了可以分开安装的源码包。

[交给 AI 的三段提示词](docs/06-agent.md)　·　[AGENTS.md](AGENTS.md)　·　[原机实录](docs/00-case.md)　·　[7.2.6 内核如何构建](kernel/README.md)

[第一步 · 双系统核对](docs/01-dual-boot.md)　·　[第二步 · 组件安装](docs/02-components.md)　·　[手动教程](docs/03-manual.md)　·　[测试记录](docs/05-validation.md)

![参考机键盘和右侧菜单截图组合示意](docs/images/cover.png)

[查看完整键盘截图](docs/images/keyboard.png)　·　[离线交互预览](preview.html)

> **使用范围**　只安装了 Android 的用户请先看第一步。首次双系统菜单出现后，Android 仍报告 `flash.locked=1` 和 `green`。当时的第二系统是 macOS，后来才换成 Kubuntu。没有找到换成 Kubuntu 后的 Android 复测。当前没有经过验证的原厂免解 BL 安装流程。项目不含完整镜像或分区写入工具，也不承诺海外版兼容。已经进入 Kubuntu 的用户可以从第二步开始。

## 先让 AI 识别现场

解压项目后，把[交接卡](docs/06-agent.md)发给能运行终端的 AI。两条命令按当前所在环境二选一，默认只检查。

| 环境 | 只读入口 |
|---|---|
| 电脑连接一台获授权的 Android | `python -B tools/agent.py android` |
| 已进入 Kubuntu 的平板 | `/usr/bin/python3 -B tools/agent.py ubuntu` |

原机已有自定义组件时，返回 `existing_setup` 和退出码 3，提示保留现场。全新账户检查通过后才可按[操作说明](AGENTS.md)安装。此工具不安装操作系统。

## 01　保留 Android，了解双系统

[案例与只读检查](docs/01-dual-boot.md)记录了参考机从已有双系统切换到 Kubuntu 的过程、两个启动菜单的关系、如何确认 Linux 根分区独立，以及怎样验证两侧启动。**保留 Android 时，请勿把 Linux 根文件系统写入 `userdata`。**

| 在哪里运行 | 核对命令 |
|---|---|
| 连接 Android 的电脑 | `python tools/check-device.py android` |
| 已安装 Kubuntu 的平板 | `python3 tools/check-device.py ubuntu` |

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
