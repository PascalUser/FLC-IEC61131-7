#!/usr/bin/env bash
# Run inside the docs service as devuser. No model calls or tracked writes.
set -euo pipefail
cd /workspace
[[ "$(id -u)" != 0 && "$(id -un)" == devuser ]]
[[ "$HOME" == /home/devuser ]]
printf 'User: %s\n' "$(id)"
for tool in git java mvn python3 node npm npx mmdc pandoc opencode; do
    command -v "$tool" >/dev/null || { echo "Missing tool: $tool" >&2; exit 1; }
done
python3 --version
node --version
opencode --version
python3 -c 'import matplotlib, docx'
# Read Git metadata, without requesting optional index writes.
git --no-optional-locks rev-parse --verify HEAD >/dev/null
git --no-optional-locks ls-files >/dev/null
for dir in /workspace/output /home/devuser/.local/share/opencode; do
    probe="$(mktemp "$dir/.harness-smoke.XXXXXXXX")"
    rm -- "$probe"
done
# Test both the image-level browser setting and the actual renderer used by the UI.
test -x "${PUPPETEER_EXECUTABLE_PATH:?Missing Chromium path}"
"$PUPPETEER_EXECUTABLE_PATH" --version
python3 - <<'PY'
import tempfile
from pathlib import Path
from scripts.src.render_mermaid import find_chrome_executable, render_mermaid

browser = find_chrome_executable()
if not browser:
    raise SystemExit('Harness cannot discover Chromium')
with tempfile.TemporaryDirectory(prefix='harness-smoke-') as tmp:
    target = Path(tmp) / 'diagram.png'
    if not render_mermaid('flowchart LR\n    A --> B\n', target):
        raise SystemExit('Mermaid rendering failed')
    with target.open('rb') as image:
        if image.read(8) != b'\x89PNG\r\n\x1a\n':
            raise SystemExit('Renderer did not produce PNG')
print('Mermaid rendering OK')
PY
printf 'Docs container smoke checks passed.\n'
