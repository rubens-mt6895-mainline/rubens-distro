# Redmi K50 firmware

The initrd and the cust sysmod contain the same 17 hash-checked files. Twelve come from Xiaomi's rubens HyperOS `OS2.0.10.0.ULNCNXM` vendor image and five from the sanitized K50 Debian filesystem. The four inventory columns give the SHA-256, source, Linux loader path below `/lib/firmware`, and original filename. Binaries under `local/` are gitignored. [Per-file inventory](inventory.tsv)

## Restore the build inputs

From the repository root, import both sources for a fresh checkout:

```sh
python3 firmware/curate.py \
  --extract-stock workspace/build/stock-os2/vendor_firmware \
  --extract /mnt/Data/Tools/Device/k50/systems/sanitized
```

Each option also works independently to refresh its subset. An existing complete cache needs neither extraction step to rebuild. The sanitized input is `k50-debian13-sanitized-sparse.img`, SHA-256 `f1e23a53d68118fa2d76c60b1f38f85a5c47cc62f6a8d9dd91ee96ac138d9fd2`. The extractor uses `simg2img` and read-only `debugfs`. Add `--raw /path/to/debian.raw` to reuse a previous conversion.

Alternatively read stock files directly from the official ROM directory:

```sh
python3 firmware/curate.py --extract-stock \
  /mnt/Data/Tools/Device/k50/rubens_images_OS2.0.10.0.ULNCNXM_14.0/images
```

This route expands sparse `super.img`, extracts only `vendor_a` with `lpunpack -p vendor_a`, and reads the allowlisted `/firmware/<name>` files with `dump.erofs --cat`. It runs unprivileged, uses temporary space under `workspace/build` (allow 12 GiB for stock alone, 18 GiB when also converting Debian), and needs erofs-utils with `--cat` support. The staged-directory route only needs Python for the stock part. [dump.erofs manual](https://manpages.debian.org/trixie/erofs-utils/dump.erofs.1.en.html)

The stock logical partitions vendor_a, odm_a and vendor_dlkm_a occupy linear extents in super. Vendor uses EROFS with LZ4 zero padding. This kernel disables `CONFIG_EROFS_FS`. Its linear target is compiled into the device-mapper module (`dm-linear.o` in `dm-mod`, `CONFIG_BLK_DEV_DM=m`); the prepared tree has no built dm-mod.ko. Consequently vendor files are extracted on the build host. The physical SCP, VCP, audio DSP and MD1 images have MediaTek partition headers (magic bytes `88 16 88 58`); they stay in their factory partitions. No raw partition is exposed as a Linux firmware file.

## Driver inspection and selection

| Consumer | Decision for this kernel |
| --- | --- |
| MT6895 WLAN | The inherited Rubens Wi-Fi DT selects flavor `b_t`. Gen4m's `soc7_0_ConstructFirmwarePrio` and MCU ROM EMI loader construct the two `1b_t_1` filenames. Import the matched stock pair. The RAM code grows from 1,203,212 to 1,203,340 bytes; both common trailers have chip 0x12, ECO 0, six regions with identical load addresses/feature flags, format 2, flag 1 and a valid CRC32. The build timestamp changes from 2024-01-09 to 2025-01-17. Both 479,640-byte WMMCU files have an ALPS ROM EMI header, matching HW/SW versions and load address 0xf0380000. These are format checks; radio bring-up still needs a handset test. |
| Connectivity and Bluetooth | `BT_FW.cfg`, `conninfra.cfg`, `wifi.cfg`, `soc7_0_ram_bt_1b_t_1_hdr.bin` and `soc7_0_ram_mcu_1b_t_1_hdr.bin` are identical to their former Debian/ramdisk copies. Use the stock files. Runtime calibration and address provisioning are described below. |
| Awinic haptics | The built-in `drivers/input/misc/aw8697.c` requests `aw8697_haptic.bin`. Both 3,622-byte files pass its big-endian 16-bit sum over bytes 2 onward and select SRAM base 0x0800. The old sum is 0xfdfe, the stock sum is 0xe010. Package the stock RAM waveform bank. This port implements RAM playback and explicitly skips RTP; `aw8697_rtp_1.bin` and the other RTP streams have no playback path here. |
| ST touch | The Rubens DT selects the ST SPI controller and names `st_fts_L11a.ftb` (identical) and `stm_fts_production_limits.csv` (new). The driver's flash and production-test code loads the selected files. The CSV is test data. The DT also names optional `st_fts_L11a_thp.ftb`; the ROM's firmware directory lacks that file. |
| GPU and speaker | Panthor requests `arm/mali/arch10.8/mali_csffw.bin` for the G610 and reloads its cached sections on reset. Map the stock flat `mali_csffw.bin` to that installed path. The separate `mali_csffw_reload.bin` has no request in Panthor. The TFA98xx driver matching `goodix,tfa9874` loads `tfa98xx.cnt`. Both installed payloads are byte-identical to the previous copies. |
| SCP and VCP | Keep the existing 256-byte all-zero `remoteproc_scp` compatibility file. Stock's 32-byte file of the same name is also all zeros. Neither is an ELF SCP program. The built-in MediaTek tinysys driver uses the bootloader-preloaded SCP; there is no Rubens request for this filename. The generic modular mtk_scp driver validates ELF. The tree has no `mediatek/mt6895/vcp.img` request and disables `CONFIG_MTK_VCP_MBOX`. |
| Debian fallback | Retain both Novatek `novatek_nt36672e_l16_fw0{1,2}.bin` files and the matched upstream regulatory database/signature pair from `/usr/lib/firmware`. These four files are absent from stock vendor firmware. Rubens deletes the inherited Novatek touch node. The regulatory files are installed as `regulatory.db` and `regulatory.db.p7s`. |

## Factory calibration across switch_root

The initrd mounts `nvdata_part` (default `/dev/sdc13`) at `/mnt/rubens-nvdata` with `ro,noload,nodev,nosuid,noexec`. After mounting userdata, it moves the same mount under `/newroot/mnt/rubens-nvdata`. Both early and final firmware trees link `mediatek/mt6895/WIFI` and `WIFI_CUSTOM` directly to `/mnt/rubens-nvdata/APCFG/APRDEB/` under their respective filenames. The mount retains the factory filesystem permissions. Gen4m requests `mediatek/mt6895/WIFI` using the kernel firmware loader, which opens files read-only under kernel credentials in init's filesystem namespace. NetworkManager manages the interface and needs no access to nvdata. The driver retries missing NVRAM; the additional custom file is optional.

For Bluetooth the initrd reverses the first six factory bytes into a mode-0600 `/run/rubens-nvdata/BT_Addr` in a mode-0700 directory. The firmware link points there before and after the /run mount moves. A short or missing input yields no address file.

Boot continues when nvdata is unavailable. An owner may provision **this handset's** backups on userdata at `/etc/rubens/nvdata/{WIFI,WIFI_CUSTOM,BT_Addr}`. Only absent Wi-Fi entries receive fallback links under the firmware loader's standard `updates/` search path; a valid factory entry always takes precedence. A backup BT address uses the same six-byte conversion if the factory address is unavailable. Without an explicit backup a missing optional file stays unavailable, and missing primary WIFI calibration can leave wireless offline. No donor calibration is imported or packed.
