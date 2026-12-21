# Third-party components

Wiremark does not include Node.js or any compiled native binary. Previews run on
the Node.js 18+ that the user installs.

The renderer includes `@wiremark/core` and its npm dependencies. Their manifests,
source files, and license notices ship in `renderer/node_modules`.

`@resvg/resvg-wasm` uses the Mozilla Public License 2.0. Its package includes the
unmodified WebAssembly build `renderer/node_modules/@resvg/resvg-wasm/index_bg.wasm`.
The npm package does not include a license file, so the license text ships in
`renderer/licenses/resvg-MPL-2.0.txt`. Corresponding source for the unmodified
2.6.2 release is available at:
https://github.com/yisibl/resvg-js/tree/v2.6.2

Bundled Comic Neue and Noto Sans Symbols 2 fonts use the SIL Open Font License.
Their notices are included in `renderer/fonts`.
