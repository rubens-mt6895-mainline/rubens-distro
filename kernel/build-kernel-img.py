#!/usr/bin/env python3
"""Build the Rubens cust filesystem and its single-image release archive."""
import locale
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
from tempfile import NamedTemporaryFile, TemporaryDirectory

DISTRO = Path(__file__).resolve().parents[1]
DTB = "mt6895-xiaomi-rubens.dtb"
CAPACITY = 2 * 1024**3


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def image_version(changelog: Path) -> str:
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", changelog.read_text(), flags=re.DOTALL)
    sections = re.split(r"(?m)^[ \t]*##[ \t]+", text)[1:]
    release = None
    pending = False
    for section in sections:
        title, _, body = section.partition("\n")
        words = title.split()
        if not words:
            continue
        heading = words[0].removeprefix("[").split("]", 1)[0]
        if heading.lower() == "unreleased":
            pending |= any(
                line.strip(" \t_*+-") and not re.match(r"\s*#+(?:\s|$)", line)
                for line in body.splitlines()
            )
        elif release is None:
            match = re.fullmatch(r"[vV]?(\d+\.\d+(?:\.\d+)?(?:[-+][A-Za-z0-9][A-Za-z0-9.+-]*)?)", heading)
            if match:
                release = match[1]
    if release is None:
        raise ValueError(f"{changelog}: no numbered release heading")
    return release + ("+" if pending else "")


