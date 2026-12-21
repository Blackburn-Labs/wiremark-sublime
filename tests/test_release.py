"""Release guards must fail before an incorrect or incomplete upload."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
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

    def test_missing_or_extra_packages_cannot_publish(self):
        for names in ([], [release.PACKAGE, 'Wiremark-osx-arm64.sublime-package']):
            with tempfile.TemporaryDirectory() as temp, patch.object(release.subprocess, 'check_output') as gh:
                for name in names:
                    (Path(temp) / name).write_bytes(b'package')
                with self.assertRaisesRegex(ValueError, 'Exactly one'):
                    release.publish('v' + release.version(), 'owner/repo', Path(temp))
                gh.assert_not_called()

    def test_mismatched_published_asset_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            (output / release.PACKAGE).write_bytes(b'package')
            existing = {'assets': [{'name': release.PACKAGE, 'digest': 'sha256:wrong'}]}
            with patch.object(release.subprocess, 'check_output', return_value=json.dumps(existing)), \
                 patch.object(release.subprocess, 'run') as upload:
                with self.assertRaisesRegex(ValueError, 'refusing to overwrite'):
                    release.publish('v' + release.version(), 'owner/repo', output)
                upload.assert_not_called()

    def test_retry_preserves_identical_assets_and_only_uploads_missing_file(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            (output / release.PACKAGE).write_bytes(b'package')
            existing = {'assets': [{'name': path.name, 'digest': 'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()}
                                   for path in output.iterdir()]}
            with patch.object(release.subprocess, 'check_output', return_value=json.dumps(existing)), \
                 patch.object(release.subprocess, 'run') as upload:
                release.publish('v' + release.version(), 'owner/repo', output)
                upload.assert_called_once()
                self.assertIn('SHA256SUMS.txt', str(upload.call_args.args[0]))
                self.assertNotIn('--clobber', upload.call_args.args[0])

    def test_manifest_and_workflow_publish_one_package_for_every_platform(self):
        manifest = json.loads((ROOT / 'repository.json').read_text())
        releases = manifest['packages'][0]['releases']
        self.assertEqual(len(releases), 1)
        self.assertEqual(releases[0]['asset'], release.PACKAGE)
        self.assertEqual(releases[0]['platforms'], ['*'])
        workflow = (ROOT / '.github/workflows/release.yml').read_text()
        self.assertNotIn('fetch-runtime', workflow)
        self.assertNotIn('platform:', workflow)
        self.assertNotIn('.node-version', workflow)
        self.assertIn('release.py build\n', workflow)
        self.assertIn('smoke dist/' + release.PACKAGE, workflow)
        self.assertFalse((ROOT / '.node-version').exists())

    def test_upgrade_message_exists_for_the_current_version(self):
        messages = json.loads((ROOT / 'messages.json').read_text())
        self.assertIn('install', messages)
        self.assertIn(release.version(), messages)
        for name in messages.values():
            text = (ROOT / name).read_text(encoding='utf-8')
            self.assertIn('Node.js 18 or newer', text)
            self.assertIn('node_path', text)

    def test_native_binaries_are_recognized_by_name_and_header(self):
        for name, data in [('x/index.node', b'text'), ('bin/node', b'\x7fELF\x02'), ('node.exe', b''),
                           ('a/b', b'MZ\x90\x00'), ('lib/x.dylib', b''), ('mac/node', b'\xcf\xfa\xed\xfe'),
                           ('mac/fat', b'\xca\xfe\xba\xbe'), ('libc.so.6', b'')]:
            self.assertTrue(release.native_binary(name, data), name)
        for name, data in [('renderer/node_modules/@resvg/resvg-wasm/index_bg.wasm', b'\x00asm\x01'),
                           ('renderer/fonts/ComicNeue-Regular.ttf', b'\x00\x01\x00\x00'),
                           ('renderer/render.mjs', b'import'), ('lib/node_finder.py', b'"""')]:
            self.assertIsNone(release.native_binary(name, data), name)

    def test_build_refuses_a_native_binary(self):
        with tempfile.TemporaryDirectory() as temp:
            flagged = lambda name, data: 'native extension' if name == 'renderer/render.mjs' else None
            with patch.object(release, 'native_binary', side_effect=flagged):
                with self.assertRaisesRegex(ValueError, 'Refusing to package renderer/render.mjs'):
                    release.build(Path(temp))

    @unittest.skipUnless(shutil.which('node'), 'Node.js is required for the packaged smoke test')
    def test_built_package_has_no_runtime_or_native_code_and_renders(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = release.build(Path(temp))
            self.assertEqual(archive.name, release.PACKAGE)
            with zipfile.ZipFile(archive) as package:
                names = package.namelist()
                for name in names:
                    self.assertIsNone(release.native_binary(name, package.read(name)), name)
            self.assertFalse(any(name.startswith('runtime/') for name in names))
            self.assertFalse(any(name.endswith('.node') for name in names))
            self.assertFalse(any('resvg-js' in name for name in names))
            for required in ['.no-sublime-package', 'messages.json', 'messages/install.txt',
                             'renderer/node_modules/@resvg/resvg-wasm/index_bg.wasm',
                             'renderer/licenses/resvg-MPL-2.0.txt', 'renderer/fonts/OFL.txt']:
                self.assertIn(required, names)
            release.smoke(archive)
