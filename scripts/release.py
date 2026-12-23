#!/usr/bin/env python3
"""Check and smoke-test what Package Control installs: GitHub's zip of a version tag.

Package Control downloads the repository at a tag, honoring the export-ignore
rules in .gitattributes. `archive` builds the same zip from the working tree with
`git archive`, and `smoke` checks its contents and renders with the system Node.js.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = 'Wiremark.zip'
MACHO_MAGIC = {b'\xfe\xed\xfa\xce', b'\xfe\xed\xfa\xcf', b'\xce\xfa\xed\xfe',
               b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe'}
REQUIRED = ['.no-sublime-package', '.python-version', 'wiremark.py', 'messages.json', 'lib/metadata.json',
            'renderer/dist/render.mjs', 'renderer/dist/resvg.wasm', 'renderer/dist/LICENSES.txt',
            'renderer/licenses/resvg-MPL-2.0.txt', 'renderer/fonts/OFL.txt', 'THIRD-PARTY-NOTICES.md']
# Development files that .gitattributes keeps out of the tag zip.
EXCLUDED = ['tests/', 'scripts/', '.github/', 'renderer/node_modules/', 'renderer/test/',
            'renderer/render.mjs', 'renderer/build.mjs', 'renderer/package-lock.json',
            'RELEASING.md', 'REVIEW-RESPONSE.md', '.gitattributes', '.gitignore']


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


def native_binary(name, data):
    """Return why a packaged file is compiled native code, or None."""
    if name.endswith(('.node', '.exe', '.dll', '.so', '.dylib')) or '.so.' in name:
        return 'native extension'
    if data[:4] == b'\x7fELF' or data[:4] in MACHO_MAGIC or data[:2] == b'MZ':
        return 'executable header'
    return None


def crashed(returncode):
    """True when the process died from a signal or a Windows exception (see lib/plugin.py)."""
    return returncode >= 0xC0000000 if os.name == 'nt' else returncode < 0


def git(*args, env=None):
    return subprocess.run(['git', *args], cwd=str(ROOT), check=True, stdout=subprocess.PIPE,
                          env=env).stdout.decode().strip()


def archive(output):
    """Zip the working tree as GitHub would zip a tag of it, without committing."""
    output.mkdir(parents=True, exist_ok=True)
    path = output / ARCHIVE
    with tempfile.TemporaryDirectory(prefix='wiremark-index-') as temp:
        # A throwaway index snapshots tracked and new, non-ignored files.
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(temp) / 'index'))
        git('add', '--all', '.', env=env)
        tree = git('write-tree', env=env)
    if tree != git('rev-parse', 'HEAD^{tree}'):
        print('Note: the archive includes changes that are not committed. CI checks the commit itself.')
    git('archive', '--format=zip', '--prefix=Wiremark/', '--output', str(path), tree)
    print('Archived {} ({:.1f} MB)'.format(path, path.stat().st_size / 1_000_000))
    return path


def smoke(archive_path, node=None):
    node = node or shutil.which('node')
    if not node:
        raise ValueError('The smoke test needs Node.js 18+ on PATH.')
    with tempfile.TemporaryDirectory(prefix='wiremark-install-') as temp:
        with zipfile.ZipFile(archive_path) as zipped:
            # Package Control installs the single top-level folder's contents.
            roots = {entry.split('/', 1)[0] for entry in zipped.namelist()}
            if len(roots) != 1:
                raise ValueError('Archive must have one top-level folder, not {}.'.format(sorted(roots)))
            root = roots.pop()
            names = []
            for entry in zipped.namelist():
                if entry.startswith('/') or '..' in Path(entry).parts:
                    raise ValueError('Invalid package path: ' + entry)
                name = entry[len(root) + 1:]
                if not name or entry.endswith('/'):
                    continue
                names.append(name)
                reason = native_binary(name, zipped.read(entry))
                if reason:
                    # Package Control review: ship no opaque compiled binaries.
                    raise ValueError('Package contains {} ({}).'.format(name, reason))
            zipped.extractall(temp)
        package = Path(temp) / root
        for required in REQUIRED:
            if required not in names:
                raise ValueError('Incomplete package: ' + required)
        for excluded in EXCLUDED:
            if excluded in names or (excluded.endswith('/') and any(n.startswith(excluded) for n in names)):
                raise ValueError('Package must not include ' + excluded)
        messages = json.loads((package / 'messages.json').read_text(encoding='utf-8'))
        for name in messages.values():
            if name not in names:
                raise ValueError('messages.json refers to a missing file: ' + name)
        # A clean extraction run by the user's Node, outside this checkout, with
        # and without the --no-liftoff crash retry flag that lib/plugin.py uses.
        env = dict(os.environ, PATH=str(Path(node).resolve().parent))
        for flags in ([], ['--no-liftoff']):
            for filename in ['sign-in.wiremark', 'tables-and-forms.wiremark']:
                source = (package / 'examples' / filename).read_text(encoding='utf-8')
                for theme in ['light', 'dark']:
                    run = lambda extra: subprocess.run(
                        [node, *extra, str(package / 'renderer/dist/render.mjs')],
                        input=json.dumps({'source': source, 'theme': theme}).encode(),
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        cwd=str(package / 'renderer'), env=env, timeout=30)
                    child = run(flags)
                    if not child.stdout and not flags and crashed(child.returncode):
                        # As lib/plugin.py does: early Node 18 releases can crash in
                        # V8's baseline WebAssembly compiler.
                        print('Renderer crashed (exit code {}); retrying with --no-liftoff.'.format(child.returncode))
                        child = run(['--no-liftoff'])
                    if not child.stdout:
                        raise ValueError('Packaged renderer returned no JSON (exit code {}): {}'.format(
                            child.returncode, child.stderr.decode(errors='replace')))
                    result = json.loads(child.stdout)
                    if child.returncode or not result.get('ok') or not result.get('png') or result.get('diagnostics'):
                        raise ValueError('Packaged renderer smoke failed: {} {}'.format(filename, ' '.join(flags)))
    print('Tag zip smoke passed: complete, no native binaries, renders with the system Node.js.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    check = sub.add_parser('check', help='Check that a release tag matches VERSION.')
    check.add_argument('--tag', default=os.environ.get('RELEASE_TAG', ''))
    zipped = sub.add_parser('archive', help='Build the tag zip from the working tree.')
    zipped.add_argument('--output', type=Path, default=ROOT / 'dist')
    test = sub.add_parser('smoke', help='Check and render a tag zip.')
    test.add_argument('archive', type=Path)
    test.add_argument('--node', help='Node.js 18+ executable (default: node on PATH)')
    args = parser.parse_args()
    if args.command == 'check':
        print('Release version verified:', check_tag(args.tag))
    elif args.command == 'archive':
        archive(args.output)
    elif args.command == 'smoke':
        smoke(args.archive, args.node)


if __name__ == '__main__':
    main()
