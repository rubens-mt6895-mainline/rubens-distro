#!/usr/bin/env bash
# Install one public key and verify key-only login. Run manually after deployment.
set -euo pipefail
usage() { echo "Usage: $0 [user@host [key.pub]]"; }
if [[ ${1:-} == --help ]]; then usage; exit 0; fi
if (( $# > 2 )); then usage >&2; exit 2; fi
target=${1:-${RUBENS_SSH:-${RUBENS_USER:-rubens}@172.16.42.1}}
key=${2:-${RUBENS_PUBKEY:-$HOME/.ssh/id_ed25519.pub}}
[[ $target != -* && -r $key && $key == *.pub ]] || { echo 'Expected an SSH destination and readable .pub key' >&2; exit 2; }
opts=(-o StrictHostKeyChecking=accept-new -o ConnectTimeout=8)
SSHPASS=${RUBENS_PASS:-1234} sshpass -e ssh-copy-id "${opts[@]}" -i "$key" "$target"
ssh "${opts[@]}" -o BatchMode=yes -o PreferredAuthentications=publickey -o IdentitiesOnly=yes \
    -i "${key%.pub}" "$target" 'echo KEY-LOGIN-OK'
