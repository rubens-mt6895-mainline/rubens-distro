# Rubens distro

Build U-Boot, a versioned Linux sysmod and Debian 13 arm64 userdata for the Xiaomi Redmi K50 (rubens, MT6895). Both userdata flavors include the Orbital server. The server image boots straight into Orbital. The GNOME image starts the desktop with GDM autologin by default.

| GPT partition | Linux node | Image |
| --- | --- | --- |
| boot_a | /dev/sdc43 | `build/boot.img`, Android v4 U-Boot |
| cust | /dev/sdc83 | `build/kernel-<version>.img`, ext4 labelled rubens_sysmod, 2 GiB partition |
| userdata | /dev/sdc86 | `build/debian-trixie-rubens-<flavor>-<TAG>.simg`, sparse F2FS labelled rootfs |

## Build

The project expects `kernel/linux/`, `uboot/`, a matching prepared kernel under `workspace/build/linux-mt6895` and a local K50 base boot image. Kernel packaging uses the prepared Image, DTB and matching modules. The built-in L11A panel driver exposes brightness at `/sys/class/backlight/l11a`. Restore the local firmware once on a fresh checkout. [Firmware inputs](firmware/README.md) · [Base boot image](boot/base/README.md)

```sh
python3 firmware/curate.py --extract-stock workspace/build/stock-os2/vendor_firmware \
  --extract /mnt/Data/Tools/Device/k50/systems/sanitized
export RUBENS_BASE=/home/u57u/Projects/sirius-distro/workspace/build/base
export TAG=local
./build.sh initrd
./build.sh boot
./build.sh kernel
./build.sh rootfs-gnome
./build.sh rootfs-server
```

Alternatively, `./build.sh all` builds those five targets in order. `./build.sh rootfs-server --no-tmp` retains the staged rootfs under `workspace/build/rootfs`. `./build.sh clean` clears the default generated flavor trees and release artifacts while preserving firmware, pristine base, prepared Linux inputs, audit data and logs.

The boot/kernel targets use the AArch64 cross compiler or native toolchain, e2fsprogs, kmod, GNU make, cpio, gzip, Python 3, tar and xz. Non-root sysmod assembly uses a user namespace. The rootfs targets invoke sudo for chroot and F2FS packing. Cross-host rootfs builds require arm64 binfmt support. [Rootfs host prerequisites, package choices and configuration](docs/ROOTFS.md)

`workspace/build/initrd.cpio.gz` is embedded in sysmod. The latest numbered changelog heading and pending Unreleased entries determine the sysmod version. The release tar.xz has one member, the raw kernel image. U-Boot defaults to extlinux on SCSI `2:53` (GPT 83); its EFI entry uses the same partition and bootargs. [Boot design](boot/README.md) · [Device services and reference audit](glue/README.md)

```sh
kernel/verify-phase1.sh build/kernel-0.1+.img
scripts/verify-rootfs.sh
```

## Choose Orbital or GNOME

Both **Boot Linux from cust** and **Boot EFI from cust** start the default systemd target configured in userdata. The phone's volume keys and power button operate the U-Boot menu.

On a rebuilt GNOME image, save any open desktop work before switching:

```sh
sudo systemctl isolate server.target       # stop GDM and start Orbital
sudo systemctl isolate graphical.target    # stop Orbital and start GDM
```

`server.target` is an alias for `rubens-server.target`. To change the persistent boot preference, use `sudo systemctl set-default rubens-server.target` or, on GNOME userdata, `sudo systemctl set-default graphical.target`.

## Flashing

**Cust must be written from U-Boot fastboot or Linux. Stock MediaTek LK fastboot must never be used to flash cust.** The following deployment commands are for an unlocked, backed-up rubens. Writing userdata replaces its entire contents. Preserve the original boot image and all factory calibration/radio partitions.

1. Enter **stock LK fastboot**. Verify the device is rubens and confirm the active slot (for `boot`, flashing without a slot suffix writes to the current active slot automatically without changing slots). Select exactly one userdata image (the example uses the server build above).

   ```sh
   fastboot getvar product
   fastboot getvar current-slot
   fastboot flash boot build/boot.img
   fastboot -S 64M flash userdata build/debian-trixie-rubens-server-local.simg
   fastboot reboot
   ```

2. On the handset select **Enter USB fastboot** from the U-Boot menu. On the host confirm that `version-bootloader` identifies **U-Boot** and that the reported cust size is `0x80000000` (2 GiB) before proceeding.

   ```sh
   fastboot getvar version-bootloader
   fastboot getvar partition-size:cust
   fastboot flash cust build/kernel-0.1+.img
   fastboot reboot
   ```

3. Select **Boot Linux from cust** or allow the menu timeout. The initrd mounts cust read-only and grows userdata on first boot. The Linux host binds `cdc_ncm` to the USB Ethernet gadget (`1d6b:0104`). USB SSH is at `172.16.42.1`. Default credentials are `u57u / 1234`. To install an SSH public key after boot:

   ```sh
   scripts/rubens-ssh-init.sh u57u@172.16.42.1 ~/.ssh/id_ed25519.pub
   ```

For later Linux-side sysmod updates, the packaged `/mnt/sysmod/glue/scripts/rubens-kernel-update.py -f kernel-<version>.tar.xz` checks the cust target and stages the write for shutdown. Reflashing a rootfs is only needed when replacing userdata or changing flavor.
