#!/usr/bin/env python3
"""Prepare the 0049 configuration patch from the currently running docs image.
Run on the host, before rebuilding Docker. No tracked files or real .env are read
for secrets or written; only public package metadata and configuration templates
are inspected. Git applies nothing to the working tree.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

PYTHON = ('matplotlib', 'python-docx')
NODE = ('@mermaid-js/mermaid-cli', 'yauzl', 'remark-cli', 'remark-gfm', 'bun')
VERSION = re.compile(r'[0-9][0-9A-Za-z.+!-]*\Z')
PATCH_NAME = '0049-configuration-and-dependencies.patch'
# This executes inside the already validated container. It reads only package
# metadata, not environment values, credential files or OpenCode sessions.
PROBE = r'''
import importlib.metadata as m, json, subprocess, sys
from pathlib import Path
names = ('@mermaid-js/mermaid-cli', 'yauzl', 'remark-cli', 'remark-gfm', 'bun')
root = Path(subprocess.check_output(['npm', 'root', '-g'], text=True).strip())
print(json.dumps({'python': {n:m.version(n) for n in ('matplotlib','python-docx')},
                  'node': {n:json.loads((root/n/'package.json').read_text())['version'] for n in names},
                  'python_runtime': sys.version.split()[0],
                  'node_runtime': subprocess.check_output(['node','--version'],text=True).strip()}))
'''
DOCKERIGNORE = '''# Allow only files used by COPY in Dockerfile. Runtime mounts are separate.
**
!Dockerfile
!entrypoint.sh
!requirements.txt
!pom.xml
!doc/
!doc/**
!src/
!src/**
!scripts/
!scripts/**
# Never send nested credential files, caches or dependency installations.
**/.env
**/.env.*
**/.git
**/.git/**
**/.venv
**/.venv/**
**/__pycache__
**/__pycache__/**
**/*.py[cod]
**/node_modules
**/node_modules/**
**/.pytest_cache
**/.pytest_cache/**
**/output
**/output/**
**/target
**/target/**
'''
ENV_NOTES = '''
# Optional fallback interval for Google only (default 16000 ms; 1000..300000).
FLC_LLM_INTERVAL_MS=16000
# Optional forced output cap for Google only (1024..65536). Blank = no forced cap.
FLC_LLM_MAX_OUTPUT_TOKENS=
'''
GUIDE = '''# HARNESS environment and dependency configuration

## Configuration matrix

Copy `.env.example` to `.env` locally if it does not already exist. Do not
commit `.env`, print its values, or paste the resolved `docker compose config`
output into logs. Use `docker compose config --quiet` for validation.

| Variable | Consumer | Meaning |
|---|---|---|
| `UID`, `GID` | Compose build arguments | Host identity, defaults 1000/1000; set to `id -u` / `id -g` values |
| `GOOGLE_GENERATIVE_AI_API_KEY` | OpenCode Google provider | Optional Google credential |
| `OPENROUTER_API_KEY` | OpenCode OpenRouter provider | Optional OpenRouter credential |
| `FLC_LLM_INTERVAL_MS` | Google quota guard | Fallback interval, 16000 ms by default; 1000–300000 |
| `FLC_LLM_MODEL_INTERVALS_JSON` | Google quota guard | Exact model ID without provider prefix to interval mapping; empty means fallback |
| `FLC_LLM_MAX_OUTPUT_TOKENS` | Google quota guard | Optional cap 1024–65536; blank means no forced cap |
| `PUPPETEER_CACHE_DIR` | Dockerfile, Mermaid renderer | Container-managed browser cache |
| `PUPPETEER_EXECUTABLE_PATH` | Dockerfile, Mermaid renderer | Container-managed executable path |

The quota guard is scoped to Google; it does not set limits on OpenRouter or
OpenCode-hosted models. Model availability and provider quotas are external.
Compose still injects the local env file into the service environment for
compatibility with provider authentication. It no longer mounts the file
itself. Credentials remain accessible to processes inside the service: this
is not a sandbox or a secret manager. The OpenCode named volume and read-only
Git metadata mount remain unchanged.

## Dependency policy

`requirements.txt` declares the direct Python dependencies used by the image.
The Dockerfile installs the exact direct Python and global npm versions
observed in the previously working docs container. No arbitrary upgrade is
part of this change. The Mermaid browser installer uses the Puppeteer CLI
resolved from the installed Mermaid CLI, not an independently fetched latest
Puppeteer. Keep the stable browser path introduced in 0048.

Direct pins are not a complete dependency lock: transitive packages, the
Maven base image, apt packages, NodeSource and the OpenCode v2 installer remain
external build inputs. Their versions and compatibility still need to be
verified at build time. Do not claim byte-for-byte image reproducibility.
`yauzl`, `remark-cli`, `remark-gfm`, `bun` and `python-docx` are retained until
consumer analysis in 0050. The host Review Manager uses the standard library.

## Validation

From the host, use `docker compose config --quiet`, then
`docker compose build docs` and `docker compose up -d --force-recreate docs`.
Run `docker compose exec -u devuser docs bash scripts/smoke_docs_container.sh`
and `docker compose exec -u devuser docs python3 -m unittest discover -s scripts/tests/unit -q`.
The smoke script is supplied by 0048; if absent, restore that file from the
0048 patch before running it. Do not remove the named OpenCode volume.

`.dockerignore` intentionally allows only the current Dockerfile COPY inputs;
update it together with any new COPY input. It is independent of the runtime
bind mounts. Git ignores local environment variants and Python caches. Existing
tracked files are not untracked by ignore rules; check the inventory separately.
'''
TEST = '''"""0049 configuration contract, offline and without real credentials."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]


