#!/usr/bin/env python3
"""Import pinned Rubens firmware from local images, or assemble the loader tree."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory

HERE = Path(__file__).resolve().parent
LOCAL = HERE / "local"
PACKAGED = {"st-touch": "stock", "wireless-regdb": "debian"}
SCRATCH = HERE.parent / "workspace/build"
NVDATA = Path("/mnt/rubens-nvdata/APCFG/APRDEB")
RUNTIME = Path("/run/rubens-nvdata")


def stock_blobs(source, names, work):
    """Accept a flat vendor/firmware directory or an official images/ directory."""
    super_img = source / "super.img"
    if not super_img.is_file():
        return {name: (source / name).read_bytes() for name in names}

    if shutil.which("dump.erofs") is None:
        raise ValueError("install erofs-utils with dump.erofs --cat, or pass the extracted vendor_firmware directory")
    with super_img.open("rb") as image:
        sparse = image.read(4) == bytes.fromhex("3aff26ed")
    if sparse:
        raw = work / "super.raw"
        subprocess.run(["simg2img", super_img, raw], check=True)
    else:
        raw = super_img
    subprocess.run(["lpunpack", "-p", "vendor_a", raw, work], check=True)
    return {name: subprocess.check_output(["dump.erofs", "--cat", f"--path=/firmware/{name}",
                                          work / "vendor_a.img"]) for name in names}


def debian_blobs(source, names, raw, work):
    if raw is None:
        raw = work / "debian.raw"
        subprocess.run(["simg2img", source / "k50-debian13-sanitized-sparse.img", raw], check=True)
    return {name: subprocess.check_output(["debugfs", "-R", "cat /usr/lib/firmware/" + name, raw],
                                          stderr=subprocess.DEVNULL) for name in names}


def install(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    out = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with out:
            out.write(data)
            os.fchmod(out.fileno(), 0o644)
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


def stage_links(dest):
    mediatek = dest / "mediatek/mt6895"
    mediatek.mkdir(parents=True, exist_ok=True)
    for name in ("WIFI", "WIFI_CUSTOM", "BT_Addr"):
        target = RUNTIME / name if name == "BT_Addr" else NVDATA / name
        link = mediatek / name
        if link.is_symlink():
            link.unlink()
        link.symlink_to(target)
    # firmware_class searches updates/ first. This directory contains links
    # only for missing factory files that the owner has explicitly provisioned.
    updates = dest / "updates/mediatek"
    updates.mkdir(parents=True, exist_ok=True)
    link = updates / "mt6895"
    if link.is_symlink():
        link.unlink()
    link.symlink_to(RUNTIME / "fallback")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract-stock", type=Path, metavar="IMAGES_OR_VENDOR_FIRMWARE")
    parser.add_argument("--extract", type=Path, metavar="SANITIZED_DIR", help="restore Debian fallback files")
    parser.add_argument("--raw", type=Path, help="reuse the raw Debian image with --extract")
    parser.add_argument("--stage", type=Path, metavar="DEST", help="verify the full inventory and install runtime links")
    args = parser.parse_args()
    importing = args.extract_stock or args.extract
    if bool(importing) == bool(args.stage) or (args.raw and not args.extract):
        parser.error("use --stage or one or both extraction options; --raw requires --extract")

    inventory = [line.split() for line in (HERE / "inventory.tsv").read_text().splitlines()]
    payload = {}
    vendor_links = {}
    SCRATCH.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="rubens-firmware.", dir=SCRATCH) as tmp:
        sources = {}
        if args.extract_stock:
            names = [origin for _, src, _, origin in inventory if PACKAGED.get(src, src) == "stock"]
            sources["stock"] = stock_blobs(args.extract_stock, names, Path(tmp))
        if args.extract:
            names = [origin for _, src, _, origin in inventory if PACKAGED.get(src, src) == "debian"]
            sources["debian"] = debian_blobs(args.extract, names, args.raw, Path(tmp))
        for digest, source, name, origin in inventory:
            if source == "vcp":
                if args.stage:
                    vendor_links[name] = Path("/run/rubens-vcp.img")
                continue
            if source == "vendor":
                if args.stage:
                    vendor_links[name] = Path("/run/rubens-vendor/firmware") / origin
                continue
            input_path = (HERE / source if source in PACKAGED else LOCAL) / name
            archive = PACKAGED.get(source, source)
            if args.stage:
                data = input_path.read_bytes()
            elif archive in sources:
                data = sources[archive][origin]
            else:
                continue
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch for {source} {origin} (installed as {name})")
            payload[args.stage / name if args.stage else input_path] = data
    # Verify the entire selected set before replacing any previously good files.
    dest = args.stage or LOCAL
    for path, data in payload.items():
        install(path, data)
    if args.stage:
        for name, target in vendor_links.items():
            link = dest / name
            link.parent.mkdir(parents=True, exist_ok=True)
            link.unlink(missing_ok=True)
            link.symlink_to(target)
        install(dest / "LICENSE.wireless-regdb", (HERE / "wireless-regdb/LICENSE").read_bytes())
        stage_links(dest)
    print(f"{len(payload)} firmware files {'staged' if args.stage else 'imported'}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"curate: {error}")
