# Third-party components

Release packages include an unmodified official Node.js runtime. Its license and
third-party notices are included in `runtime/LICENSE`. Node.js source is available
at https://github.com/nodejs/node at the version in `.node-version`.

The renderer includes `@wiremark/core` and its npm dependencies. Their manifests,
source files, and license notices ship in `renderer/node_modules`.

`@resvg/resvg-js` and its native binding use the Mozilla Public License 2.0. The
license ships in `renderer/node_modules/@resvg/resvg-js/LICENSE`. Corresponding
source for the unmodified 2.6.2 renderer is available at:
https://github.com/yisibl/resvg-js/tree/v2.6.2

Bundled Comic Neue and Noto Sans Symbols 2 fonts use the SIL Open Font License.
Their notices are included in `renderer/fonts`.
