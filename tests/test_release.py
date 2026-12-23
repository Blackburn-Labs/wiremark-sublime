"""Release guards must fail before an incorrect or incomplete upload."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).parent.parent
spec = importlib.util.spec_from_file_location('wiremark_release', ROOT / 'scripts/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTests(unittest.TestCase):
    def test_wrong_tag_fails_before_build_or_publish(self):
        self.assertEqual(release.check_tag('v' + release.version()), 'v' + release.version())
        with self.assertRaisesRegex(ValueError, 'does not match'):
            release.check_tag('v99.0.0')

    def test_repository_and_workflow_install_from_tags(self):
        manifest = json.loads((ROOT / 'repository.json').read_text())
        self.assertEqual(manifest['packages'][0]['releases'], [{'sublime_text': '>=4088', 'tags': True}])
        workflow = (ROOT / '.github/workflows/test.yml').read_text()
        self.assertIn("tags: ['v*']", workflow)
        self.assertIn('release.py smoke dist/' + release.ARCHIVE, workflow)
        self.assertIn('git diff --exit-code -- renderer/dist lib/metadata.json', workflow)
        self.assertNotIn('release.py publish', workflow)
        self.assertFalse((ROOT / '.node-version').exists())

    def test_install_and_upgrade_messages_explain_node_setup(self):
        # Upgrade notes are optional per release; 0.2.0 is the one that changed setup.
        messages = json.loads((ROOT / 'messages.json').read_text())
        self.assertIn('install', messages)
        self.assertIn('0.2.0', messages)
        for name in messages.values():
            text = (ROOT / name).read_text(encoding='utf-8')
            self.assertIn('Node.js 18 or newer', text)
            self.assertIn('node_path', text)

    def test_native_binaries_are_recognized_by_name_and_header(self):
        for name, data in [('x/index.node', b'text'), ('bin/node', b'\x7fELF\x02'), ('node.exe', b''),
                           ('a/b', b'MZ\x90\x00'), ('lib/x.dylib', b''), ('mac/node', b'\xcf\xfa\xed\xfe'),
                           ('mac/fat', b'\xca\xfe\xba\xbe'), ('libc.so.6', b'')]:
            self.assertTrue(release.native_binary(name, data), name)
        for name, data in [('renderer/dist/resvg.wasm', b'\x00asm\x01'),
                           ('renderer/fonts/ComicNeue-Regular.ttf', b'\x00\x01\x00\x00'),
                           ('renderer/render.mjs', b'import'), ('lib/node_finder.py', b'"""')]:
            self.assertIsNone(release.native_binary(name, data), name)

    def test_smoke_refuses_a_native_binary_and_development_files(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = release.archive(Path(temp))
            for name, data in [('renderer/x.node', b'text'), ('renderer/dist/x', b'\x7fELF\x02'),
                               ('tests/test_x.py', b''), ('renderer/node_modules/a/index.js', b'')]:
                broken = Path(temp) / 'broken.zip'
                shutil.copy(archive, broken)
                with zipfile.ZipFile(broken, 'a') as zipped:
                    zipped.writestr('Wiremark/' + name, data)
                with self.assertRaisesRegex(ValueError, 'Package (contains|must not include)'):
                    release.smoke(broken)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is required for the packaged smoke test')
    def test_tag_zip_is_complete_has_no_native_code_and_renders(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = release.archive(Path(temp))
            with zipfile.ZipFile(archive) as zipped:
                names = [name[len('Wiremark/'):] for name in zipped.namelist()]
            for required in ['.no-sublime-package', 'messages/install.txt', 'renderer/dist/render.mjs',
                             'renderer/dist/resvg.wasm', 'renderer/fonts/OFL.txt']:
                self.assertIn(required, names)
            self.assertFalse(any(name.startswith(('tests/', 'scripts/', 'renderer/node_modules/')) for name in names))
            release.smoke(archive)
