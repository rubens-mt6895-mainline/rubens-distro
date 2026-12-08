#!/usr/bin/env bash
# Pack a completed offline Debian tree. Run as root with host F2FS support.
set -euo pipefail
check_only=0
if [[ ${1:-} == --check && $# == 2 ]]; then
    check_only=1
    tree=$(realpath -e "$2")
else
    [[ $# == 3 ]] || { echo 'Usage: pack-image.sh TREE OUTPUT_DIR BASENAME | --check TREE' >&2; exit 2; }
    tree=$(realpath -e "$1")
    out=$(realpath -m "$2")
    name=$3
    [[ $name =~ ^[[:alnum:]][[:alnum:]._-]*$ ]] || { echo 'Invalid image name' >&2; exit 2; }
fi
repo=$(cd "$(dirname "$0")/.." && pwd)
scratch=${SCRATCH:-$repo/workspace/build}
initrd=${INITRD:-$scratch/initrd.cpio.gz}
config=${KERNEL_OUT:-$scratch/linux-mt6895}/.config
grep -qx CONFIG_F2FS_FS=y "$config" || { echo 'F2FS must be built into the kernel' >&2; exit 1; }
[[ -x $tree/sbin/init ]] && awk '$1=="LABEL=rootfs" && $2=="/" && $3=="f2fs"{ok=1} END{exit !ok}' "$tree/etc/fstab" ||
    { echo 'Expected a bootable rootfs with LABEL=rootfs / f2fs' >&2; exit 1; }
tmp=$(realpath -m "${TMPDIR:-$scratch/tmp}")
for dir in "$tmp" "${out:-$tmp}"; do
    [[ $tree != / && $dir != "$tree" && $dir != "$tree/"* ]] ||
        { echo "Packing workspace overlaps the source tree: $dir" >&2; exit 1; }
done
mkdir -p "$tmp"
work=$(mktemp -d "$tmp/rubens-pack.XXXXXX")
partial=
mnt=$work/mnt
cleanup() {
    if mountpoint -q "$mnt"; then umount "$mnt" || { echo "Retained mounted $work" >&2; return 1; }; fi
    rm -rf --one-file-system -- "$work"
    if [[ -n $partial ]]; then rm -f -- "$partial"; fi
}
trap cleanup EXIT
gzip -dc "$initrd" | (cd "$work" && cpio --quiet -id --no-absolute-filenames expand-part sbin/resize.f2fs)
[[ -x $work/sbin/resize.f2fs && -x $work/expand-part ]] && grep -Fq /sbin/resize.f2fs "$work/expand-part" ||
    { echo 'Build the F2FS-capable Rubens initrd before packing userdata' >&2; exit 1; }

[[ $(readlink "$tree/usr/lib/systemd/system-generators/rubens-kernel-glue") == /mnt/sysmod/glue/scripts/rubens-kernel-glue ]] ||
    { echo 'Missing rootfs generator link' >&2; exit 1; }
if (( check_only )); then echo 'F2FS packing inputs passed.'; exit 0; fi
mkdir -p "$out"
partial=$(mktemp "$out/.$name.XXXXXX")

# Entries with large holes cost little on the staging host but need space
# when copied. Leave room for F2FS metadata, reserved segments and growth.
used=$(du -s -B1M --apparent-size "$tree" | cut -f1)
mib=$((used * 13 / 10 + 512))
(( mib >= 5120 )) || mib=5120
raw=$work/userdata.f2fs
truncate -s "${mib}M" "$raw"
mkfs.f2fs -f -l rootfs "$raw"
mkdir "$mnt"
mount -t f2fs -o loop "$raw" "$mnt"
cp -a -- "$tree/." "$mnt/"
umount "$mnt"
fsck.f2fs -f "$raw"
[[ $(blkid -p -s LABEL -o value "$raw") == rootfs ]]
img2simg "$raw" "$partial"
chmod 644 "$partial"
if [[ -n ${SUDO_UID:-} ]]; then chown "$SUDO_UID:${SUDO_GID:-$SUDO_UID}" "$partial"; fi
mv -fT "$partial" "$out/$name.simg"
echo "$out/$name.simg"
