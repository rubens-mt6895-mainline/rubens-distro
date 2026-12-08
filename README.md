# rubens-distro

小米 Redmi K50（代号 `rubens`，MT6895）Linux 发行工程：构建 U-Boot 启动镜像、带版本号的 `sysmod` 系统镜像（`cust` 分区）以及 Debian 13 (Trixie) arm64 根文件系统（`userdata` 分区）。

- 内核源码：[57UU/linux-rubens](https://github.com/57UU/linux-rubens)（分支 `port/rubens-clean`，位于 `kernel/linux/`）
- U-Boot 源码：[57UU/u-boot](https://github.com/57UU/u-boot)（分支 `rubens/bringup`，位于 `uboot/`）
- 首次克隆后请先初始化子模块：`git submodule update --init`

```text
boot/       U-Boot 打包脚本（k50-pack-boot.py）、bootargs、extlinux.conf 与 initrd 源码
firmware/   设备固件整理脚本（curate.py）、清单（inventory.tsv）与导入说明
rootfs/     Debian 13 (GNOME / Orbital Server) 根文件系统构建与打包脚本
src/        自研源码（rubens-powerkey）
kernel/     sysmod 镜像打包（build-kernel-img.py）、验证脚本与内核子模块（kernel/linux/）
glue/       设备耦合 userspace 层（systemd units、udev、网络、ALSA UCM、运维脚本）：随 sysmod 打入 cust 分区
scripts/    主机端辅助脚本（SSH 公钥初始化、rootfs 校验）
docs/       相关文档（主机环境与 rootfs 配置说明）
```

## 分区与镜像格式

| GPT 分区 | Linux 设备节点 | 产物与格式 |
| --- | --- | --- |
| `boot_a` | `/dev/sdc43` | `build/boot.img`，Android v4 启动镜像格式封装的 U-Boot |
| `cust` | `/dev/sdc83` | `build/kernel-<version>.img`，ext4（卷标 `rubens_sysmod`，容量 2 GiB） |
| `userdata` | `/dev/sdc86` | `build/debian-trixie-rubens-<flavor>-<TAG>.simg`，F2FS 稀疏镜像（卷标 `rootfs`） |

> [!WARNING]
> **只有 U-Boot fastboot 或手机上的 Linux 可以写入 `cust`。严禁使用联发科原厂 LK fastboot 刷写 `cust`。**
> 刷写 `userdata` 会清除该分区的全部数据。请提前备份原始 `boot` 镜像及出厂校准/基带分区（`persist`、`nvram`、`nvdata`、`modem`、`expdb`）。

<a id="flashing"></a>

## 刷机指南

以下命令适用于已解锁 Bootloader 的 Redmi K50。提供 **GNOME**（默认通过 GDM 自动登录桌面，也内置 Orbital）和 **Server**（开机直接进入 Orbital）两种根文件系统。

### Step 1：通过原厂 LK fastboot 刷入 `boot` 与 `userdata`

进入**原厂 LK fastboot**，确认机型为 `rubens` 与当前活动槽位（`fastboot flash boot` 省略槽位后缀时会写入当前活动槽位）：

```sh
fastboot getvar product
fastboot getvar current-slot
fastboot flash boot build/boot.img
fastboot -S 64M flash userdata build/debian-trixie-rubens-server-local.simg
fastboot reboot
```

### Step 2：通过 U-Boot fastboot 刷入 `cust`

在手机的 U-Boot 菜单中（音量键选择、电源键确认）选择 **Enter USB fastboot**。
**务必先确认 `version-bootloader` 显示 `U-Boot` 且 `cust` 容量为 `0x80000000`（2 GiB）**，再执行刷写：

```sh
fastboot getvar version-bootloader
fastboot getvar partition-size:cust
fastboot flash cust build/kernel-0.1+.img
fastboot reboot
```

### Step 3：启动与连接

在 U-Boot 菜单选择 **Boot Linux from cust**（或等待倒计时自动启动）。initrd 会以只读方式挂载 `cust`，并在首次启动时自动扩展 `userdata` 文件系统。

- USB 以太网使用 CDC NCM（`1d6b:0104`），手机端地址为 `172.16.42.1`，主机端分配 `172.16.42.2`。
- 默认用户名为 `u57u`，密码为 `1234`。

可在主机上运行以下命令写入 SSH 公钥：

```sh
scripts/rubens-ssh-init.sh u57u@172.16.42.1 ~/.ssh/id_ed25519.pub
```

## 系统更新（Update）

设备驱动、固件与耦合服务均打包在 `cust`（`sysmod`）中，与 `userdata` 解耦。日常升级内核或设备服务无需重刷根文件系统，直接在手机的 Linux 系统中执行：

```sh
# 在线检查并下载最新 GitHub Release（加 -p 通过 https://gh-proxy.com/ 代理下载）
sudo /mnt/sysmod/glue/scripts/rubens-kernel-update.py
sudo /mnt/sysmod/glue/scripts/rubens-kernel-update.py -p

# 使用本地镜像或归档离线升级（支持 .img 与 .tar.xz）
sudo /mnt/sysmod/glue/scripts/rubens-kernel-update.py -f kernel-<version>.tar.xz
```

更新器会校验目标分区为物理 `cust` 分区并暂存镜像，在系统关机时完成写入。

## 切换 Orbital 与 GNOME

`Boot Linux from cust` 与 `Boot EFI from cust` 均会启动 `userdata` 中配置的默认 systemd 目标。在 GNOME 版中可在运行时直接切换会话（切换前请先保存桌面工作）：

```sh
sudo systemctl isolate server.target       # 停止 GDM，启动 Orbital
sudo systemctl isolate graphical.target    # 停止 Orbital，启动 GDM
```

修改开机默认目标（`server.target` 为 `rubens-server.target` 的别名）：

```sh
sudo systemctl set-default rubens-server.target   # 开机直接进入 Orbital
sudo systemctl set-default graphical.target       # 恢复开机进入 GNOME 桌面
```

## 自制服务与工具

设备脚本随 `sysmod` 挂载在 `/mnt/sysmod/glue/scripts/`，systemd 服务与定时任务由 `rubens-glue-setup.service` 在早期启动阶段自动装配：

```sh
sudo /mnt/sysmod/glue/scripts/rubens-test                  # 只读硬件与服务自检（cust、固件、背光、ALSA 等）
sudo /mnt/sysmod/glue/scripts/rubens-wifi-auto on|off|status # Wi-Fi 断线重连看门狗（timer 每 5 分钟巡检，默认 on）
sudo /mnt/sysmod/glue/scripts/rubens-wifi-add SSID [PASSWORD] # 无头模式连接并保存 Wi-Fi 配置
sudo /mnt/sysmod/glue/scripts/rubens-zram start|stop|status   # zram swap（lz4，50% 内存，开机默认启用）
sudo /mnt/sysmod/glue/scripts/rubens-screen on|off|toggle|status # 控制 L11A 面板背光（/sys/class/backlight/l11a）
sudo /mnt/sysmod/glue/scripts/safe-reboot                  # sync 后通过 systemd 安全重启（确保触发暂存的内核更新）
```

> 充电上限控制脚本 `k50-charge-limit` 由 udev 电源事件触发，默认关闭，可在 `/etc/default/k50-charge-limit` 中通过 `ENABLE`、`START`、`END` 配置阈值。蓝牙 LE 恢复由 `rubens-bt-auto.service` 开机自动执行。

## 构建

### 前置准备

- **内核产物**：在 `workspace/build/linux-mt6895/` 准备好已编译的 `Image`、设备树（DTB）与内核模块。
- **固件与基础系统**：首次检出仓库后需导入固件，并准备 Debian 13 arm64 基础 rootfs（`RUBENS_BASE`）。详见 [固件来源与导入方法](firmware/README.md) · [基础启动镜像](boot/base/README.md)。
- **主机依赖**：AArch64 工具链（交叉或原生）、`e2fsprogs`、`kmod`、`make`、`cpio`、`gzip`、`python3`、`tar`、`xz`；在非 arm64 主机上构建 rootfs 还需要 `binfmt_misc` 支持（`chroot` 与 F2FS 打包步骤会调用 `sudo`）。更多细节见 [主机环境与 Rootfs 配置](docs/ROOTFS.md)。

### 构建命令

在仓库根目录执行：

```sh
# 1. 导入设备固件（按实际本地路径调整）
python3 firmware/curate.py --extract-stock workspace/build/stock-os2/vendor_firmware \
  --extract /mnt/Data/Tools/Device/k50/systems/sanitized

# 2. 设置基础 rootfs 路径与镜像标签
export RUBENS_BASE=/home/u57u/Projects/sirius-distro/workspace/build/base
export TAG=local

# 3. 按需构建各目标
./build.sh initrd         # initramfs -> workspace/build/initrd.cpio.gz
./build.sh boot           # U-Boot    -> build/boot.img
./build.sh kernel         # sysmod    -> build/kernel-<version>.img 与 .tar.xz（别名 sysmod）
./build.sh rootfs-gnome   # GNOME 镜像 -> build/debian-trixie-rubens-gnome-<TAG>.simg
./build.sh rootfs-server  # Server 镜像 -> build/debian-trixie-rubens-server-<TAG>.simg
```

常用选项与维护目标：

- `./build.sh all`：依次构建 `initrd`、`boot`、`kernel`、`rootfs-gnome` 和 `rootfs-server`。
- `./build.sh rootfs-server --no-tmp`：不使用 `/tmp`，将组装好的 rootfs 保留在 `workspace/build/rootfs/` 供检查。
- `./build.sh clean`：清理中间构建目录与 `build/` 下的发布产物（保留固件、基础系统、`workspace/build/linux-mt6895/`、日志等）。

`sysmod` 版本号由 `CHANGELOG.md` 中最新的数字版本标题与 `Unreleased` 条目自动计算；U-Boot 默认从 SCSI `2:53`（GPT 第 83 分区 `cust`）读取 extlinux 配置。更多技术细节见 [启动流程](boot/README.md) · [设备服务与参考镜像核查记录](glue/README.md)。

### 构建后校验

可在构建主机上运行以下命令验证打包产物：

```sh
kernel/verify-phase1.sh build/kernel-0.1+.img
scripts/verify-rootfs.sh
```
