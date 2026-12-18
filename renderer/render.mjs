import { existsSync, readFileSync, realpathSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { render } from '@wiremark/core';
import { Resvg } from '@resvg/resvg-js';
import { CORE_VERSION } from './core-version.mjs';

const MAX_SOURCE_BYTES = 100_000;
const FONT_ADJUST = 1.1; // Core 0.3.0's CSS @font-face size-adjust; resvg does not apply it.
const fonts = ['ComicNeue-Regular.ttf', 'ComicNeue-Bold.ttf', 'NotoSansSymbols2-Regular.ttf']
  .map(name => fileURLToPath(new URL('./fonts/' + name, import.meta.url)));

export function renderPreview({ source, width = 700, theme = 'light', zoom = 1 }) {
  if (typeof source !== 'string' || Buffer.byteLength(source, 'utf8') > MAX_SOURCE_BYTES) {
    throw new Error('Each diagram must be at most 100,000 UTF-8 bytes.');
  }
  const result = render(source, { embedFont: false, theme });
  // Load the same sketch font explicitly: resvg cannot use Core's embedded WOFF
  // @font-face, and its CSS engine does not implement size-adjust.
  const svg = result.svg.replaceAll('wiremark-sketch', 'Comic Neue')
    .replace(/font-size="([\d.]+)"/g, (_, size) => `font-size="${Number(size) * FONT_ADJUST}"`);
  const natural = new Resvg(svg, { font: { fontFiles: fonts, loadSystemFonts: false, defaultFontFamily: 'Comic Neue' } });
  if (!(natural.width > 0 && natural.height > 0)) throw new Error('Diagram has no visible frames.');
  const displayWidth = Math.min(natural.width, Math.max(1, Number(width) || 700), 2200) * Math.min(3, Math.max(0.25, Number(zoom) || 1));
  const ratio = natural.height / natural.width;
  const outputWidth = Math.max(1, Math.floor(Math.min(displayWidth * 2, 4096, 8192 / ratio, Math.sqrt(16_000_000 / ratio))));
  const rendered = new Resvg(svg, {
    background: theme === 'dark' ? '#1f2329' : '#ffffff',
    fitTo: { mode: 'width', value: outputWidth },
    font: { fontFiles: fonts, loadSystemFonts: false, defaultFontFamily: 'Comic Neue' },
  }).render();
  return { png: rendered.asPng().toString('base64'),
    width: Math.max(1, Math.round(outputWidth / 2)), height: Math.max(1, Math.round(rendered.height / 2)),
    diagnostics: result.diagnostics, coreVersion: CORE_VERSION };
}

if (process.argv[1] && existsSync(process.argv[1])
    && realpathSync(process.argv[1]) === realpathSync(fileURLToPath(import.meta.url))) {
  try {
    const input = readFileSync(0);
    if (input.length > 450_000) throw new Error('Render request is too large.');
    process.stdout.write(JSON.stringify({ ok: true, ...renderPreview(JSON.parse(input)) }));
  } catch (error) {
    process.stdout.write(JSON.stringify({ ok: false, error: error.message,
      diagnostics: [{ severity: 'error',
        message: error.loc?.line ? error.message.replace(/ \(line \d+\)$/, '') : error.message,
        ...(error.loc ? { loc: error.loc } : {}) }] }));
    process.exitCode = 1;
  }
}
