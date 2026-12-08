#!/usr/bin/env bash
set -eu
cd -- "$(dirname "$0")"
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/orbital}
[[ -d $XDG_RUNTIME_DIR ]] || install -d -m700 "$XDG_RUNTIME_DIR"
export QT_QPA_PLATFORM=${QT_QPA_PLATFORM:-eglfs}
export QT_SCALE_FACTOR=${QT_SCALE_FACTOR:-3}
export ORBITAL_TOUCH_INPUT_PATH=${ORBITAL_TOUCH_INPUT_PATH:-/dev/input/rubens-touch}
export ORBITAL_POWER_KEY_PATH=${ORBITAL_POWER_KEY_PATH:-/dev/input/rubens-power}
export ORBITAL_VOLUME_KEY_PATH=${ORBITAL_VOLUME_KEY_PATH:-$ORBITAL_POWER_KEY_PATH,/dev/input/rubens-keypad}
# EGLFS selects the KMS display. Point it at the card driving the DSI panel
# on systems where Panthor probes before the MediaTek display controller.
if [[ -z ${QT_QPA_EGLFS_KMS_CONFIG:-} ]]; then
    for connector in /sys/class/drm/card*-DSI-*; do
        [[ -r $connector/status && $(<"$connector/status") == connected ]] || continue
        card=${connector##*/}
        export ORBITAL_DRM_DEVICE=${ORBITAL_DRM_DEVICE:-/dev/dri/${card%%-*}}
        printf '{"device":"%s"}\n' "$ORBITAL_DRM_DEVICE" > "$XDG_RUNTIME_DIR/kms.json"
        export QT_QPA_EGLFS_KMS_CONFIG="$XDG_RUNTIME_DIR/kms.json"
        break
    done
fi
IFS=, read -r -a keys <<< "$ORBITAL_POWER_KEY_PATH,$ORBITAL_VOLUME_KEY_PATH"
for key in "${keys[@]}"; do
    [[ -r $key ]] || { echo "Waiting for $key" >&2; exit 1; }
done
event=$(readlink -e "$ORBITAL_TOUCH_INPUT_PATH")
export ORBITAL_TOUCH_INHIBIT_PATH=${ORBITAL_TOUCH_INHIBIT_PATH:-/sys/class/input/${event##*/}/device/inhibited}
export QT_QPA_EGLFS_DISABLE_INPUT=1
export QT_QPA_GENERIC_PLUGINS="evdevtouch:$ORBITAL_TOUCH_INPUT_PATH"
exec systemd-inhibit --what=handle-power-key --who=Orbital --why="Orbital manages screen power" --mode=block ./Orbital "$@"
