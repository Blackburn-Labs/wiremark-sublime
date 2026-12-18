import { writeFileSync } from 'node:fs';
import { REGISTRY, getComponent } from '@wiremark/core';
import { CORE_VERSION as version } from './core-version.mjs';
const components = Object.fromEntries(Object.keys(REGISTRY).map(name => {
  const def = getComponent(name);
  return [name, { container: Boolean(def.layoutSpec), notes: def.notes || '',
    props: def.props, aliases: def.aliases, keyless: def.keyless || [] }];
}));
writeFileSync(new URL('../lib/metadata.json', import.meta.url), JSON.stringify({ version, components }, null, 2).replace(/[\u0080-\uffff]/g, char => '\\u' + char.charCodeAt(0).toString(16).padStart(4, '0')) + '\n');
