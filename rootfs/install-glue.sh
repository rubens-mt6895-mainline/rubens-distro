#!/usr/bin/env bash
# Phase 2 hook. Install the stable rootfs entry points into an offline root.
set -euo pipefail
target=$(realpath -e "${1:?expected rootfs staging directory}")
[[ $target != / && -d $target/usr ]] || { echo 'Expected an offline rootfs with /usr' >&2; exit 1; }
link() {
    local src=$1 dest=$target/$2
    mkdir -p "$(dirname "$dest")"
    if [[ -L $dest && $(readlink "$dest") == "$src" ]]; then return; fi
    ln -sT "$src" "$dest"
}
store=/mnt/sysmod/glue
link "$store/scripts/rubens-kernel-glue" usr/lib/systemd/system-generators/rubens-kernel-glue
link "$store/scripts/rubens-fpc-authorize" usr/local/sbin/rubens-fpc-authorize
for unit in rubens-fpc-prompt.path rubens-fpc-prompt.service; do
    link "$store/fingerprint/$unit" "usr/lib/systemd/user/$unit"
done
link "$store/fingerprint/rubens-fpc-prompt.path" usr/lib/systemd/user/graphical-session.target.wants/rubens-fpc-prompt.path
link "$store/fingerprint/org.rubens.fingerprint.policy" usr/share/polkit-1/actions/org.rubens.fingerprint.policy
for path in MediaTek/mt6895_mt6368 conf.d/mt6895-mt6368; do
    link "$store/alsa/ucm2/$path" "usr/share/alsa/ucm2/$path"
done
