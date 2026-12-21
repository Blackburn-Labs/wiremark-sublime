#!/usr/bin/env python3
"""Build, verify, and publish the single cross-platform Wiremark package."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote
import zipfile

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = 'Wiremark.sublime-package'
MACHO_MAGIC = {b'\xfe\xed\xfa\xce', b'\xfe\xed\xfa\xcf', b'\xce\xfa\xed\xfe',
               b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe'}


def version():
    value = (ROOT / 'VERSION').read_text().strip()
    if not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', value):
        raise ValueError('VERSION must contain a stable semantic version, such as 0.1.0.')
    return value


def check_tag(tag):
    expected = 'v' + version()
    if tag and tag != expected:
        raise ValueError('Release tag {} does not match VERSION ({}).'.format(tag, expected))
    return expected


def digest(data):
    return hashlib.sha256(data).hexdigest()


def native_binary(name, data):
    """Return why a packaged file is compiled native code, or None."""
    if name.endswith(('.node', '.exe', '.dll', '.so', '.dylib')) or '.so.' in name:
        return 'native extension'
    if data[:4] == b'\x7fELF' or data[:4] in MACHO_MAGIC or data[:2] == b'MZ':
        return 'executable header'
    return None


def build(output):
    version()
    if not (ROOT / 'renderer/node_modules/@wiremark/core').is_dir():
        raise ValueError('Run npm ci --prefix renderer before packaging.')
    if not (ROOT / 'renderer/node_modules/@resvg/resvg-wasm/index_bg.wasm').is_file():
        raise ValueError('The resvg WASM renderer is missing; run npm ci --prefix renderer.')
    output.mkdir(parents=True, exist_ok=True)
    archive_path = output / PACKAGE
    with tempfile.TemporaryDirectory(prefix='wiremark-package-') as temp:
        stage = Path(temp)
        for name in ['wiremark.py', '.python-version', '.no-sublime-package', 'messages.json',
                     'VERSION', 'README.md', 'LICENSE', 'THIRD-PARTY-NOTICES.md']:
            shutil.copy2(ROOT / name, stage / name)
        for pattern in ['*.sublime-syntax', '*.sublime-settings', '*.sublime-menu', '*.sublime-commands']:
            for path in ROOT.glob(pattern):
                shutil.copy2(path, stage / path.name)
        for name in ['lib', 'assets', 'examples', 'messages']:
            shutil.copytree(ROOT / name, stage / name,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        (stage / 'renderer').mkdir()
        for name in ['render.mjs', 'core-version.mjs', 'package.json']:
            shutil.copy2(ROOT / 'renderer' / name, stage / 'renderer' / name)
        for name in ['fonts', 'licenses', 'node_modules']:
            shutil.copytree(ROOT / 'renderer' / name, stage / 'renderer' / name,
                            ignore=shutil.ignore_patterns('__pycache__', '.cache', '.bin', '.package-lock.json'))
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(stage.rglob('*')):
                if not path.is_file():
                    continue
                relative = path.relative_to(stage).as_posix()
                data = path.read_bytes()
                reason = native_binary(relative, data)
                if reason:
                    # Package Control review: ship no opaque compiled binaries.
                    raise ValueError('Refusing to package {} ({}).'.format(relative, reason))
                info = zipfile.ZipInfo(relative, (2020, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (0o100000 | 0o644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    print('Built {} ({:.1f} MB)'.format(archive_path, archive_path.stat().st_size / 1_000_000))
    return archive_path


def smoke(archive_path, node=None):
    node = node or shutil.which('node')
    if not node:
        raise ValueError('The smoke test needs Node.js 18+ on PATH.')
    with tempfile.TemporaryDirectory(prefix='wiremark-install-') as temp:
        package = Path(temp) / 'Wiremark'
        package.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            # This is our just-built archive; assert its entries before extraction.
            for entry in archive.namelist():
                if entry.startswith('/') or '..' in Path(entry).parts:
                    raise ValueError('Invalid package path: ' + entry)
                reason = native_binary(entry, archive.read(entry))
                if reason:
                    raise ValueError('Package contains {} ({}).'.format(entry, reason))
            archive.extractall(package)
        for required in ['.no-sublime-package', 'messages.json', 'lib/metadata.json',
                         'renderer/node_modules/@resvg/resvg-wasm/index_bg.wasm']:
            if not (package / required).is_file():
                raise ValueError('Incomplete package: ' + required)
        if (package / 'runtime').exists():
            raise ValueError('Package must not bundle a Node runtime.')
        messages = json.loads((package / 'messages.json').read_text(encoding='utf-8'))
        for name in messages.values():
            if not (package / name).is_file():
                raise ValueError('messages.json refers to a missing file: ' + name)
        # A clean extraction run by the user's Node, outside this checkout.
        env = dict(os.environ, PATH=str(Path(node).resolve().parent))
        for filename in ['sign-in.wiremark', 'tables-and-forms.wiremark']:
            source = (package / 'examples' / filename).read_text(encoding='utf-8')
            for theme in ['light', 'dark']:
                child = subprocess.run([node, str(package / 'renderer/render.mjs')],
                                       input=json.dumps({'source': source, 'theme': theme}).encode(),
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       cwd=temp, env=env, timeout=30, check=True)
                if not child.stdout:
                    raise ValueError('Packaged renderer returned no JSON: ' + child.stderr.decode(errors='replace'))
                result = json.loads(child.stdout)
                if not result.get('ok') or not result.get('png') or result.get('diagnostics'):
                    raise ValueError('Packaged renderer smoke failed: ' + filename)
        print('Clean-install smoke passed with the system Node.js and no native binaries.')


def publish(tag, repository, output):
    check_tag(tag)
    packages = {path.name: path for path in output.glob('*.sublime-package')}
    if set(packages) != {PACKAGE}:
        raise ValueError('Exactly one {} must exist before publishing.'.format(PACKAGE))
    sums = ''.join('{}  {}\n'.format(digest(packages[name].read_bytes()), name) for name in sorted(packages))
    manifest = output / 'SHA256SUMS.txt'
    manifest.write_text(sums, encoding='ascii')
    release = json.loads(subprocess.check_output(
        ['gh', 'api', 'repos/{}/releases/tags/{}'.format(repository, quote(tag, safe=''))], text=True))
    existing = {asset['name']: asset for asset in release['assets']}
    paths = [packages[name] for name in sorted(packages)] + [manifest]
    # Validate every collision before uploading anything. Never overwrite a release.
    missing = []
    for path in paths:
        old = existing.get(path.name)
        if old is None:
            missing.append(path)
        elif old.get('digest') != 'sha256:' + digest(path.read_bytes()):
            raise ValueError('Existing asset differs; refusing to overwrite ' + path.name)
    for path in missing:
        subprocess.run(['gh', 'release', 'upload', tag, str(path), '--repo', repository], check=True)
    print('Release assets uploaded; identical existing assets were preserved.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    package = sub.add_parser('build')
    package.add_argument('--output', type=Path, default=ROOT / 'dist')
    test = sub.add_parser('smoke')
    test.add_argument('archive', type=Path)
    test.add_argument('--node', help='Node.js 18+ executable (default: node on PATH)')
    check = sub.add_parser('check')
    check.add_argument('--tag', default=os.environ.get('RELEASE_TAG', ''))
    upload = sub.add_parser('publish')
    upload.add_argument('--tag', required=True)
    upload.add_argument('--repository', required=True)
    upload.add_argument('--output', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    if args.command == 'build':
        build(args.output)
    elif args.command == 'smoke':
        smoke(args.archive, args.node)
    elif args.command == 'check':
        print('Release version verified:', check_tag(args.tag))
    elif args.command == 'publish':
        publish(args.tag, args.repository, args.output)


if __name__ == '__main__':
    main()
