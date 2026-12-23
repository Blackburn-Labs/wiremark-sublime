#!/usr/bin/env python3
"""Link this checkout into Sublime's Packages directory without replacing files."""
import argparse
import os
from pathlib import Path
import sys


def default_packages():
    if sys.platform == 'darwin':
        return Path.home() / 'Library/Application Support/Sublime Text/Packages'
    if sys.platform == 'win32':
        return Path(os.environ['APPDATA']) / 'Sublime Text/Packages'
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'sublime-text/Packages'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packages-dir', type=Path, default=default_packages())
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    target = args.packages_dir / 'Wiremark'
    if not (root / 'renderer/dist/render.mjs').exists():
        parser.error('renderer/dist/render.mjs is missing; run npm ci --prefix renderer and npm run build --prefix renderer.')
    if target.is_symlink() and target.resolve() == root:
        print('Already installed: {}'.format(target))
        return
    if target.exists() or target.is_symlink():
        parser.error('{} already exists; it has not been changed.'.format(target))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.symlink_to(root, target_is_directory=True)
    print('Installed: {} -> {}'.format(target, root))
    print('In Sublime: Command Palette > Wiremark: Open Sign-in Example')
    print('Then: Wiremark: Open Preview Beside Source')


if __name__ == '__main__':
    main()