class EnvironmentConfigurationTests(unittest.TestCase):
    def test_direct_dependencies_and_browser_installer(self):
        dockerfile = (ROOT / 'Dockerfile').read_text()
        req = (ROOT / 'requirements.txt').read_text()
        for package in ('matplotlib', 'python-docx'):
            self.assertRegex(req, rf'(?m)^{package}==[0-9][^\\s]+$')
        self.assertIn('-r /opt/harness/requirements.txt', dockerfile)
        for package in ('@mermaid-js/mermaid-cli', 'yauzl', 'remark-cli', 'remark-gfm', 'bun'):
            self.assertRegex(dockerfile, re.escape(package) + r'@[0-9][^\\s]+')
        self.assertIn('req.resolve("puppeteer/package.json")', dockerfile)
        self.assertNotIn('npx --yes puppeteer browsers install', dockerfile)

    def test_environment_template_and_compose(self):
        compose = (ROOT / 'docker-compose.yml').read_text()
        template = (ROOT / '.env.example').read_text()
        self.assertIn('env_file: .env', compose)
        self.assertNotRegex(compose, r'(?m)^\\s*-\\s*\\./\\.env:')
        self.assertIn('./.git:/workspace/.git:ro', compose)
        self.assertIn('flc-opencode-data:/home/devuser/.local/share/opencode', compose)
        for name in ('UID', 'GID', 'GOOGLE_GENERATIVE_AI_API_KEY', 'OPENROUTER_API_KEY',
                     'FLC_LLM_INTERVAL_MS', 'FLC_LLM_MODEL_INTERVALS_JSON', 'FLC_LLM_MAX_OUTPUT_TOKENS'):
            self.assertRegex(template, rf'(?m)^{name}=')
        for name in ('GOOGLE_GENERATIVE_AI_API_KEY', 'OPENROUTER_API_KEY'):
            self.assertRegex(template, rf'(?m)^{name}=$')

    def test_git_ignore_secret_variants_and_keep_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            (root / '.gitignore').write_bytes((ROOT / '.gitignore').read_bytes())
            for path in ('.env', '.env.local', 'scripts/.env.test', 'scripts/__pycache__/foo.pyc'):
                self.assertEqual(subprocess.run(['git', 'check-ignore', '-q', path], cwd=root).returncode, 0, path)
            self.assertEqual(subprocess.run(['git', 'check-ignore', '-q', '.env.example'], cwd=root).returncode, 1)

    def test_build_context_policy(self):
        rules = (ROOT / '.dockerignore').read_text().splitlines()
        effective = [line for line in rules if line and not line.startswith('#')]
        self.assertEqual(effective[0], '**')
        for path in ('Dockerfile', 'entrypoint.sh', 'pom.xml', 'requirements.txt', 'doc/**', 'src/**', 'scripts/**'):
            self.assertIn('!' + path, effective)
        for path in ('**/.env', '**/.env.*', '**/.git/**', '**/output/**', '**/node_modules/**'):
            self.assertIn(path, effective)
            self.assertGreater(effective.index(path), effective.index('!scripts/**'))
