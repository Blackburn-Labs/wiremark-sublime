"""Release guards must fail before an incorrect or incomplete upload."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('wiremark_release', Path(__file__).parent.parent / 'scripts/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTests(unittest.TestCase):
    def test_wrong_tag_fails_before_build_or_publish(self):
        self.assertEqual(release.check_tag('v' + release.version()), 'v' + release.version())
        with self.assertRaisesRegex(ValueError, 'does not match'):
            release.check_tag('v99.0.0')

    def packages(self, output):
        for target in release.TARGETS:
            (output / ('Wiremark-' + target + '.sublime-package')).write_bytes(target.encode())

    def test_incomplete_platform_matrix_cannot_publish(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(release.subprocess, 'check_output') as gh:
            with self.assertRaisesRegex(ValueError, 'All four'):
                release.publish('v' + release.version(), 'owner/repo', Path(temp))
            gh.assert_not_called()

    def test_mismatched_published_asset_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            self.packages(output)
            existing = {'assets': [{'name': 'Wiremark-osx-arm64.sublime-package', 'digest': 'sha256:wrong'}]}
            with patch.object(release.subprocess, 'check_output', return_value=json.dumps(existing)), \
                 patch.object(release.subprocess, 'run') as upload:
                with self.assertRaisesRegex(ValueError, 'refusing to overwrite'):
                    release.publish('v' + release.version(), 'owner/repo', output)
                upload.assert_not_called()

    def test_retry_preserves_identical_assets_and_only_uploads_missing_file(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp)
            self.packages(output)
            existing = {'assets': [{'name': path.name, 'digest': 'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()}
                                   for path in output.iterdir()]}
            with patch.object(release.subprocess, 'check_output', return_value=json.dumps(existing)), \
                 patch.object(release.subprocess, 'run') as upload:
                release.publish('v' + release.version(), 'owner/repo', output)
                upload.assert_called_once()
                self.assertIn('SHA256SUMS.txt', str(upload.call_args.args[0]))
                self.assertNotIn('--clobber', upload.call_args.args[0])

    def test_workflow_manifest_and_builder_agree_on_platforms(self):
        import re
        root = Path(__file__).parent.parent
        manifest = json.loads((root / 'repository.json').read_text())
        advertised = manifest['packages'][0]['releases'][0]['platforms']
        workflow = (root / '.github/workflows/release.yml').read_text()
        matrix = re.findall(r'- platform: ([a-z0-9-]+)', workflow)
        self.assertEqual(set(advertised), set(release.TARGETS))
        self.assertEqual(set(matrix), set(release.TARGETS))
