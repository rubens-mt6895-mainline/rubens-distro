# Redmi K50 boot image

`./build.sh boot` builds the `rubens_defconfig` out of tree and creates `build/boot.img`. The packer comes from the local k50-boot reference. Its `--gzip-dtb` mode packs one gzip stream followed by one DTB, matching the supplied base kernel segment. Option B preserves the original 4 KiB header and all bytes following the kernel segment, including the vendor ramdisk. See [base/README.md](base/README.md) for the base file.

U-Boot uses an embedded copy of its control DTB so that it can boot regardless of the FDT pointer provided by LK. The build also appends the standalone DTB after gzip to match the base image format. Position-independent startup allows a 4 KiB-aligned LK load address. The 13 MHz counter matches the reference MT6895 timer. U-Boot limits relocation, LMB and EFI allocations to the 496 MiB window at `0x51000000..0x70000000` (end exclusive). The DT records the reference board's full 8 GiB bank and LK reservations.

The Linux tree's marker writer identifies `log_store` at `0x7ffbf000` as non-secure reserved DRAM, inside the U-Boot MMU map. XAGR writes are deferred for this build. The adjacent firmware reservations and the separate `minirdump` at `0x48170000` are described in the control DT.

## First device test

Use LK's temporary `fastboot boot build/boot.img` path if the device supports it. Have the original image for the active slot and a tested recovery route before any persistent write. Image verification covers the boot image layout and one-pass decompression. LK acceptance, the handoff load address and display, UFS and USB operation still need device testing.

The default boot menu opens the console after three seconds. Check for the U-Boot banner on the 1440×3200 LK framebuffer and on UART0 at 115200 baud. Use `bdinfo` to check the relocation address. At the console, run `ufs init 0`, `scsi scan` and `part list scsi 0` to check storage enumeration. Run `run fastboot` and test USB enumeration and download from the host. This build configures USB2 peripheral mode and leaves fastboot partition flashing disabled.

## Linux boot template

Place [extlinux.conf](extlinux.conf) at `/boot/extlinux/extlinux.conf` on the selected ext4 partition, with the Linux Image, initramfs and Linux DTB at its listed paths. Set `bootdev` to the U-Boot SCSI device and GPT partition found on the phone, then run `run boot_linux`. The build embeds [bootargs](bootargs) as `rubens_bootargs` for extlinux. Its root device follows the k50-rootfs reference and should be checked against the target installation. The reference Linux branch rereads the command line from its embedded DTB, so check that DTB's `/chosen/bootargs` when using its prebuilt Image.
