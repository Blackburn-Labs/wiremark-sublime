import { existsSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';

// Core does not export package.json. Resolve its public entry, then locate the
// owning manifest so metadata reports the installed engine, including ranges.
function installedCoreVersion() {
  let directory = dirname(createRequire(import.meta.url).resolve('@wiremark/core'));
  while (true) {
    const manifest = join(directory, 'package.json');
    if (existsSync(manifest)) {
      const pkg = JSON.parse(readFileSync(manifest, 'utf8'));
      if (pkg.name === '@wiremark/core') return pkg.version;
    }
    const parent = dirname(directory);
    if (parent === directory) throw new Error('Unable to locate the installed @wiremark/core manifest.');
    directory = parent;
  }
}

export const CORE_VERSION = installedCoreVersion();
