# Redmi K50 固件

构建 initrd / `cust` 时，[stage.py](stage.py) 打包仓库内 4 个文件，并为其余 10 个文件创建指向原厂 `vendor` 分区的符号链接（见 [inventory.tsv](inventory.tsv)）。正常构建直接运行 `./build.sh initrd` 和 `./build.sh kernel`。

## 构建不依赖本地镜像

打包产物是要re-distribute的，因此构建尽量不要包含专有固件：

- 不需要线刷包、`super.img`、参考 Debian 镜像，也不需要任何 `firmware/local/` 目录。
- 仓库内的 4 个文件按仍然保留
- 其余原厂内容不进包，尽量由手机开机时挂载或只读读取（见下文）。

## 随镜像打包

| 文件 | 用途 | 来源 |
| --- | --- | --- |
| `st-touch/st_fts_L11a.ftb` | ST 触摸控制器固件（早期启动比对） | HyperOS `OS2.0.10.0.ULNCNXM` `vendor_a` |
| `st-touch/stm_fts_production_limits.csv` | ST 触摸屏产测阈值 | 同上 |
| `wireless-regdb/regulatory.db` | 无线监管数据库 | K50 Debian 参考镜像 `wireless-regdb` |
| `wireless-regdb/regulatory.db.p7s` | 数据库签名（需与 `regulatory.db` 成对更新） | 同上 |

## 运行时从原厂分区获取

- **`vendor_a`/`vendor_b`（挂载）**：包含联发科 Wi-Fi / 蓝牙 / 连接子系统（7 份）、Mali GPU、AW8697 振动波形、TFA9874 功放参数共 10 项。开机由 `rubens-vendor-firmware.service`（[挂载脚本](../glue/scripts/rubens-vendor-firmware)）读取当前槽位，通过 `dm-linear` 将 `super` 中的 `vendor_a`/`vendor_b` 只读挂载到 `/run/rubens-vendor`（需内核支持 dm 与 EROFS LZ4）。
- **`vcp_a`/`vcp_b`（只读读取）**：`vcp.img` 位于独立的裸分区（非文件系统，无法直接挂载），`rubens-vendor-firmware` 在开机时从当前槽位的 `vcp_a`/`vcp_b` 只读提取到 `/run/rubens-vcp.img` 供符号链接使用。
- 检测到待处理 Android OTA 快照或挂载失败时直接报错并保留原槽位。

```sh
findmnt --mountpoint /run/rubens-vendor
sudo journalctl -b -u rubens-vendor-firmware.service
```

<a id="factory-calibration-across-switch_root"></a>

## 手机校准数据（`nvdata`）

- initrd 将 `nvdata_part`（默认 GPT 卷标 `nvdata`）以 `ro,noload,nodev,nosuid,noexec` 挂载到 `/mnt/rubens-nvdata`，并在 `switch_root` 后保留（[init_functions.sh](../boot/initrd/initramfs/init_functions.sh)）。
- Wi-Fi 通过符号链接读取 `APCFG/APRDEB/WIFI`（及可选 `WIFI_CUSTOM`）；蓝牙将 `BT_Addr` 前 6 字节倒序写入 `/run/rubens-nvdata/BT_Addr`（目录 `0700`，文件 `0600`）。
- 出厂文件缺失时，可将**同机**备份放至 userdata 的 `/etc/rubens/nvdata/`（沿用同名）；出厂文件有效时优先使用。

## 更新入库文件

入库的 4 个文件是固定版本，`stage.py` 只做校验与安装，不提供提取功能。需要更新时，在仓库外自行从原厂 `vendor_a`（ST 触摸）或 Debian `wireless-regdb`（监管数据库）取得新文件，替换后同步更新 [inventory.tsv](inventory.tsv) 中对应的 SHA-256。
