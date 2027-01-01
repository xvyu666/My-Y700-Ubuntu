# 第二步 · 复刻我的 Y700 桌面

[首页](../README.md)　/　[双系统准备](01-dual-boot.md)　/　[手动安装](03-manual.md)　/　[可选增强](04-extras.md)

在已有 **Kubuntu 26.04 ARM64、Plasma 6.6、Wayland** 的系统中解压项目，用普通桌面账户在项目目录打开 Konsole。脚本不安装软件源、不改内核、不重启，也不会自动同意麦克风或远程控制权限。建议首次试用新建的 Linux 桌面账户，避免同旧版键盘及侧栏争用服务。

希望 AI 接手操作时，先看[交接卡](06-agent.md)。原机用户不要直接重装，先用 `/usr/bin/python3 -B tools/agent.py ubuntu` 检查同名服务。

## 1　准备依赖

```bash
python3 tools/check-device.py ubuntu
python3 install.py plan all
```

`plan` 列出每个文件的目标位置。请先检查本地软件源和 apt 提示的变更。若提示移除桌面或更换大量基础库，取消操作。下列命令按需选择，三项全装就运行全部。

```bash
# 共有依赖，假定 KDE Plasma 已正常运行
sudo apt install python3-dbus libnotify-bin qml6-module-org-kde-kirigami

# 键盘或侧栏
sudo apt install build-essential python3-gi python3-pyqt6 python3-pyqt6.qtqml \
  python3-pyqt6.qtquick layer-shell-qt qml6-module-org-kde-layershell \
  qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtquick-window

# 键盘
sudo apt install fcitx5 fcitx5-config-qt fcitx5-pinyin fcitx5-frontend-all \
  plasma-keyboard libfcitx5core-dev libfcitx5utils-dev libfcitx5config-dev

# 侧栏
sudo apt install libkscreen-dev qt6-base-dev libei-dev xdg-desktop-portal-kde

# 桌面
sudo apt install qml6-module-org-kde-plasma-plasma5support plasma-systemmonitor
```

原版系统以 Fcitx5 5.1.19 为基准。`check` 只检查桌面、基础命令和 Python 模块。开发头文件、动态库和不同发行版的插件兼容性以实际构建和登录测试为准。仅安装侧栏时，旋转、返回桌面和滚轮可以独立使用，文字输入与输入类快捷键需要 Fcitx5 和配套键盘。

## 2　选一种安装范围

| 希望得到的效果 | 安装命令 |
|---|---|
| 全部组件 | `python3 install.py install all` |
| 触屏键盘 | `python3 install.py install keyboard` |
| 右侧胶囊 | `python3 install.py install sidebar` |
| 顶栏、Dock 和辅助球所需组件 | `python3 install.py install desktop` |

例子中选择全部。单装时将三行中的 `all` 换成同一个组件名。

```bash
python3 install.py check all
python3 install.py install all
python3 install.py verify all
```

先编译，再写入用户目录。重复安装会跳过校验通过的组件，遇到同名文件、符号链接、已启用的旧版服务或已占用的会话名称时会停止。不要强行覆盖。如已有 `fcitx5-osk`、`y700-side` 或自定义焦点插件，请先记下启用状态，在新账户试用，或用旧版本的卸载方式退出旧服务。

## 3　第一次登录前后

**键盘**　在「系统设置 → 键盘 → 虚拟键盘」选择 Fcitx 5 的 Wayland 启动项，启用虚拟键盘。用 Fcitx 配置工具添加英语（美国）及拼音。系统若已安装 `wetypex.conf`，请将微信输入法加入当前输入法组，组件会优先使用它。不要再设置另一个键盘前端自动启动。保存工作，注销并重新登录。

1. 打开 Kate，点入空白文档。在应用启动器搜索 **Y700 Keyboard** 或点右侧键盘图标。
2. 试用日常、悬浮、开发三种模式。检查中文候选、数字、组合键、停靠与拖动。普通安装以手动唤出为主，点输入框自动弹出还需要[触摸辅助程序](04-extras.md)。
3. 微信语音需要额外适配、麦克风和相应授权，可能联网。先用无敏感信息的短句测试。不要在密码框测试真实密码。

**侧栏**　登录后从屏幕右侧的胶囊展开，点「快捷键」切换分类，长按拖动排序。滚轮若请求桌面门户授权，请核对请求来自刚刚启动的组件，只在需要滚动时授权。拒绝后可继续使用其他功能。性能档位需要可选管理员工具，默认不会调整频率。

**桌面布局**　安装文件后再登录。先预览，然后决定是否让工具在空闲边缘增加面板。

```bash
python3 tools/layout.py
python3 tools/layout.py --apply
```

第二条命令在 `~/.local/state/my-y700/layout-*/` 备份现有 Plasma 配置，再添加面板。已占用的边缘不会添加第二条面板，默认底栏也会保留。要把它改为参考机的 Dock，请按[面板配方](03-manual.md#panels)手工调整。不要把辅助球加到含其他控件的面板，侧栏启动后它会隐藏所在面板。顶栏 HUD 也会按侧栏指令隐藏所在面板。

## 4　排错与卸载

```bash
systemctl --user status my-y700-keyboard.service my-y700-sidebar.service
journalctl --user -b -u my-y700-keyboard -u my-y700-sidebar -n 40 --no-pager
busctl --user list | grep -E 'org.y700.Side|Fcitx5Osk|org.fcitx.Fcitx5'
```

| 现象 | 先检查什么 |
|---|---|
| 有键盘但打不出中文字 | Fcitx5 当前组、虚拟键盘选项、焦点插件和输入框焦点。拼音回退仍需更多应用实测 |
| 侧栏有图标但听写不可用 | 配套键盘、微信运行时、语音命令、麦克风授权是否已就绪 |
| 桌面缺少小部件 | 先重新登录，再检查 QML 依赖和面板占用。不要重复添加辅助球 |
| GPU 数值偏高 | 显示的是当前频率相对上限的比例，并非 GPU 忙碌时间 |
| 顶栏隐藏后想恢复 | 在侧栏重新显示，或停止 `my-y700-hide.service`。侧栏仍在隐藏时可停止 `my-y700-sidebar.service` 释放请求 |

**撤销顺序**　先退出语音和滚轮，恢复顶栏。若套用过布局，通过 KDE 编辑模式按备份目录里的 `added.txt` 移除新增的面板，手动添加的控件也先移除。选择原来的虚拟键盘。然后执行下列命令，单装时只停止相应服务并改用组件名。

```bash
systemctl --user stop my-y700-hide.service my-y700-sidebar.service my-y700-keyboard.service
python3 install.py remove all
```

重新登录。安装器只移除清单中校验通过的文件，保留个人偏好、快捷键、备份、apt 包及单独安装的管理员工具。若文件已被修改，请另行保存差异，不要删除清单或强制覆盖。需要完整恢复面板时，在退出 Plasma 会话后从文本终端把选定备份中的两个配置文件复制回 `~/.config/`，这会覆盖备份之后的面板改动。备份可能含私人路径，切勿提交到 GitHub。
