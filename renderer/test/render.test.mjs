import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, symlinkSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { renderPreview } from '../render.mjs';

const example = name => readFileSync(new URL(`../../examples/${name}`, import.meta.url), 'utf8');
function pngDimensions(result) {
  const png = Buffer.from(result.png, 'base64');
  assert.deepEqual([...png.subarray(0, 8)], [137, 80, 78, 71, 13, 10, 26, 10]);
  return [png.readUInt32BE(16), png.readUInt32BE(20)];
}

test('real published Core renders branching sign-in flow at double display resolution', () => {
  const result = renderPreview({ source: example('sign-in.wiremark'), width: 650 });
  assert.equal(result.coreVersion, '0.3.0');
  assert.deepEqual(result.diagnostics, []);
  assert.equal(pngDimensions(result)[0], result.width * 2);
  assert.ok(result.height > 200);
});

test('nested table cells render with the released engine', () => {
  const result = renderPreview({ source: example('tables-and-forms.wiremark') });
  assert.deepEqual(result.diagnostics, []);
  assert.ok(pngDimensions(result)[0] > 0);
});

test('small diagrams stay at their natural size and zoom changes resolution', () => {
  const source = 'Wireframe w=300 h=200\n  Typography "Hello"';
  const normal = renderPreview({ source, width: 800 });
  const zoom = renderPreview({ source, width: 800, zoom: 2 });
  assert.equal(normal.width, 300);
  assert.equal(zoom.width, 600);
});

test('font rendering is deterministic and dark theme differs', () => {
  const source = 'Wireframe mobile\n  Typography h4 "Caf\u00e9"';
  const a = renderPreview({ source });
  assert.equal(renderPreview({ source }).png, a.png);
  assert.notEqual(renderPreview({ source, theme: 'dark' }).png, a.png);
});

test('leaf warnings retain real source locations', () => {
  const result = renderPreview({ source: 'Wireframe mobile\n  Button "Go"\n    Typography "Hidden"' });
  assert.equal(result.diagnostics.length, 1);
  assert.equal(result.diagnostics[0].loc.line, 2);
  assert.doesNotMatch(result.diagnostics[0].message, /\(line 2\)$/);
});

test('invalid source produces structured errors over the actual subprocess protocol', () => {
  const child = spawnSync(process.execPath, [fileURLToPath(new URL('../render.mjs', import.meta.url))], {
    input: JSON.stringify({ source: 'Wireframe mobile\n  NotAComponent' }), encoding: 'utf8',
  });
  const result = JSON.parse(child.stdout);
  assert.equal(child.status, 1);
  assert.equal(result.ok, false);
  assert.equal(result.diagnostics[0].loc.line, 2);
  assert.doesNotMatch(result.diagnostics[0].message, /\(line 2\)$/);
  assert.match(result.error, /NotAComponent/);
});

test('oversized source is rejected before layout', () => {
  assert.throws(() => renderPreview({ source: 'x'.repeat(100001) }), /100,000/);
});

test('extreme wide and tall flows stay within the PNG allocation limits', () => {
  for (const direction of ['TD', 'LR']) {
    const frames = Array.from({ length: 18 }, (_, i) => `Wireframe #f${i} w=220 h=160 padding=1\n  Typography h5 "Screen ${i}"\n  Button "Next" to=#f${(i + 1) % 18},#f${(i + 7) % 18}`).join('\n\n');
    const result = renderPreview({ source: `Flow ${direction}\n${frames}`, width: 2000, zoom: 3 });
    const [w, h] = pngDimensions(result);
    assert.ok(w <= 4096 && h <= 8192 && w * h <= 16000000);
  }
});


test('renderer and generated metadata report the installed Core version', () => {
  const installed = JSON.parse(readFileSync(new URL('../node_modules/@wiremark/core/package.json', import.meta.url), 'utf8')).version;
  const metadata = JSON.parse(readFileSync(new URL('../../lib/metadata.json', import.meta.url), 'utf8'));
  assert.equal(metadata.version, installed);
  assert.equal(renderPreview({ source: 'Wireframe mobile' }).coreVersion, installed);
});


test('fit respects preview groups narrower than 200 pixels', () => {
  const result = renderPreview({ source: 'Wireframe mobile', width: 90 });
  assert.ok(result.width > 0 && result.width <= 90);
});


test('subprocess entry works when launched through a symlinked directory', { skip: process.platform === 'win32' }, () => {
  const temp = mkdtempSync(join(tmpdir(), 'wiremark-alias-'));
  try {
    const alias = join(temp, 'renderer alias');
    symlinkSync(fileURLToPath(new URL('..', import.meta.url)), alias, 'dir');
    const result = spawnSync(process.execPath, [join(alias, 'render.mjs')], {
      input: JSON.stringify({ source: 'Wireframe mobile' }), encoding: 'utf8',
    });
    assert.equal(result.status, 0, result.stderr);
    assert.equal(JSON.parse(result.stdout).ok, true);
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});

test('committed dist/render.mjs renders exactly like the source renderer', () => {
  const request = { source: example('sign-in.wiremark'), width: 650, theme: 'dark' };
  const child = spawnSync(process.execPath, [fileURLToPath(new URL('../dist/render.mjs', import.meta.url))], {
    input: JSON.stringify(request), encoding: 'utf8', maxBuffer: 64 * 1024 * 1024,
  });
  assert.equal(child.status, 0, child.stderr);
  const bundled = JSON.parse(child.stdout);
  const source = renderPreview(request);
  assert.equal(bundled.coreVersion, source.coreVersion);
  assert.equal(bundled.png, source.png);
});
