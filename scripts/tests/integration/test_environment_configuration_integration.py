"""0049 configuration contract, offline and without real credentials."""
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
            self.assertRegex(req, rf'(?m)^{package}==[0-9][^\s]+$')
        self.assertIn('-r /opt/harness/requirements.txt', dockerfile)
        for package in ('@mermaid-js/mermaid-cli', 'yauzl', 'remark-cli', 'remark-gfm', 'bun'):
            self.assertRegex(dockerfile, re.escape(package) + r'@[0-9][^\s]+')
        self.assertIn('req.resolve("puppeteer/package.json")', dockerfile)
        self.assertNotIn('npx --yes puppeteer browsers install', dockerfile)

    def test_environment_template_and_compose(self):
        compose = (ROOT / 'docker-compose.yml').read_text()
        template = (ROOT / '.env.example').read_text()
        self.assertIn('env_file: .env', compose)
        self.assertNotRegex(compose, r'(?m)^\s*-\s*\./\.env:')
        self.assertIn('./.git:/workspace/.git:ro', compose)
        self.assertIn('flc-opencode-data:/home/devuser/.local/share/opencode', compose)
        for name in ('Dockerfile', 'docker-compose.yml', '.dockerignore',
                     '.gitignore', '.env.example', 'requirements.txt'):
            with self.subTest(config=name):
                self.assertIn(f'./{name}:/workspace/{name}:ro', compose)
                self.assertTrue((ROOT / name).is_file(), name)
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
