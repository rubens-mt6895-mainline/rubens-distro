# Changelog

## Unreleased

- Include Orbital server mode in both rootfs flavors. GNOME users can set it as the default systemd target or switch to it live. Default Orbital scaling is 3×.

- Use CDC NCM for USB Ethernet and keep the SSH address reachable after switching to userdata. The sysmod networkd rule serves 172.16.42.2 to the attached host.

- Enlarge the Orbital server dashboard on the K50 and release the serial gadget at boot so USB networking can bind the controller.

- Build Debian 13 GNOME and Orbital server userdata as sparse F2FS images. Both flavors use the same sysmod and USB SSH address.

- Boot Linux from cust by default. Load the initrd, firmware and device services from the versioned sysmod image.
- Reuse per-handset Wi-Fi calibration directly from read-only nvdata. Package matched HyperOS wireless firmware, the K50 haptic waveform bank and ST touch test limits. Grow the userdata filesystem at startup.
- Include K50 speaker, headphone and microphone routes. The built-in L11A panel driver supplies brightness control.

## 0.1

- Add the Redmi K50 MT6895 U-Boot target, LK framebuffer console, UFS/SCSI commands, EFI and USB fastboot.
- Allow MediaTek UFS to use firmware-initialized clocks and an optional M-PHY. Bound fastboot requests by the MTU3 descriptor limit.
- Add an out-of-tree build entry point, extlinux template and MTK Option B image packaging.
