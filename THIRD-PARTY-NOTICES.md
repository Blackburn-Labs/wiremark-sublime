# Third-party components

Wiremark does not include Node.js or any compiled native binary. Previews run on
the Node.js 18+ that the user installs.

The renderer, `renderer/dist/render.mjs`, bundles `@wiremark/core` and its npm
dependencies (roughjs, hachure-fill, path-data-parser, points-on-curve and
points-on-path, all MIT) into one unminified file, built by `renderer/build.mjs`.
Their license notices are collected in `renderer/dist/LICENSES.txt`, and the
exact versions are pinned in `renderer/package.json` and its lockfile.

`@resvg/resvg-wasm` uses the Mozilla Public License 2.0. `renderer/dist/resvg.wasm`
is an unmodified copy of the package's WebAssembly build, `index_bg.wasm`, and its
JavaScript loader is included in the bundle. The npm package does not include a
license file, so the license text ships in `renderer/licenses/resvg-MPL-2.0.txt`.
Corresponding source for the unmodified 2.6.2 release is available at:
https://github.com/yisibl/resvg-js/tree/v2.6.2

Bundled Comic Neue and Noto Sans Symbols 2 fonts use the SIL Open Font License.
Their notices are included in `renderer/fonts`.
