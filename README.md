# rubens-distro

小米 Redmi K50（ `rubens`，MT6895）Linux 发行工程：构建 启动镜像、系统镜像以及 Debian 13 (Trixie) arm64 根文件系统。

- 首次克隆后请先初始化子模块：`git submodule update --init`

```text
boot/       U-Boot 打包脚本（k50-pack-boot.py）、bootargs、extlinux.conf 与 initrd 源码
firmware/   设备入库的触摸固件、无线监管数据库、打包清单与整理脚本
rootfs/     Debian 13 (GNOME / Orbital Server) 根文件系统构建与打包脚本
src/        自研源码（rubens-powerkey）
kernel/     sysmod 镜像打包（build-kernel-img.py）、验证脚本与内核子模块（kernel/linux/）
glue/       设备耦合 userspace 层（systemd units、udev、网络、ALSA UCM、运维脚本）：随 sysmod 打入 cust 分区
scripts/    主机端辅助脚本（SSH 公钥初始化、rootfs 校验）
docs/       相关文档（主机环境与 rootfs 配置说明）
```

## 分区与镜像格式

| fastboot 分区名 | Linux 设备节点                        | 产物                                                    |
| ------------ | --------------------------------- | ----------------------------------------------------- |
| `boot`       | A：`/dev/sdc43`；B：`/dev/sdc72` | `build/boot.img`，U-Boot                               |
| `cust`       | `/dev/sdc83`                      | `build/kernel-<version>.img`                          |
| `userdata`   | `/dev/sdc86`                      | `build/debian-trixie-rubens-<flavor>-<YYYYMMDD>.simg` |

### Why Choose `cust`

`cust` (`/dev/sdc83`) originally held regional customizations in MIUI/HyperOS. It has no calibration, baseband, or device IDs. 
Unlike `super` (which uses dynamic partitions and is hard to mount), `cust` is a plain partition of about 2 GiB. It easily fits the kernel, initrd, modules, and device glue.
Keeping system files here lets you update without wiping `userdata`, and you can flash it via fastboot, U-Boot, or Linux.

### 依赖的原厂分区

系统运行时会**只读**依赖以下原厂分区（需保留原厂数据）：

| 原厂分区                             | 用途                                                                                                     |
| -------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `super`（`vendor_a` / `vendor_b`） | `rubens-vendor-firmware.service` 只读挂载，提供 Wi-Fi / 蓝牙 / 连接子系统、GPU、振动、功放等原厂固件（[固件说明](firmware/README.md)） |
| `vcp_a` / `vcp_b`                | `rubens-vendor-firmware.service` 只读读取，提供 VCP 视频编解码固件                                                   |
| `nvdata`（`/dev/sdc13`）           | initrd 只读挂载，提供出厂 Wi-Fi 校准与蓝牙 MAC 地址                                                                    |



> [!WARNING]
> 刷写 `userdata` 会清除该分区的全部数据。另请提前备份出厂校准/基带分区以防万一（`persist`、`nvram`、`nvdata`、`modem`、`expdb`）。

<a id="flashing"></a>

## 刷机指南

以下命令适用于已解锁 Bootloader 的 Redmi K50。提供 **GNOME**（默认通过 GDM 自动登录桌面，也内置 Orbital）和 **Server**（开机直接进入 Orbital）两种rootfs。

\*：orbital是一个轻量的服务器面板 <https://github.com/AthBe1337/Orbital>

### 通过原厂 fastboot 刷入 `boot`、`userdata` 与 `cust`

进入**原厂 fastboot**，确认机型为 `rubens` ，`fastboot flash boot` 会写入当前活动boot槽位；`cust` 也可直接在原厂 fastboot 中刷入：

```sh
fastboot flash boot boot.img
fastboot flash userdata debian-trixie-rubens-server-<YYYYMMDD>.simg
fastboot flash cust kernel-0.1+.img
fastboot reboot
```

### Extra Content

- 运行 `sudo /mnt/sysmod/glue/scripts/rubens-uboot-fastboot`，重启后进入uboot fastboot
- `sudo reboot bootloader` 则进入原厂 fastboot。
- USB 以太网使用 CDC NCM，手机端 `172.16.42.1`，主机端 `172.16.42.2`。
- 默认用户名 `rubens`，密码 `1234`。

## 系统更新（Update）

设备驱动、固件与耦合服务均打包在 `cust` 分区中，日常升级内核或设备服务无需重刷根文件系统，直接在手机的 Linux 系统中执行：

```sh
# 在线检查并下载最新 GitHub Release（加 -p 通过 https://gh-proxy.com/ 代理下载）
sudo /mnt/sysmod/glue/scripts/rubens-kernel-update.py
# sudo /mnt/sysmod/glue/scripts/rubens-kernel-update.py -p

# 使用本地镜像或归档离线升级（支持 .img 与 .tar.xz）
sudo /mnt/sysmod/glue/scripts/rubens-kernel-update.py -f kernel-<version>.tar.xz
```

更新器会校验并暂存镜像，在系统关机时完成写入。

## Status

| Components   | Status   | Note                                                                                               |
| ------------ | -------- | -------------------------------------------------------------------------------------------------- |
| CPU          | Working  |                                                                                                    |
| GPU          | Working  |                                                                                                    |
| UFS          | Working  |                                                                                                    |
| Display      | Working  |                                                                                                    |
| Backlight    | Working  |                                                                                                    |
| USB/USB-C    | Working  | PD 9V/3A                                                                                           |
| Thermal      | Working  |                                                                                                    |
| Touchscreen  | Working  |                                                                                                    |
| Buttons      | Working  |                                                                                                    |
| Battery      | Working  |                                                                                                    |
| Flash LED    | Working  |                                                                                                    |
| Speaker      | Working  |                                                                                                    |
| Earpiece     | Working  |                                                                                                    |
| Headphone    | Untested | UCM2 & PipeWire sink present                                                                       |
| Haptics      | Working  |                                                                                                    |
| Microphone   | Working  |                                                                                                    |
| Bluetooth    | Working  |                                                                                                    |
| Wi-Fi        | Working  |                                                                                                    |
| Modem        | Untested | No `/dev/wwan*` or `/dev/ccci*`                                                                    |
| GPS/GNSS     | Untested | `conninfra` `GPS=[0]`, no `/dev/gnss*`                                                             |
| IR TX        | Working  |                                                                                                    |
| Camera       | Partial  | `cam_cap` registers `/dev/video0..3` (IMX582/IMX596/S5K4H7/GC02M1); sensor power/MCLK/init pending |
| Fingerprint  | Partial  | `goodix_fp` transport ready (`/dev/goodix_fp` present; no userspace matching)                      |
| SIM tray     | Working  |                                                                                                    |
| Video decode | Working  |                                                                                                    |
| Video encode | Working  |                                                                                                    |
| Sleep        | Broken   |                                                                                                    |

### Sensors

| Sensor        | Status         |
| ------------- | -------------- |
| Accelerometer | Working        |
| Gyroscope     | Working        |
| Magnetometer  | Working        |
| Compass       | Working        |
| Ambient light | Working        |
| Step counter  | Working        |
| Proximity     | No IIO channel |

## 切换 Orbital 与 GNOME

GNOME版本的rootfs也集成Orbital面板，用户可以通过如下命令切换：

注意server版不自带GNOME.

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

## Building

refer to [docs/BUILDING.md](docs/BUILDING.md)。
