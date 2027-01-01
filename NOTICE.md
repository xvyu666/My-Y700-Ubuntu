# 来源和分发说明

## 本仓库

- `components/keyboard` 与 `components/sidebar` 来自参考机的 Y700 本地开发版本，已按原文件的 GPL-3.0-only 标识和随附许可保留源码。移植版改动包括去掉固定用户编号、增加拼音回退、移除启动时自动调频、适配独立安装与服务冲突检查。详见 [GPL 文本](components/keyboard/LICENSES/GPL-3)。
- `BreezeKeyPanel.qml` 改编自 KDE Plasma Keyboard 6.6.4 的同名控件，保留 Devin Lin 的署名及 [LGPL-3.0-only](components/keyboard/LICENSES/LGPL-3)。`Layout.js` 文件头记录了 The Qt Company 2021 的中文布局来源。安装后还会读取发行版提供的 Plasma Keyboard 中文布局。上游见 [KDE Plasma Keyboard](https://invent.kde.org/plasma/plasma-keyboard)。
- 安装器、Agent 入口、内核核对工具、构建和布局脚本适用各文件的 SPDX 标记。完整 GPL 文本见 [LICENSE](LICENSE)。未另行标明许可的桌面和电源脚本、文档及实机截图仅随本项目展示，不额外授予再分发许可。
- 截图来源为本项目参考机的键盘测试窗口、浮动菜单、快捷键面板、滚轮和顶栏，展示历史使用效果。未打包私人桌面配置、浏览器资料、联系人、输入历史、快捷键个人备份、设备原始日志、网络凭据、门户授权或 SSH 密钥。

## 外部项目

| 项目 | 在本项目中的角色 |
|---|---|
| [GUF296 / tb321fu-linux](https://github.com/GUF296/tb321fu-linux) 和 [Kubuntu 构建记录](https://github.com/GUF296/ubuntu-y700-build-ci/releases/tag/tb321fu-kubuntu2604-fcitx5-plasma-keyboard-clean-20260629) | 系统适配背景、参考机最初基础版本。分区假设有差异，参阅[第一步](docs/01-dual-boot.md) |
| [archlinux-tb321fu](https://github.com/Gervasio1111/archlinux-tb321fu) 和 [armada-tb321fu](https://github.com/enij90/armada-tb321fu) | [7.2.6 预编译包及配方来源](kernel/README.md)。本仓库只提供说明、文件哈希及独立编写的核对工具，不分发上游源码包、内核、固件或设备树 |
| [Fcitx5](https://github.com/fcitx/fcitx5) 与 [WeTypeX-Next](https://github.com/FengYing1314/WeTypeX-Next) | 发行版输入框架与可选的微信输入法适配。仓库仅包含本机前端和集成代码 |
| [Plasma Scripting API](https://develop.kde.org/docs/plasma/scripting/api/) | 桌面面板脚本接口，具体参数参考本机 Plasma 6.6.4 |

第三方项目、名称、图标和商标归各权利人所有。外部链接不代表联合发布、担保或许可转授。
