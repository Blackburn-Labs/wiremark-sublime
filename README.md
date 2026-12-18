# Wiremark for Sublime Text

Wiremark support for Sublime Text 4: syntax highlighting,
registry-based autocomplete, and a live PNG preview beside your source.

## Installation

You need [Sublime Text 4](https://www.sublimetext.com/) (build 4088 or newer).
Wiremark includes everything needed to render previews; you do not need to install
Node.js, npm, Python, or an image converter.

### Install with Package Control (recommended)

Package Control is Sublime's package manager. It installs plugins and keeps them
up to date.

**First, install Package Control if you have not used it before:**

1. Open Sublime Text.
2. Choose **Tools > Install Package Control…** from the menu bar.
3. Wait for the installation confirmation. If Package Control is already
   installed, skip this step. See the [Package Control installation guide](https://packages.sublimetext.com/installation)
   if you need help.

**Then install Wiremark:**

1. Open Sublime's **Command Palette**, the searchable list of commands:
   - **Mac:** <kbd>⌘</kbd> + <kbd>⇧</kbd> + <kbd>P</kbd> (Command + Shift + P).
   - **Windows/Linux:** <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>P</kbd>.
2. Type `Package Control: Install Package`, select that command, and press
   **Enter**. Wait for the package list to load.
3. Type `Wiremark`, select **Wiremark**, and press **Enter** to install it.
   If it does not appear in the list, use the GitHub repository method below.
4. Wait for installation to finish, then follow **Try your first preview** below.

### Install from our GitHub repository with Package Control

This uses the same released packages and automatic updates as the catalog
installation. You add our repository once so Package Control knows where to find
Wiremark.

1. Install Package Control using the steps above if needed.
2. Open the Command Palette, type `Package Control: Add Repository`, select it,
   and press **Enter**.
3. Paste this entire URL into the input field at the bottom of Sublime, then
   press **Enter**:

   ```text
   https://raw.githubusercontent.com/Blackburn-Labs/wiremark-sublime/main/repository.json
   ```

4. Open the Command Palette again and run **Package Control: Install Package**.
5. Search for **Wiremark**, select it, and press **Enter**. Wait for installation
   to finish, then try the preview below.

### Install directly from a release (manual)

Use this option if you prefer to download and install the plugin yourself.
Package Control is not required for this method.

1. Open the [latest GitHub Release](https://github.com/Blackburn-Labs/wiremark-sublime/releases/latest)
   and expand **Assets** if the downloads are hidden.
2. Download the file for your computer:

   | Computer | Download |
   | --- | --- |
   | Mac with Apple Silicon (M1, M2, or newer) | `Wiremark-osx-arm64.sublime-package` |
   | Mac with an Intel processor | `Wiremark-osx-x64.sublime-package` |
   | Windows PC (x64) | `Wiremark-windows-x64.sublime-package` |
   | Linux PC (x64) | `Wiremark-linux-x64.sublime-package` |

   On a Mac, **Apple menu > About This Mac** shows your chip or processor.
   Download the `.sublime-package` asset rather than GitHub's **Source code** files.
3. In Sublime, open the Command Palette and run **Preferences: Browse Packages**.
   This opens the correct `Packages` folder in Finder or your file manager.
4. Quit Sublime, leaving that folder open.
5. Extract the downloaded `.sublime-package` as a ZIP archive. If your archive
   utility does not recognize it, rename the downloaded file to end in `.zip`
   first. Create a folder named exactly `Wiremark` inside `Packages` and copy the
   extracted contents into it. The file `wiremark.py` must be directly inside
   `Packages/Wiremark`, alongside the `lib`, `renderer`, and `runtime` folders.
6. Reopen Sublime and try the preview below.

Manual installations do not receive automatic updates. To update, quit Sublime
and replace the `Packages/Wiremark` folder with the contents of the new release.
Use only one installation method at a time; remove a manual installation before
switching to Package Control.

### Try your first preview

1. Open the Command Palette and run **Wiremark: Open Sign-in Example**.
2. Open the Command Palette again and run **Wiremark: Open Preview Beside Source**.
   You can also choose **Tools > Wiremark > Preview Beside Source**.
3. The wireframe appears beside the source. Change some text in the example;
   the preview updates after a short pause, even before you save.
4. Open your own `.wiremark` file and run the same preview command when you are
   ready. The preview's **☰** menu contains zoom, color mode, and online editor
   options.

If the Wiremark commands do not appear after installation, restart Sublime Text.

Supported platforms: macOS 13.5+ on Apple Silicon or Intel, Windows 10+ on x64,
and Linux x64 with glibc 2.28+ and kernel 4.18+ (for example Ubuntu 20.04+).
Linux ARM and musl/Alpine packages are not currently supplied.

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

1. Open the Command Palette (<kbd>⌘</kbd> + <kbd>⇧</kbd> + <kbd>P</kbd> on macOS,
   <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>P</kbd> elsewhere).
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
