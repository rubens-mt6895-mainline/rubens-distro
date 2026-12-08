
如果用户没有明确说明commit push，请不要私自commit，用户可能会自己验收。

无需sha校验码，不用校验文件。

## Forbidden

禁止write手机persist、modem 等不可恢复分区，只允许只读挂载。但允许ext4的自动恢复。

# Fastboot 刷机

如果当前在系统中，使用sudo reboot bootloader命令可以进入fastboot模式。

# note
rootfs 后主机密钥会变，请绕过密钥检查。

# Rubens build conventions
- Work from the repository root through `./build.sh`. Put release images in `build/` and persistent intermediates in `workspace/build/`. The default rootfs staging directory is temporary. `--no-tmp` retains the tree for inspection.
- Treat `kernel/linux/` as source input. Modify it only when explicitly requested. Use `workspace/build/linux-mt6895` as the prepared input for packaging. Put packaging and board integration in the superproject. Preserve local U-Boot and other user edits. A commit or push requires an explicit request, including in submodules.
- Local verification uses regular image files. Connecting to, booting, or flashing a handset requires separate authorization. Never write factory identity, calibration, radio or crash partitions, including `persist`, `nvram`, `nvdata`, `modem` and `expdb`. Mount nvdata with journal replay disabled.
- For a separately authorized deployment, `boot_a` (`sdc43`) holds the Android-wrapped U-Boot image. **Flash cust (`sdc83`) only from U-Boot fastboot or Linux. Stock LK must never flash cust.** Userdata (`sdc86`) holds the sparse F2FS image and its replacement erases user data. Verify the active slot and selected partition before writing. [Deployment guide](README.md#flashing)
- Keep `boot/bootargs` as the loader argument source, sysmod as the firmware/module/device-service source, and `rootfs/install-glue.sh` as the owner of generator and UCM links. Leave cellular userspace out of the image until explicitly requested.
