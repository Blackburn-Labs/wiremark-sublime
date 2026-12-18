# Wiremark for Sublime Text

Wiremark support for Sublime Text 4: syntax highlighting,
registry-based autocomplete, and a live PNG preview beside your source.

## Installation

Requires Sublime Text 4 (build 4088 or newer) and
[Package Control](https://packagecontrol.io/installation).

1. Open the Command Palette: **Cmd+Shift+P** on macOS or **Ctrl+Shift+P** on
   Windows/Linux.
2. Choose **Package Control: Install Package**.
3. Search for **Wiremark** and install it.
4. Open a `.wiremark` file and run **Wiremark: Open Preview Beside Source** from
   the Command Palette, or choose **Tools > Wiremark > Preview Beside Source**.

The package includes its renderer and runtime. No separate Node.js, npm, Python,
or SVG converter installation is needed. Package Control handles updates.

Supported platforms: macOS 13.5+ on Apple Silicon or Intel, Windows 10+ on x64,
and Linux x64 with glibc 2.28+ and kernel 4.18+ (for example Ubuntu 20.04+).
Linux ARM and musl/Alpine packages are not currently supplied.

### Install directly from GitHub

You can also install through our own Package Control repository:

1. Run **Package Control: Add Repository** and enter:
   `https://raw.githubusercontent.com/Blackburn-Labs/wiremark-sublime/main/repository.json`
2. Run **Package Control: Install Package**, choose **Wiremark**, then open your
   file and start the preview as above.

This route uses the same packaged GitHub Releases and automatic updates.

## Features

- `.wiremark` highlighting for components, directives, properties, references,
  strings, numbers, filler, and comments.
- Markdown `wireframe` fences, plus `wiremark` as a host-level alias. For the
  bundled Markdown syntax, the plugin enables its inherited **Markdown (Wiremark)**
  syntax when the document contains a Wiremark block. It leaves other Markdown
  packages' custom syntaxes alone. Select **Set Syntax: Markdown (Wiremark)**
  manually if needed.
- Autocomplete from the exact Core 0.3.0 registry: components, properties and
  aliases, keyless enum values, boolean flags, enum values after `=`, and declared
  frame targets after `to=` or `href=`. Branching targets preserve previous values.
  Use Sublime's normal completion shortcut (`Ctrl+Space`) if needed.
- Live PNG preview in a neighboring editor group, using published `@wiremark/core`
  0.3.0 and local `@resvg/resvg-js`. Text uses bundled Comic Neue and a symbol
  fallback; the font licenses ship in `renderer/fonts/`.
- Independent previews for every Wiremark fence in a Markdown document. Multiple
  frames within one fence render together as a navigation flow.
- Debounced background rendering, unchanged-block caching, timeout and PNG size
  limits, and stale-result rejection while typing.
- Core errors and warnings in the preview, with source-line markers. A malformed
  diagram does not prevent other Markdown blocks from rendering.
- One large, right-aligned hamburger menu opens a native Sublime command list
  for editor links, zoom in/out, fit, refresh, settings, and close. The commands
  also remain available through the Command Palette. Preview follows the active Wiremark
  or Markdown source within its window.
- **Open in Wiremark Editor** and **Copy online share link**. These preserve
  the source as a gzip/Base64URL snapshot in the editor's URL fragment, including
  Unicode. For Markdown, the block under the cursor is selected; if the cursor is
  outside all blocks, a picker appears. This browser snapshot is independent of
  later Sublime edits.

## Samples

- `examples/sign-in.wiremark`: the branching sign-in flow, grouped return labels,
  and compact orthogonal routes from Core 0.3.0.
- `examples/tables-and-forms.wiremark`: nested text, icons, buttons, and inputs in
  table cells.
- `examples/markdown-blocks.md`: two independent diagrams, backtick and tilde
  fences, and an unrelated Python block.

To check errors, temporarily misspell a component or indent a component under a
leaf such as `Button`, then undo. To check branching completion, type
`to=#member-home,#ad` and invoke autocomplete.

## Settings

Run **Preferences: Wiremark Settings** from the Command Palette.

```json
{
  "node_path": "",
  "debounce_ms": 350,
  "render_timeout_seconds": 15,
  "preview_theme": "auto",
  "highlight_markdown": true
}
```

Leave `node_path` empty to use the bundled runtime. In a development checkout,
it falls back to automatic discovery. The macOS Homebrew locations are
also checked because GUI applications may have a different `PATH` from a shell.
`preview_theme` defaults to `auto`, following the source editor's light/dark color
scheme and updating automatically when it changes. The hamburger menu offers
**Switch Color Mode (Light)**, **Switch Color Mode (Dark)**, and
**Switch Color Mode (Default)**. The menu shows only the opposite color, plus
Default when a fixed color is selected. Default follows Sublime's appearance.
Your choice is saved in your Wiremark settings. You can also set
`preview_theme` to `light` or `dark` for a fixed appearance. A forced mode is a
user-wide preference and applies to every preview window; Default detects each
source editor's own color scheme. Use **Wiremark: Refresh Preview** after
resizing the preview group.

`Wiremark.sublime-settings` also supplies the syntax-specific indentation defaults
(two spaces, spaces instead of tabs). Per-view indentation changes are respected.

## Current scope

This is a standalone package, not a MarkdownGlance integration. The preview is a
static image: use **Open in Wiremark Editor** from its menu for the SVG editor. No MarkdownGlance
changes or submissions are included.

Markdown extraction supports top-level backtick/tilde fences indented by up to
three spaces, including an unfinished fence while typing. Fences nested in list
items or blockquotes are not supported yet. There is a 100,000 UTF-8 byte limit
per diagram and a 24-diagram limit per document. Very large diagrams are reduced
to stay within PNG allocation limits. Preview width follows the preview group's
proportions, including unequal splits. Sublime's HTML sheets expose no viewport
measurement, so when no text view is available in that group, fitting uses an
estimate based on the source viewport and the group layout; gutters and minimaps
can leave a little extra space. Custom font files and external icon files
are not loaded by this version; the default bundled sketch font is used.

Rendering is local and starts no server. The **Open in Wiremark Editor** action opens the
public editor only when invoked. The package does not install dependencies or
update itself in the background.

Automatic completion triggers are merged when a view is configured. If you
change Sublime's global `auto_complete_triggers` while those views remain open,
that change is not synchronized into the configured views in this version.
The existing preview continues to render
locally; it does not depend on these triggers.

MarkdownGlance integration is separate from this standalone package. Release
builds and publishing run through GitHub Actions; see [RELEASING.md](RELEASING.md).

## Development and checks

### Run from a checkout

For development, install Node.js 18 or newer, npm, and Python 3 for the
installation helper. No separate SVG converter or browser installation is needed.

From this checkout:

```sh
npm ci --prefix renderer
python3 scripts/install-local.py
```

The installer links this checkout into Sublime's `Packages/Wiremark` directory.
It refuses to replace an existing package. Restart Sublime if the commands do
not appear immediately. On Windows, creating a directory symlink may require
Developer Mode or an elevated terminal. A custom Sublime data directory can be
provided with `--packages-dir /path/to/Packages`.

1. Open the Command Palette (`Cmd+Shift+P` on macOS, `Ctrl+Shift+P` elsewhere).
2. Run **Wiremark: Open Sign-in Example**.
3. Run **Wiremark: Open Preview Beside Source**.
4. Edit a label. The PNG updates after a short pause, including unsaved changes.

The plugin is installed user-wide, so launch Sublime normally; no special
project or launch command is necessary. Leave this checkout in place while the
package link is installed.


```sh
python3 -m unittest discover -s tests -v
npm test --prefix renderer
npm run generate --prefix renderer
```

Autocomplete metadata is generated from the installed Core registry; do not edit
`lib/metadata.json` by hand. When updating Core, change the exact dependency pin,
update the lockfile, regenerate metadata, and run both suites. The raster font
adjustment follows Core 0.3.0's `size-adjust: 110%` and should be checked on upgrade.

The Python adapter tests cover stale render rejection, closed panes, source
locations, worker coalescing, and timeout cleanup; integration tests exercise the
real Node subprocess. Renderer tests use the released engine for sign-in,
nested table cells, invalid source, dark mode, and dense flows in both directions.

To uninstall a development link, remove only the `Packages/Wiremark` symlink
(the installer prints its full path), then restart Sublime. The checkout and your
wireframe files remain intact.

## License

MIT. Bundled fonts use the SIL Open Font License; see `renderer/fonts/`.
