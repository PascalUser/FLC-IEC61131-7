#!/bin/bash
set -euo pipefail

owner="$(id -u devuser):$(id -g devuser)"
mkdir -p /home/devuser/.local/share/opencode /home/devuser/.local/state \
         /home/devuser/.cache /home/devuser/.config /workspace/output
# The named OpenCode volume can contain files owned by an earlier container UID.
chown -R "$owner" /home/devuser/.local /home/devuser/.cache /home/devuser/.config
# output/ is a host bind mount. Prepare only its root if necessary; never
# recursively change ownership of archived results or proposals.
if ! gosu devuser test -w /workspace/output; then
    chown "$owner" /workspace/output
fi
if ! gosu devuser test -w /workspace/output; then
    echo 'output/ is not writable by devuser; check host UID/GID and permissions.' >&2
    exit 1
fi
exec gosu devuser "$@"
