# 手动复刻 · 不使用安装器

[安装依赖](02-components.md)　/　[增强工具](04-extras.md)　/　[首页](../README.md)

适用于全新的普通桌面账户。在项目目录的 Bash 终端执行，家目录路径只含字母、数字、下划线、点、短横线与斜杠。先运行 `python3 install.py plan all` 查看目标，已有同名文件请停止并备份。手工复制的文件没有安装清单，不能混用自动卸载。下面三节可以独立操作。

## A　键盘

```bash
k="$HOME/.local/share/my-y700/keyboard"
mkdir -p "$HOME/.local/share/my-y700" "$HOME/.local/share/fcitx5/addon"
mkdir "$k" && bash tools/build.sh keyboard "$k" &&
  cp -n components/keyboard/{keyboard.py,Keyboard.qml,BreezeKeyPanel.qml,Layout.js} "$k/"
```

仅在上一步成功时继续。新建 `~/.local/share/fcitx5/addon/y700focus.conf`，用当前账户的真实家目录替换 `/home/yourname`。Library 行末省略 `.so`。

```ini
[Addon]
Name=Y700 Keyboard Focus
Category=Module
Version=1.0
Library=/home/yourname/.local/share/my-y700/keyboard/liby700focus
Type=SharedLibrary
OnDemand=False

[Addon/Dependencies]
0=core:5.1.19
```

按[首次设置](02-components.md)选择 Fcitx5 Wayland，并在下方 D 节启用服务。需要手动唤出键盘时，可将下列命令设为 KDE 应用快捷方式。

```bash
busctl --user call fyi.fortime.Fcitx5Osk /fyi/fortime/Fcitx5Osk/Controller fyi.fortime.Fcitx5Osk.Controller1 ForceShow
```

## B　右侧菜单

```bash
s="$HOME/.local/share/my-y700/sidebar"
mkdir -p "$HOME/.local/share/my-y700"
mkdir "$s" && bash tools/build.sh sidebar "$s" &&
  cp -n components/sidebar/*.{py,js,qml} "$s/"
```

按 D 节创建侧栏服务。菜单里可拖动胶囊、设置方向锁、编辑快捷键。侧栏用 KWin 会话脚本识别前台应用类别，滚轮经桌面门户请求指针控制。偏好在 `~/.config/Y700/`，快捷键文件为 `Shortcuts.json`。不要公开门户缓存 `~/.local/state/y700-side/wheel.restore`。

<a id="panels"></a>
## C　桌面与面板配方

```bash
d="$HOME/.local/share/my-y700/desktop"
p="$HOME/.local/share/plasma/plasmoids"
mkdir -p "$HOME/.local/share/my-y700" "$p"
mkdir "$d" && install -m 755 components/desktop/{metrics,y700-hud-metrics,y700-assist} "$d/"
for id in org.y700.statusbar.hud org.y700.assistive.ball; do
    mkdir "$p/$id" || break
    cp -R "components/desktop/$id/." "$p/$id/" || break
    sed -i "s|@Y700_BIN@|$d|g" "$p/$id/contents/ui/main.qml" || break
done
```

新建 `~/.config/systemd/user/my-y700-hide.service`（若缺目录，先创建）。只按需启动，不能设为登录自启。

```ini
[Unit]
Description=My Y700 top panel visibility
PartOf=graphical-session.target
[Service]
Type=dbus
BusName=org.y700.HideTop
ExecStart=/usr/bin/python3 %h/.local/share/my-y700/desktop/y700-assist hold
```

保存、执行 `systemctl --user daemon-reload`，注销后重新登录。长按空白桌面进入编辑模式，按下表配置。已有同位置面板时优先手动修改。手动安装请直接用编辑模式，`layout.py --apply` 只接受自动安装的校验清单。

| 位置 | 尺寸和行为 | 从左到右或从上到下 |
|---|---|---|
| 顶部 | 30 px，居中，铺满，不浮动，始终可见 | 应用启动器、Y700 状态监控、伸缩间距、数字时钟、伸缩间距、系统托盘 |
| 底部 | 54 px，居中，适应内容，浮动，避让窗口 | 仅图标任务管理器，按个人习惯固定应用 |
| 右侧 | 46 px，居中，适应内容，浮动，始终可见 | 单独放置 Y700 辅助球，胶囊服务运行时自动让位 |

面板尺寸为 Plasma 的逻辑像素。若屏幕缩放不同，先看文本与触摸热区，再微调。顶栏点击可打开系统监视器。未安装键盘时，辅助球的键盘与语音按钮需要另外启用键盘组件。

## D　手动启用与退出

新建 `~/.config/systemd/user/my-y700-keyboard.service`，内容如下。安装侧栏时另建 `my-y700-sidebar.service`，把启动行末尾的 `keyboard/keyboard.py` 换为 `sidebar/side.py`，修改描述。只启用自己安装的服务。

```ini
[Unit]
Description=My Y700 keyboard
PartOf=graphical-session.target
[Service]
Type=exec
ExecStart=/usr/bin/python3 %h/.local/share/my-y700/keyboard/keyboard.py
Restart=on-failure
RestartSec=4
[Install]
WantedBy=graphical-session.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable my-y700-keyboard.service
systemctl --user enable my-y700-sidebar.service
```

保存并重新登录。回退时对已安装的服务使用 `systemctl --user disable --now 服务名`，停止隐藏服务、移除新增面板，恢复原虚拟键盘。只将本节新建的组件目录、小部件目录、焦点配置与服务文件移到自己的备份目录，再执行 `systemctl --user daemon-reload` 并重新登录。保留用户原有文件和偏好。
