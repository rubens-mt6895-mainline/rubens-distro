#!/usr/bin/env bash
set -euo pipefail

DISTRO=$(cd -- "$(dirname -- "$0")" && pwd)

usage() {
    cat <<'USAGE'
Usage: ./build.sh {boot|clean}
  boot           Build Rubens U-Boot and pack build/boot.img
  clean          Remove workspace/build intermediates
  kernel/sysmod  Planned kernel and system-module packaging
  rootfs         Planned root filesystem build
USAGE
}

if (( $# != 1 )); then
    usage >&2
    exit 2
fi

case "$1" in
    boot) exec "$DISTRO/uboot/rubens-build.sh" ;;
    clean) rm -rf -- "$DISTRO/workspace/build" ;;
    kernel|sysmod|rootfs)
        printf '%s is planned. See README.md for the reference repositories.\n' "$1" >&2
        exit 2
        ;;
    help|-h|--help) usage ;;
    *) usage >&2; exit 2 ;;
esac