'''


def git(root: Path, *args: str) -> bytes:
    proc = subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=root, capture_output=True)
    if proc.returncode:
        raise ValueError(f'git {args[0]} failed: {proc.stderr.decode(errors="replace").strip()}')
    return proc.stdout


def validate_versions(data: dict) -> dict:
    result = {}
    for section, names in (('python', PYTHON), ('node', NODE)):
        values = data.get(section)
        if not isinstance(values, dict) or set(values) != set(names):
            raise ValueError(f'Missing or unexpected {section} packages in running container')
        if any(not isinstance(v, str) or not VERSION.fullmatch(v) for v in values.values()):
            raise ValueError(f'Invalid package version in {section}')
        result[section] = {name: values[name] for name in names}
    for key in ('python_runtime', 'node_runtime'):
        value = data.get(key)
        if isinstance(value, str) and re.fullmatch(r'v?[0-9][0-9A-Za-z.+-]*', value):
            result[key] = value
    return result


def capture(root: Path) -> dict:
    proc = subprocess.run(['docker', 'compose', 'exec', '-T', '-u', 'devuser', 'docs', 'python3', '-c', PROBE],
                          cwd=root, capture_output=True, text=True, timeout=90)
    if proc.returncode:
        raise ValueError('Cannot inspect running docs container; check docker compose ps and installed tools. No patch generated.')
    return validate_versions(json.loads(proc.stdout))


def safe(root: Path, rel: str) -> Path:
    path = root
    for part in Path(rel).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f'Refusing symlink: {rel}')
    return path


def replace_once(text: str, old: str, new: str, name: str) -> str:
    if text.count(old) == 1 and new not in text:
        return text.replace(old, new, 1)
    if text.count(old) == 0 and text.count(new) == 1:
        return text
    raise ValueError(f'Unexpected context in {name}; inspect local changes before retrying')


def plan(root: Path, versions: dict) -> dict[str, tuple[bytes | None, bytes]]:
    versions = validate_versions(versions)
    changes = {}
    def update(rel, transform=None, new=None):
        path = safe(root, rel)
        before = path.read_bytes() if path.is_file() else None
        if transform is not None:
            if before is None:
                raise ValueError(f'Missing required file: {rel}')
            after = transform(before.decode('utf-8')).encode('utf-8')
        else:
            after = new.encode('utf-8')
            if before is not None and before != after:
                raise ValueError(f'{rel} already exists with different content; refusing overwrite')
        if before != after:
            changes[rel] = (before, after)

    req = '# Direct Python dependencies observed in the validated docs container.\n' + ''.join(f'{n}=={versions["python"][n]}\n' for n in PYTHON)
    update('requirements.txt', new=req)
    update('.dockerignore', new=DOCKERIGNORE)
    update('doc/HARNESS_ENVIRONMENT.md', new=GUIDE)
    update('scripts/tests/unit/test_environment_configuration.py', new=TEST)
    npm = ' '.join(f'{n}@{versions["node"][n]}' for n in NODE)
    # Resolve Puppeteer relative to Mermaid CLI, including nested/hoisted installs.
    browser = '''RUN puppeteer_cli="$(node -e 'const path=require("node:path"); const {createRequire}=require("node:module"); const req=createRequire(path.join(process.argv[1], "@mermaid-js/mermaid-cli/package.json")); const pkg=req.resolve("puppeteer/package.json"); const bin=require(pkg).bin; console.log(path.resolve(path.dirname(pkg), typeof bin==="string" ? bin : bin.puppeteer));' "$(npm root -g)")" && \\
    node "$puppeteer_cli" browsers install chrome-headless-shell --path=/opt/puppeteer/cache && \\'''
    def dockerfile(text):
        text = replace_once(text, 'RUN pip install --break-system-packages matplotlib python-docx',
            'COPY requirements.txt /opt/harness/requirements.txt\nRUN python3 -m pip install --break-system-packages --no-cache-dir -r /opt/harness/requirements.txt && \\\n    python3 -m pip check', 'Dockerfile Python dependencies')
        text = replace_once(text, 'RUN npm install -g @mermaid-js/mermaid-cli yauzl remark-cli remark-gfm bun',
                            'RUN npm install -g ' + npm, 'Dockerfile npm dependencies')
        text = replace_once(text, 'RUN npx --yes puppeteer browsers install chrome-headless-shell --path=/opt/puppeteer/cache && \\',
                            browser, 'Dockerfile Puppeteer installer')
        if 'ENV PUPPETEER_EXECUTABLE_PATH=/opt/puppeteer/chrome-headless-shell' not in text:
            raise ValueError('Apply 0048 Docker runtime hardening first')
        return text
    update('Dockerfile', dockerfile)
    update('docker-compose.yml', lambda s: s.replace('      - ./.env:/workspace/.env:ro\n', '', 1) if '      - ./.env:/workspace/.env:ro\n' in s else s)
    def ignore(s):
        if not re.search(r'(?m)^\.env\s*$', s):
            raise ValueError('Expected existing .env ignore rule')
        if not re.search(r'(?m)^\.env\.\*$', s):
            s = s.rstrip('\n') + '\n.env.*\n!.env.example\n'
        if not re.search(r'(?m)^\*\.py\[cod]$', s):
            s = s.rstrip('\n') + '\n\n# Python local artifacts\n*.py[cod]\n.pytest_cache/\n'
        return s
    update('.gitignore', ignore)
    def env(s):
        # The real .env is never opened or modified.
        for key in ('GOOGLE_GENERATIVE_AI_API_KEY', 'OPENROUTER_API_KEY'):
            if not re.search(rf'(?m)^{key}=$', s):
                raise ValueError('Provider credential placeholders must be blank in .env.example')
        for line in ENV_NOTES.splitlines():
            if line.startswith('FLC_') and re.search(r'(?m)^' + re.escape(line.split('=')[0]) + '=', s):
                continue
            # Preserve existing settings and append only missing entries/comments.
            if line and line not in s.splitlines():
                s = s.rstrip('\n') + '\n' + line + '\n'
        return s
    update('.env.example', env)
    return changes


def build_patch(root: Path, changes) -> bytes:
    if not changes:
        return b''
    with tempfile.TemporaryDirectory(prefix='flc-0049-') as tmp:
        sandbox = Path(tmp)
        git(sandbox, 'init', '-q')
        for rel, (before, _) in changes.items():
            if before is not None:
                target = sandbox / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(before)
                shutil.copymode(root / rel, target)
                git(sandbox, 'add', '-f', '--', rel)
        for rel, (before, after) in changes.items():
            target = sandbox / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(after)
            if before is None:
                git(sandbox, 'add', '-N', '-f', '--', rel)
        diff = git(sandbox, 'diff', '--binary', '--no-ext-diff', '--no-color', '--')
        if not diff:
            raise ValueError('Unexpected empty patch')
        for rel, (before, _) in changes.items():
            target = sandbox / rel
            if before is None:
                target.unlink()
            else:
                target.write_bytes(before)
        patch = sandbox / 'candidate.patch'
        patch.write_bytes(diff)
        git(sandbox, 'apply', '--check', '--whitespace=error', str(patch))
        git(sandbox, 'apply', '--whitespace=error', str(patch))
        for rel, (_, after) in changes.items():
            if (sandbox / rel).read_bytes() != after:
                raise ValueError(f'Patch does not reproduce intended content: {rel}')
        git(root, 'apply', '--check', '--whitespace=error', str(patch))
        return diff


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if not (root / 'run_all_agents.py').is_file() or not (root / 'scripts/tests/unit').is_dir():
            raise ValueError('Run from the refactored repository root with the relocated unit suite')
        versions = capture(root)
        changes = plan(root, versions)
        diff = build_patch(root, changes)
        out = safe(root, 'output/configuration')
        out.mkdir(parents=True, exist_ok=True)
        patch = safe(root, f'output/configuration/{PATCH_NAME}')
        report = safe(root, 'output/configuration/0049-dependency-report.json')
        patch.write_bytes(diff)
        report.write_text(json.dumps({'observed_versions': versions, 'changed_files': sorted(changes),
                                      'patch_checked': bool(diff), 'full_dependency_lock': False}, indent=2) + '\n')
        print(f'{len(changes)} files to change; no tracked files modified.\nPatch: {patch.relative_to(root)}\nReport: {report.relative_to(root)}')
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'0049 preparation blocked: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
