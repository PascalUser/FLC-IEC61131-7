"""Offline configuration checks, not proof of live OpenCode compatibility."""
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]


def local_plugin_declarations(plugins: Path) -> list[Path]:
    """Inspect project plugin files, not installed dependency declarations."""
    declarations = []
    for directory, subdirs, files in os.walk(plugins):
        subdirs[:] = [name for name in subdirs if name != 'node_modules']
        declarations.extend(Path(directory) / name for name in files
                            if name.endswith('.d.ts'))
    return sorted(declarations)


class OpenCodeRuntimeConfigurationTests(unittest.TestCase):
    def test_cli_install_is_pinned_and_verified(self):
        dockerfile = (ROOT / 'Dockerfile').read_text()
        self.assertRegex(dockerfile, r'(?m)^ARG OPENCODE_VERSION=\d+\.\d+\.\d+$')
        self.assertIn('--version "$OPENCODE_VERSION" --no-modify-path', dockerfile)
        self.assertIn('opencode --version', dockerfile)
        self.assertIn('test "${installed#v}" = "$OPENCODE_VERSION"', dockerfile)
        self.assertNotIn('https://opencode.ai/v2/install | bash', dockerfile)

    def test_container_init_preserves_session_volume(self):
        compose = (ROOT / 'docker-compose.yml').read_text()
        self.assertRegex(compose, r'(?m)^  docs:\n(?:    #.*\n)*    init: true$')
        self.assertIn('flc-opencode-data:/home/devuser/.local/share/opencode', compose)

    def test_declaration_is_outside_plugin_discovery(self):
        plugins = ROOT / '.opencode/plugins'
        self.assertEqual(local_plugin_declarations(plugins), [])
        self.assertTrue((plugins.parent / 'types/opencode-plugin.d.ts').is_file())
        config = json.loads((plugins / 'tsconfig.json').read_text())
        self.assertIn('../types/**/*.d.ts', config['include'])
        self.assertTrue((plugins / 'flc-quota-guard/index.ts').is_file())

    def test_declaration_scan_ignores_dependencies_but_detects_local_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            plugins = Path(tmp)
            for path in ('node_modules/pkg/index.d.ts',
                         'guard/node_modules/pkg/index.d.ts'):
                dependency = plugins / path
                dependency.parent.mkdir(parents=True)
                dependency.touch()
            self.assertEqual(local_plugin_declarations(plugins), [])
            local = plugins / 'guard/local.d.ts'
            local.touch()
            self.assertEqual(local_plugin_declarations(plugins), [local])

    def test_retired_default_model_is_removed(self):
        config = json.loads((ROOT / 'opencode.json').read_text())
        self.assertRegex(config['model'], r'^[^/]+/[^/]+$')
        self.assertNotEqual(config['model'], 'opencode/flint-40b-free')


if __name__ == '__main__':
    unittest.main()
