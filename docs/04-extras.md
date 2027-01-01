# 可选增强 · 与桌面分开安装

[返回组件](02-components.md)　/　[首页](../README.md)

`install all` 不安装以下管理员工具。只在已确认的 TB321FU 环境使用。先阅读源码、确认目标路径未被占用，并记录原设置。不要替换现有发行版工具。管理员权限只用于安装经过检查的独立文件及明确选择的硬件设置。

## 刷新率和充电

只读检查可直接在项目目录运行。

```bash
python3 components/power/y700-hz status
python3 components/power/y700-charge status
```

优先 60 Hz 时可在 KDE 显示设置直接选择。也可在当前桌面用 `python3 components/power/y700-hz 60` 切换，脚本按内屏尺寸和实时模式表选取 ID，保持原生分辨率。竖向面板为 1600×2560，横放后是 2560×1600。需要登录时优先 60 Hz 才安装下列文件。

```bash
sudo install -o root -g root -m 755 components/power/y700-hz /usr/local/bin/y700-hz
mkdir -p ~/.config/autostart
install -m 644 components/power/y700-refresh.desktop ~/.config/autostart/my-y700-refresh.desktop
```

撤销时移走新增的自启动项，恢复原刷新率，再由管理员移除本次新增的工具。没有低分辨率缩放脚本。

充电保护依赖内核提供上下限。`80` 选择 70% 回充、80% 停充，`100` 选择 95% 回充、100% 停充。超过上限时设置阈值不会主动把电量降到上限。若原值不在两组中，请先保留原设置。参考机只核对了阈值和放电状态，尚未核实插电后的完整循环和重启持久性。

```bash
sudo install -o root -g root -m 755 components/power/y700-charge /usr/local/bin/my-y700-charge
# 只有明确希望选用 70% / 80% 时才运行
sudo /usr/local/bin/my-y700-charge 80
```

卸载前按原记录恢复对应档位，再移除工具。驱动不支持、读回不符或温度异常时停止操作。

## 可选触摸确认与性能档位

默认手动唤出键盘。自动弹出结合焦点信息和触屏接触时序。`contact.c` 只接受限定的 NVT 设备，设置输入过滤后降权，向键盘提供接触状态。它仍需要临时打开输入设备，不能接受该权限时跳过。

侧栏的三档能效通过白名单设置 CPU/GPU 频率上限和用户后台任务权重。只有设备、驱动、可用频率及现有上限符合预期才执行。程序不会替代内核温控。初次使用前请先记录原上限，当前不匹配时保留系统设置。未安装该工具时按钮只提示，不改变硬件。

管理员可在审核后按需安装下列文件。触摸和性能两组相互独立，选择其中一组即可。

```bash
# 触摸确认
bash tools/build.sh contact build
sudo install -D -o root -g root -m 755 build/my-y700-contact /usr/local/libexec/my-y700-contact

# 性能档位
sudo install -D -o root -g root -m 755 components/sidebar/limits.py /usr/local/libexec/my-y700-limits
```

辅助工具使用非交互 sudo。只有管理员愿意授予当前账户反复调用指定功能的权限时才配置。用 `sudo visudo -f /etc/sudoers.d/my-y700` 编辑专用新文件，替换 `yourname`，只保留所选工具对应的一行。路径和上级目录必须由 root 管理，普通用户不可写。触摸行的空双引号限定无参数。不要放行解释器、通配参数或用户目录里的文件。

```text
yourname ALL=(root) NOPASSWD: /usr/local/libexec/my-y700-contact ""
yourname ALL=(root) NOPASSWD: /usr/local/libexec/my-y700-limits save, /usr/local/libexec/my-y700-limits balanced, /usr/local/libexec/my-y700-limits fast
```

用 `sudo visudo -c` 检查。重新登录后测试。卸载时先退出侧栏并恢复已记录的性能设置，停止键盘，撤销本次新增的授权，复查 sudo 配置，再移走两个新增工具。参考机的“均衡”只适用于该设备，不会强制套用。

## 微信输入和语音

参考机使用 Fcitx5 配合 [WeTypeX-Next](https://github.com/FengYing1314/WeTypeX-Next)。它是第三方适配项目。请按上游支持范围自行取得适配包与官方运行时、核对 ARM64 兼容性和使用条款。没有随项目分发微信程序、词库、授权文件、录音或账号。确认 `fcitx5-wetypex-voice` 命令可用，再选择语音功能。使用语音可能将音频发送给服务提供方，不接受时可只用拼音。
