# Rubens distro

Experimental U-Boot 2026.07 bring-up for the Xiaomi Redmi K50 (rubens, MediaTek MT6895). The build replaces the kernel payload in a K50 Android boot image for MediaTek LK to load.

```bash
./build.sh boot
./build.sh clean
```

The build requires Bash, GNU make and host build tools (GCC, binutils, bison, flex and bc), gzip and Python 3. On a non-ARM64 host it defaults to the `aarch64-linux-gnu-` cross toolchain. `CROSS_COMPILE` and `JOBS` can override those defaults.

The resulting image is `build/boot.img`. U-Boot objects, the standalone DTB and `uboot-payload` live under `workspace/build/uboot/`. The `clean` target clears `workspace/build/`. See [boot/README.md](boot/README.md) for the base image, packing format and first-device checks.

Linux and rootfs packaging are planned. `linux/` contains the Rubens Linux tree (`MT6895-Mainline/linux`, branch `port/rubens-clean`), `workspace/ref/k50-boot/` contains the kernel packaging reference, and `workspace/ref/k50-rootfs/` contains the rootfs build reference.
