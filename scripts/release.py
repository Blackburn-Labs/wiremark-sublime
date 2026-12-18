#!/usr/bin/env python3
"""Build, verify, and publish self-contained platform packages for Wiremark."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import quote
from urllib.request import urlopen
import zipfile

ROOT = Path(__file__).resolve().parent.parent
TARGETS = {
    'osx-arm64': ('darwin', 'arm64'),
    'osx-x64': ('darwin', 'x64'),
    'windows-x64': ('win32', 'x64'),
    'linux-x64': ('linux', 'x64'),
}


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


def fetch_runtime(target, destination):
    node_version = (ROOT / '.node-version').read_text().strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+', node_version):
        raise ValueError('.node-version must pin an exact Node release.')
    node_os, arch = TARGETS[target]
    suffix = 'zip' if node_os == 'win32' else 'tar.gz'
    stem = 'node-v{}-{}-{}'.format(node_version, 'win' if node_os == 'win32' else node_os, arch)
    filename = stem + '.' + suffix
    base = 'https://nodejs.org/dist/v{}/'.format(node_version)
    with urlopen(base + 'SHASUMS256.txt', timeout=30) as response:
        sums = dict((name.lstrip('*'), sha) for sha, name in
                    (line.split(None, 1) for line in response.read().decode().splitlines()))
    with urlopen(base + filename, timeout=60) as response:
        data = response.read(120_000_001)
    if len(data) > 120_000_000 or digest(data) != sums.get(filename):
        raise ValueError('Official Node archive failed SHA-256 verification.')
    destination.mkdir(parents=True, exist_ok=True)
    executable = 'node.exe' if node_os == 'win32' else 'node'
    members = {stem + ('/node.exe' if node_os == 'win32' else '/bin/node'): executable,
               stem + '/LICENSE': 'LICENSE'}
    if suffix == 'zip':
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for member, name in members.items():
                (destination / name).write_bytes(archive.read(member))
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
            for member, name in members.items():
                # Extract only exact regular-file paths, never arbitrary members.
                entry = archive.getmember(member)
                if not entry.isfile():
                    raise ValueError('Unexpected archive member: ' + member)
                (destination / name).write_bytes(archive.extractfile(entry).read())
    (destination / executable).chmod(0o755)
    print('Verified Node {} for {} -> {}'.format(node_version, target, destination))


def build(target, runtime, output):
    version()
    executable = runtime / ('node.exe' if target.startswith('windows') else 'node')
    actual = json.loads(subprocess.check_output(
        [str(executable.resolve()), '-p', 'JSON.stringify([process.platform,process.arch,process.versions.node])'],
        text=True))
    if tuple(actual[:2]) != TARGETS[target]:
        raise ValueError('Runtime architecture does not match ' + target)
    if actual[2] != (ROOT / '.node-version').read_text().strip():
        raise ValueError('Runtime version differs from .node-version.')
    if not (runtime / 'LICENSE').is_file():
        raise ValueError('The official runtime LICENSE is required.')
    if not (ROOT / 'renderer/node_modules/@wiremark/core').is_dir():
        raise ValueError('Run npm ci --prefix renderer before packaging.')
    output.mkdir(parents=True, exist_ok=True)
    archive_path = output / ('Wiremark-' + target + '.sublime-package')
    with tempfile.TemporaryDirectory(prefix='wiremark-package-') as temp:
        stage = Path(temp)
        for name in ['wiremark.py', '.python-version', '.no-sublime-package', '.node-version',
                     'VERSION', 'README.md', 'LICENSE', 'THIRD-PARTY-NOTICES.md']:
            shutil.copy2(ROOT / name, stage / name)
        for pattern in ['*.sublime-syntax', '*.sublime-settings', '*.sublime-menu', '*.sublime-commands']:
            for path in ROOT.glob(pattern):
                shutil.copy2(path, stage / path.name)
        for name in ['lib', 'assets', 'examples']:
            shutil.copytree(ROOT / name, stage / name,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        (stage / 'renderer').mkdir()
        for name in ['render.mjs', 'core-version.mjs', 'package.json']:
            shutil.copy2(ROOT / 'renderer' / name, stage / 'renderer' / name)
        for name in ['fonts', 'node_modules']:
            shutil.copytree(ROOT / 'renderer' / name, stage / 'renderer' / name,
                            ignore=shutil.ignore_patterns('__pycache__', '.cache', '.bin', '.package-lock.json'))
        shutil.copytree(runtime, stage / 'runtime')
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in sorted(stage.rglob('*')):
                if not path.is_file():
                    continue
                relative = path.relative_to(stage).as_posix()
                info = zipfile.ZipInfo(relative, (2020, 1, 1, 0, 0, 0))
                info.create_system = 3
                mode = 0o755 if relative in ('runtime/node', 'runtime/node.exe') else 0o644
                info.external_attr = (0o100000 | mode) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    print('Built {} ({:.1f} MB)'.format(archive_path, archive_path.stat().st_size / 1_000_000))
    return archive_path


def smoke(archive_path):
    with tempfile.TemporaryDirectory(prefix='wiremark-install-') as temp:
        package = Path(temp) / 'Wiremark'
        package.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            # This is our just-built archive; assert its entries before extraction.
            for entry in archive.namelist():
                if entry.startswith('/') or '..' in Path(entry).parts:
                    raise ValueError('Invalid package path: ' + entry)
            archive.extractall(package)
        for required in ['.no-sublime-package', 'runtime/LICENSE', 'lib/metadata.json']:
            if not (package / required).is_file():
                raise ValueError('Incomplete package: ' + required)
        node = package / 'runtime' / ('node.exe' if os.name == 'nt' else 'node')
        node.chmod(0o755)
        env = dict(os.environ, PATH=str(package / 'no-global-tools'))
        # A clean extraction, no checkout node_modules and no node on PATH.
        for filename in ['sign-in.wiremark', 'tables-and-forms.wiremark']:
            source = (package / 'examples' / filename).read_text(encoding='utf-8')
            for theme in ['light', 'dark']:
                child = subprocess.run([str(node), str(package / 'renderer/render.mjs')],
                                       input=json.dumps({'source': source, 'theme': theme}).encode(),
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       cwd=temp, env=env, timeout=30, check=True)
                if not child.stdout:
                    raise ValueError('Packaged renderer returned no JSON: ' + child.stderr.decode(errors='replace'))
                result = json.loads(child.stdout)
                if not result.get('ok') or not result.get('png') or result.get('diagnostics'):
                    raise ValueError('Packaged renderer smoke failed: ' + filename)
        print('Clean-install smoke passed with bundled runtime and an empty tool PATH.')


def publish(tag, repository, output):
    check_tag(tag)
    expected = {'Wiremark-' + target + '.sublime-package' for target in TARGETS}
    packages = {path.name: path for path in output.glob('*.sublime-package')}
    if set(packages) != expected:
        raise ValueError('All four platform packages must exist before publishing.')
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
    fetch = sub.add_parser('fetch-runtime')
    fetch.add_argument('--platform', choices=TARGETS, required=True)
    fetch.add_argument('--destination', type=Path, default=ROOT / 'build/runtime')
    package = sub.add_parser('build')
    package.add_argument('--platform', choices=TARGETS, required=True)
    package.add_argument('--runtime', type=Path, default=ROOT / 'build/runtime')
    package.add_argument('--output', type=Path, default=ROOT / 'dist')
    test = sub.add_parser('smoke')
    test.add_argument('archive', type=Path)
    check = sub.add_parser('check')
    check.add_argument('--tag', default=os.environ.get('RELEASE_TAG', ''))
    upload = sub.add_parser('publish')
    upload.add_argument('--tag', required=True)
    upload.add_argument('--repository', required=True)
    upload.add_argument('--output', type=Path, default=ROOT / 'dist')
    args = parser.parse_args()
    if args.command == 'fetch-runtime':
        fetch_runtime(args.platform, args.destination)
    elif args.command == 'build':
        build(args.platform, args.runtime, args.output)
    elif args.command == 'smoke':
        smoke(args.archive)
    elif args.command == 'check':
        print('Release version verified:', check_tag(args.tag))
    elif args.command == 'publish':
        publish(args.tag, args.repository, args.output)


if __name__ == '__main__':
    main()
