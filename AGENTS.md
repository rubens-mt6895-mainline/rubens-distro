# Rubens Project Guidelines

## Commits and Verification

- 只有用户明确要求时才执行 `git commit` 或 `git push`，子模块也遵守此约定。保留 U-Boot 和其他目录中用户已有的改动，供用户自行验收。
- 本地验证使用普通镜像文件。无需生成 SHA 校验码，也无需做文件校验。
- 连接手机、在真机上启动系统或刷机，都需要用户单独授权。

## Build Conventions

- 在仓库根目录通过 `./build.sh` 构建。发布镜像放在 `build/`，需要保留的中间产物放在 `workspace/build/`。根文件系统默认使用临时目录，加 `--no-tmp` 可保留目录供检查。
- `kernel/linux/` 是内核源码目录，只有用户明确要求时才修改。打包使用已构建的 `workspace/build/linux-mt6895/`，打包逻辑和板级集成放在主仓库。
- 引导参数统一维护在 `boot/bootargs`。固件、内核模块和设备服务由 sysmod 提供。systemd 生成器和 ALSA UCM 的符号链接由 `rootfs/install-glue.sh` 维护。
- 只有用户明确要求时，才将蜂窝网络用户态组件加入镜像。

## Partitions and Flashing

- 严禁写入保存出厂标识、校准数据、基带固件或崩溃记录的不可恢复分区，包括 `persist`、`nvram`、`nvdata`、`modem` 和 `expdb`。这些分区只允许只读挂载。一般 ext4 分区允许自动恢复；挂载 `nvdata` 时必须禁用日志回放（`ro,noload`）。
- 在手机 Linux 系统中执行 `sudo reboot bootloader` 可进入原厂 LK fastboot。U-Boot 菜单中的 `Enter USB fastboot` 进入 U-Boot 自己的 fastboot。
- 获得刷机授权后，写入前先确认活动槽位和目标分区。**`cust` 只允许从 U-Boot fastboot 或 Linux 写入，严禁从原厂 LK fastboot 写入。** [刷机说明](README.md#flashing)

| 分区 | 设备 | 用途 |
| --- | --- | --- |
| `boot_a` | `/dev/sdc43` | 存放以 Android 启动镜像格式封装的 U-Boot |
| `cust` | `/dev/sdc83` | 存放 sysmod 镜像，包括内核、设备树和 initrd |
| `userdata` | `/dev/sdc86` | 存放 F2FS 根文件系统，刷入新的稀疏镜像会清除用户数据 |

重刷根文件系统后，手机的 SSH 主机密钥会变化。重新连接该手机时绕过主机密钥检查。
