import { createRequire } from 'node:module';
export { CORE_VERSION } from './core-version.mjs';

// Where the renderer finds the resvg engine and fonts when it runs from source,
// with renderer/node_modules installed. build.mjs swaps this module for one
// that points at the files committed next to dist/render.mjs.
export const RESVG_WASM = createRequire(import.meta.url).resolve('@resvg/resvg-wasm/index_bg.wasm');
export const FONTS = new URL('./fonts/', import.meta.url);
