# Y700 三代的 7.2.6 内核从哪来，怎样编译

[返回首页](../README.md)　/　[构建指纹](reference.json)　/　[离线核对工具](../tools/kernel-reference.py)　/　[实机测试记录](../docs/05-validation.md)

**参考机装的是社区预编译的 `linux-tb321fu 7.2.6-12`。** 它来自 [Gervasio1111 的 TB321FU 发布仓库](https://github.com/Gervasio1111/archlinux-tb321fu/releases/tag/tb321fu-repo)。我们保留了原来的 Kubuntu 桌面和根文件系统，采用该包的 ARM64 内核、匹配的 CSOT 设备树和同版本驱动模块。前面本地编译的 Test 1、Test 2 基于 7.1.1，与最终在用的版本不同。

这里整理上游如何构建、参考机用了哪些产物、如何核对和回退。没有在本轮重编整套内核，也没有包含内核二进制、固件、EFI 文件、分区镜像或写盘程序。只想复刻桌面的用户可跳过本页。

## 1　怎样确认找对了版本

| 证据 | 核对结果 |
|---|---|
| 原始文件 | [linux-tb321fu-7.2.6-12-aarch64.pkg.tar.zst](https://github.com/Gervasio1111/archlinux-tb321fu/releases/download/tb321fu-repo/linux-tb321fu-7.2.6-12-aarch64.pkg.tar.zst)，本地文件 SHA-256 与发布资产摘要一致 |
| 构建配方 | 包内 `.BUILDINFO` 的 `pkgbuild_sha256sum` 与[固定提交的 PKGBUILD](https://github.com/Gervasio1111/archlinux-tb321fu/blob/ced97bdf40a61bf914356e992c1b908d7f35f521/pkgbuilds/linux-tb321fu/PKGBUILD)逐字节哈希相符。这个提交提供匹配的配方，不能据此断定编译服务器当时的 Git HEAD |
| 移植来源 | [Armada TB321FU](https://github.com/enij90/armada-tb321fu) 的源码快照。`SOURCE` 中 `armada_commit=unknown`，不猜测提交号。用随配方的压缩档哈希锁定内容 |
| 内核映像 | 原包 `vmlinuz` 为未压缩 ARM64 Image，与参考机安装时留存的 Image 一致 |
| 面板 | 本机为 CSOT NT36523，安装时留存的 `sm8650-lenovo-tb321fu-csot.dtb` 与发布包同名文件哈希相符。不能按商品名替其他设备挑选 DTB |
| 实机 | `uname -r` 为 `7.2.6-12-tb321fu`。运行中的 `/proc/config.gz` 解压后与 Image 内嵌配置一致。模块目录下 1,635 个 `.ko` 的相对路径及内容清单也匹配 |
| 工具链 | `.BUILDINFO` 和最终配置记录了 AArch64、makepkg 7.1.0、GCC 16.1.1、GNU make 4.4.1、binutils 2.46、pahole 1.32、dtc 1.8.1 |

### 只检查现有平板

在 Ubuntu 平板的仓库根目录运行，无需管理员权限。

```bash
uname -r
python3 -B tools/kernel-reference.py --running
```

程序离线读取当前版本、解压后的配置和磁盘模块。模块摘要按相对路径排序，每行由 SHA-256、两个空格、相对路径及 LF 组成，再对所有行计算一次 SHA-256。只检查参考版本目录的 `kernel/**/*.ko`，不代表这些模块都已加载。不同版本直接返回 `review`，不会切换内核。缺少 `/proc/config.gz`、模块已重新打包或用户自行改编时，可按字段分析。检查不能证明当前启动时实际加载的 DTB 字节与档案一致。

## 2　上游的构建过程

1. **取源码**　以 Linux 7.2.6 正式版为基底，加载固定的 `armada-kernel-src.tar.gz`。版本后缀由发行号 `-12` 和机型名 `-tb321fu` 组成。
2. **移植补丁**　按压缩档内 `patches/series` 顺序应用 387 条有效记录。配方先试打补丁，核对预期和实际匹配的代码块数量，拒绝模糊匹配。再应用仓库的 0900 至 0903 四个补丁，涉及面板类别、触控笔及 BOE 刷新率策略。
3. **设备树**　加入 TB321FU 标准版和 CSOT 版 DTS，将两个目标加入高通平台构建列表。两个产物需要分别识别。
4. **生成配置**　从 ARM64 默认配置出发，叠加 Armada 覆盖项和仓库 `config.local`。检查关键开关有没有因依赖被降级或丢弃。本机配置包括 `CONFIG_ARM64_4K_PAGES=y`、`CONFIG_DRM_MSM_DPU=y`、`CONFIG_DRM_MSM_DSI=y`、`CONFIG_DRM_PANEL_NOVATEK_NT36523=y`，并内建 UFS、ext4 等启动依赖。
5. **编译和打包**　生成 Image、模块及两个 DTB。包内把 Image 放到版本目录的 `vmlinuz`，设备树放到 `dtb/qcom/`，模块按同一内核版本组织。单独复制 Image 会遗漏面板和驱动配套文件。

## 3　开发者如何复建

以下是按固定上游配方整理的构建流程。**在可丢弃的 AArch64 Arch Linux ARM 构建环境中进行**，使用普通构建账户。不要在日用 Kubuntu 平板上执行 Arch 包管理命令。确保构建环境已经安装 base-devel、Git、Python 和上游配方列出的 bc、cpio、gettext、libelf、pahole、perl、tar、xz、zstd、dtc。准备足够的磁盘与内存，资源有限时降低并行度。

从本项目根目录开始，用 Bash 在全新临时目录里检出配方。运行前先审阅源码与构建文件，尤其是 PKGBUILD。构建脚本会执行来自外部项目的代码。请勿挂载宿主的启动分区、密钥或私人目录。

```bash
set -eu
project="$PWD"
work="$(mktemp -d)"
rev=ced97bdf40a61bf914356e992c1b908d7f35f521
git clone --no-checkout --filter=blob:none https://github.com/Gervasio1111/archlinux-tb321fu.git "$work/upstream"
git -C "$work/upstream" checkout --detach "$rev"
cd "$work/upstream/pkgbuilds/linux-tb321fu"
python3 "$project/tools/kernel-reference.py" --recipe .
printf '工作目录 %s\n' "$PWD"
```

上一步核对 10 个构建输入。不要运行同步脚本更换 Armada 快照。如果下载失败、出现额外的 09xx 补丁或哈希不同，请检查文件来源及换行格式，再决定是否继续。使用独立构建目录和默认 makepkg 源码存放设置，继续在同一终端执行以下命令。

```bash
makepkg --verifysource
python3 "$project/tools/kernel-reference.py" --linux-source linux-7.2.6.tar.xz
makepkg --cleanbuild
```

`makepkg` 的选项见 [Arch 手册](https://man.archlinux.org/man/makepkg.8.en)。本例只构建包，不执行安装。自定义了 `SRCDEST` 的用户需将 `--linux-source` 指向下载目录里的文件。构建时如果工具链、配置依赖或某个补丁不符，保留第一处错误，避免强行跳过校验。上游历史包若被轮换，不能用同名更新包代替本页样本。

构建成功后先查看版本与文件列表。命令假设沿用默认的 `src` 和包输出位置。

```bash
cat src/linux-7.2.6/version
ls -lh ./*.pkg.tar.*
ls -lh src/linux-7.2.6/arch/arm64/boot/Image
ls -lh src/linux-7.2.6/arch/arm64/boot/dts/qcom/sm8650-lenovo-tb321fu*.dtb
```

将构建产物复制到独立目录进行对照，不改动平板。

```bash
mkdir "$work/comparison"
cp src/linux-7.2.6/arch/arm64/boot/Image "$work/comparison/"
cp src/linux-7.2.6/arch/arm64/boot/dts/qcom/sm8650-lenovo-tb321fu-csot.dtb "$work/comparison/"
cp src/linux-7.2.6/.config "$work/comparison/kernel.config"
python3 "$project/tools/kernel-reference.py" --outputs "$work/comparison"
```

固定输入仍不能保证重新编译得到完全相同的字节。构建时间、工具链修订、依赖和路径都可能改变结果。`review` 表示需要人工比对，不能直接判定构建失败或允许部署。想核对原始发布包，可从本项目根目录单独运行以下命令。

```bash
python3 tools/kernel-reference.py --package /path/to/linux-tb321fu-7.2.6-12-aarch64.pkg.tar.zst
```

工具退出码 0 表示所选项目匹配，1 表示存在差异或缺项，2 表示参数或读取错误。SHA-256 用于比对已知文件，不能替代发行方身份验证。

## 4　这台平板是怎么验证的

| 阶段 | 过程和观察 |
|---|---|
| 原版 7.1.1 | 熄屏再开屏可能出现条纹、重影或仅背光。实物花屏时桌面截图仍正常。内核日志中有显示相关的内存访问故障 |
| 本地 Test 1、Test 2 | 尝试过两组较小的显示补丁。第一版曾在短按电源后重启，第二版未确认成功进入桌面。没有将这两版当作最终修复 |
| 准备社区版 | 保存原始启动卷、原版内核及旧菜单。核对板型和 CSOT 设备树、根文件系统依赖、模块版本及固件路径。另行补齐已有 VPU 固件的路径映射，保留原固件内容 |
| 独立试用 | 保留原内核、原引导及 Ubuntu 根分区，单独放置新内核、匹配的设备树和模块。未在 Ubuntu 上运行 Arch 包内的启动同步钩子。先保留原版默认，再单次选择新内核，读回核对菜单和文件 |
| 切换默认 | 确认运行版本，原生横屏 2560×1600、60 Hz 下核对自动唤醒、短按电源、长时间息屏。机主确认画面正常后，才改为新版默认，并重启复测 |

参考机的 Linux 内核菜单中，`Y700 Armada 7.2.6 CSOT` 对应新版，`Continue boot` 保留原版。此处的菜单与 Android / Linux 系统选择菜单分开。若新版出现故障且仍能进入此菜单，可选已保留的原版并用 `uname -r` 核实。其他机器应先确认自己的备用项。离线菜单测试只能验证引导交接前的路径，代替不了实机触摸、联网、声音和息屏唤醒。

## 5　哪些改动值得继续研究

在固定 Armada 归档内，0048、0048a、0048b 涉及 DSI 关闭时切换时钟源、恢复后重新计算时钟和双路 PHY 的 PLL 初始化。0804 涉及 TB321FU 的 DSC 宽度取整，0814 涉及视频编码器关闭期间的 DPU 控制器状态。它们是可复查的线索。当前观察来自整套内核和设备树更换，尚未通过逐项对照确定是哪一条补丁解决问题。

后续复测时记录内核版本、面板、屏幕刷新率和实物表现。对照截图与实物，出现黑屏或重启时结束这一轮。不要仅凭远程画面宣布面板修复。