def install(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    dest.chmod(0o644)


def stage_vaapi(stage, work):
    source = DISTRO / "src/vaapi-mtk-vcp"
    build = work / "vaapi"
    build.mkdir()
    shutil.copyfile(source / "Makefile", build / "Makefile")
    for path in source.glob("va_mtkvcp*"):
        if path.suffix in (".h", ".c"):
            shutil.copyfile(path, build / path.name)
    cc = "cc" if platform.machine() in ("aarch64", "arm64") else "aarch64-linux-gnu-gcc"
    local_cc = work.parent / "vaapi-cc"
    if local_cc.is_file():
        cc = shlex.quote(str(local_cc))
    driver = "mtk_vcp_drv_video.so"
    run("make", "-C", build, f"CC={os.environ.get('VAAPI_CC', cc)}", driver)
    install(build / driver, stage / "lib/dri" / driver)
    install(source / "LICENSE", stage / "lib/dri/vaapi-mtk-vcp.LICENSE")


def write_glue_manifest(glue: Path):
    """Write the schema v1 records in the order expected by the glue generator."""
    for name in ("ABI", "scripts/rubens-kernel-glue", "units.enable"):
        if not (glue / name).is_file():
            raise ValueError(f"missing {glue / name}")
    abi = b"".join((glue / "ABI").read_bytes().split())
    if not abi.isdigit():
        raise ValueError(f"bad {glue / 'ABI'} content: {abi!r}")
    lines = [f"abi {abi.decode('ascii')}"]

    def visible_entries(directory, pattern="*"):
        # Shell globs skip dotfiles and the subsequent -e test skips dangling links.
        entries = (p for p in directory.glob(pattern) if not p.name.startswith(".") and p.exists())
        return sorted(entries, key=lambda p: locale.strxfrm(p.name))

    units = glue / "units"
    unit_lines = [f"unit units/{p.name}" for p in visible_entries(units) if not p.name.endswith(".d")]
    # Schema v1 also emits the unit section's newline when the section is empty.
    lines.extend(sorted(unit_lines, key=os.fsencode) or [""])
    for directory in visible_entries(units, "*.d"):
        if directory.is_dir():
            for conf in visible_entries(directory, "*.conf"):
                lines.append(f"dropin {directory.stem} units/{directory.name}/{conf.name}")

    with (glue / "units.enable").open("rb") as enables:
        for raw in enables:
            if not raw.endswith(b"\n"):  # A shell read loop consumes complete lines.
                break
            fields = re.findall(r"[^ \t]+", os.fsdecode(raw[:-1]))
            if not fields or fields[0].startswith("#"):
                continue
            unit = fields[0]
            if len(fields) < 2:
                raise ValueError(f"units.enable: incomplete line for '{unit}'")
            if not (glue / f"units/{unit}").is_file():
                raise ValueError(f"units.enable: missing unit {unit}")
            lines.append(f"wants {fields[1]} {unit}")

    for source in ("udev/rules.d", "modules-load.d", "modprobe.d", "tmpfiles.d", "network"):
        dest = "systemd/network" if source == "network" else source
        for entry in visible_entries(glue / source):
            lines.append(f"run {dest} {source}/{entry.name}")

    # Unlike the globs, find -type f includes dotfiles and never follows links.
    runtime = glue / "run"
    if runtime.is_dir() and not runtime.is_symlink():
        files = (p.relative_to(runtime) for p in runtime.rglob("*") if stat.S_ISREG(p.lstat().st_mode))
        for path in sorted(files, key=os.fsencode):
            relative = str(path).rstrip(" \t")  # Match read -r on each sorted path.
            dest = relative.rpartition("/")[0] or "."
            lines.append(f"run {dest} run/{relative}")

    manifest = glue / "manifest"
    with NamedTemporaryFile(dir=glue, delete=False) as tmp:
        tmp.write(os.fsencode("\n".join(lines) + "\n"))
        os.fchmod(tmp.fileno(), 0o644)
    os.replace(tmp.name, manifest)
    print(f"glue manifest: {manifest}", flush=True)


def stage_boot(stage, kernel, initrd, version):
    boot = stage / "boot"
    image = kernel / "arch/arm64/boot/Image"
    with image.open("rb") as f:
        header = f.read(64)
        f.seek(int.from_bytes(header[60:64], "little"))
        if header[56:60] != b"ARMd" or header[:2] != b"MZ" or f.read(4) != b"PE\0\0":
            raise ValueError(f"{image} must be an ARM64 EFI-stub kernel")
    install(image, boot / "Image")
    install(kernel / "arch/arm64/boot/dts/mediatek" / DTB, boot / "dtb" / DTB)
    install(initrd, boot / "initrd.cpio.gz")
    (boot / "efi").mkdir()
    os.link(boot / "Image", boot / "efi/BOOTAA64.EFI")
    (boot / "rubens-version").write_text(f"v{version}\n")
    args = (DISTRO / "boot/bootargs").read_text().strip()
    template = (DISTRO / "boot/extlinux.conf").read_text()
    if not args or "\n" in args or "@BOOTARGS@" not in template:
        raise ValueError("invalid bootargs or extlinux template")
    (boot / "extlinux").mkdir()
    (boot / "extlinux/extlinux.conf").write_text(template.replace("@BOOTARGS@", args))
    (boot / "bootenv.txt").write_text(f"bootargs={args}\n")


def stage_modules(stage, kernel):
    config = (kernel / ".config").read_text().splitlines()
    for option in ("CONFIG_EROFS_FS=y", "CONFIG_EROFS_FS_ZIP=y", "CONFIG_BLK_DEV_DM=y",
                   "CONFIG_MTK_COMBO_USERSPACE_INIT=y"):
        if option not in config:
            raise ValueError(f"stock vendor mount requires {option} in the prepared kernel")
    if "CONFIG_MICROTRUST_TEE_SUPPORT=m" not in config:
        raise ValueError("build the prepared Rubens kernel with CONFIG_MICROTRUST_TEE_SUPPORT=m")
    for protocol in ("rfcomm", "bnep"):
        module = kernel / f"net/bluetooth/{protocol}/{protocol}.ko"
        if f"CONFIG_BT_{protocol.upper()}=y" not in config and not module.is_file():
            raise ValueError(f"build Bluetooth {protocol} support before packaging")
    for module in ("drivers/tee/teei/isee.ko", "drivers/gpu/drm/panthor/panthor.ko", "drivers/input/misc/aw8697.ko",
                   "sound/soc/codecs/tfa98xx/snd-soc-tfa98xx.ko",
                   "sound/soc/mediatek/mt6895/mt6895-mt6368.ko"):
        if not (kernel / module).is_file():
            raise ValueError(f"build the matching Rubens modules before packaging: missing {module}")
    release = (kernel / "include/config/kernel.release").read_text().strip()
    dest = stage / "lib/modules" / release
    dest.mkdir(parents=True)
    for module in sorted(kernel.rglob("*.ko")):
        magic = subprocess.check_output(["modinfo", "-F", "vermagic", module], text=True).split()
        if not magic or magic[0] != release:
            raise ValueError(f"{module}: expected vermagic for {release}")
        install(module, dest / "kernel" / module.relative_to(kernel))
    scratch = Path(os.environ.get("SCRATCH", DISTRO / "workspace/build")).resolve()
    external = [(DISTRO / "src/rubens-fpc", "rubens_fpc")]
    if not any(line in ("CONFIG_INPUT_UINPUT=y", "CONFIG_INPUT_UINPUT=m") for line in config):
        # Use the matching input core for the HAL's navigation input device.
        tree = scratch / "rubens-uinput-source"
        source = tree / "misc"
        source.mkdir(parents=True, exist_ok=True)
        ksrc = (kernel / "source").resolve() / "drivers/input"
        shutil.copyfile(ksrc / "misc/uinput.c", source / "uinput.c")
        shutil.copyfile(ksrc / "input-compat.h", tree / "input-compat.h")
        (source / "Kbuild").write_text("obj-m := uinput.o\n")
        external.append((source, "uinput"))
    for source, name in external:
        out = scratch / f"rubens-{name}-module"
        run("make", "-s", "-C", kernel, "ARCH=arm64", "LLVM=1",
            f"M={source}", f"MO={out}", "modules")
        module = out / f"{name}.ko"
        if subprocess.check_output(["modinfo", "-F", "vermagic", module], text=True).split()[0] != release:
            raise ValueError(f"{module} does not match the prepared kernel")
        install(module, dest / "extra" / module.name)
    for name in ("modules.builtin", "modules.builtin.modinfo"):
        if (kernel / name).is_file():
            install(kernel / name, dest / name)
    # Kbuild uses object paths in modules.order; installed paths include kernel/.
    order = kernel / "modules.order"
    paths = []
    if order.is_file():
        paths = [Path("kernel") / Path(entry).with_suffix(".ko")
                 for entry in order.read_text().splitlines()]
    if any(not (dest / p).is_file() for p in paths):
        raise ValueError("incomplete modules listed by modules.order")
    (dest / "modules.order").write_text("".join(str(p) + "\n" for p in paths))
    run(os.environ.get("DEPMOD", "depmod"), "-b", stage, release)


def main():
    os.umask(0o022)
    locale.setlocale(locale.LC_COLLATE, "")
    scratch = Path(os.environ.get("SCRATCH", DISTRO / "workspace/build")).resolve()
    kernel = Path(os.environ.get("KERNEL_OUT", scratch / "linux-mt6895")).resolve()
    initrd = Path(os.environ.get("INITRD", scratch / "initrd.cpio.gz"))
    if not initrd.is_file():
        raise ValueError(f"missing {initrd}, run ./build.sh initrd")
    version = image_version(DISTRO / "CHANGELOG.md")
    out_dir = Path(os.environ.get("OUT_DIR", DISTRO / "build"))
    out = Path(os.environ.get("OUT", out_dir / f"kernel-{version}.img")).resolve()
    if out.suffix != ".img":
        raise ValueError("OUT must name an .img file")
    out.parent.mkdir(parents=True, exist_ok=True)
    scratch.mkdir(parents=True, exist_ok=True)
    archive = out.with_suffix(".tar.xz")
    with TemporaryDirectory(dir=scratch, prefix="sysmod.") as tmp, TemporaryDirectory(dir=out.parent) as export:
        work = Path(tmp)
        stage = work / "tree"
        stage.mkdir()
        stage_boot(stage, kernel, initrd, version)
        run(sys.executable, DISTRO / "firmware/stage.py", "--stage", stage / "lib/firmware")
        glue = stage / "glue"
        shutil.copytree(DISTRO / "glue", glue, symlinks=True)
        shutil.copytree(DISTRO / "src/rubens-fpc/glue", glue, symlinks=True, dirs_exist_ok=True)
        for keyfile in glue.glob("run/NetworkManager/system-connections/*.nmconnection"):
            keyfile.chmod(0o600)
        runtime = scratch / "rubens-bionic.tar.xz"
        if not runtime.is_file():
            runtime = DISTRO / "bionic/rubens-android14.tar.xz"
        with tarfile.open(runtime) as archive_file:
            archive_file.extractall(stage / "bionic", filter="data")
        stage_modules(stage, kernel)
        stage_vaapi(stage, work)
        write_glue_manifest(glue)
        img = Path(export) / out.name
        # mkfs sees the staging user's files as uid/gid 0 within a user namespace.
        root = [] if os.geteuid() == 0 else ["unshare", "-Ur", "--"]
        run(*root, "mkfs.ext4", "-q", "-F", "-b", "4096", "-m", "0", "-J", "size=4",
            "-E", "root_owner=0:0,no_copy_xattrs", "-L", os.environ.get("IMG_LABEL", "rubens_sysmod"),
            "-d", stage, img, os.environ.get("IMG_SIZE", "384M"))
        run("resize2fs", "-M", img)
        run("e2fsck", "-n", "-f", img)
        if img.stat().st_size > CAPACITY:
            raise ValueError("sysmod image exceeds the 2 GiB cust partition")
        tar = Path(export) / archive.name
        run("tar", "-I", "xz -T2", "--owner=0", "--group=0", "-cf", tar, "-C", img.parent, "--", img.name)
        img.replace(out)
        tar.replace(archive)
    print(out, archive, sep="\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"build-kernel-img: {error}")
