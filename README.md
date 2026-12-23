# Wiremark for Sublime Text

Wiremark support for Sublime Text 4: syntax highlighting,
registry-based autocomplete, and a live PNG preview beside your source.

## Installation

You need:

- [Sublime Text 4](https://www.sublimetext.com/) (build 4088 or newer).
- [Node.js](https://nodejs.org/) 18 or newer, for the live preview. Check with
  `node --version` in a terminal. Highlighting and autocomplete work without it.
  On Linux, your distribution's `nodejs` package is often older than 18; use the
  installer from nodejs.org or a version manager such as nvm or fnm instead.

You do not need npm, Python, or an image converter. Wiremark ships no compiled
binaries; it uses your Node.js and a WebAssembly build of resvg to draw PNGs.

Wiremark finds Node automatically on your `PATH`, in `/opt/homebrew/bin`,
`/usr/local/bin`, and `/usr/bin`, and by asking your login shell, which finds
nvm, fnm, Volta, and asdf installs. On Windows it also checks the default
Node.js and Volta install folders. If it still cannot find Node, see
[Settings](#settings) to set `node_path`.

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

This installs the same tagged releases, with the same automatic updates, as the
catalog installation. You add our repository once so Package Control knows where to find
Wiremark.

1. Install Package Control using the steps above if needed, and Node.js 18 or
   newer for previews.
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
Package Control is not required for this method. Install Node.js 18 or newer
first if you want previews.

1. Open the [latest GitHub Release](https://github.com/Blackburn-Labs/wiremark-sublime/releases/latest)
   and expand **Assets** if the downloads are hidden.
2. Download **Source code (zip)**, not any other file listed there. The same
   file works on macOS, Windows, and Linux, and includes everything the preview
   needs; there is nothing to build.
3. In Sublime, open the Command Palette and run **Preferences: Browse Packages**.
   This opens the correct `Packages` folder in Finder or your file manager.
4. Quit Sublime, leaving that folder open.
5. Extract the ZIP. It contains one folder, named like
   `wiremark-sublime-0.2.1`. Move it into `Packages` and rename it to exactly
   `Wiremark`. The file `wiremark.py` must be directly inside
   `Packages/Wiremark`, alongside the `lib` and `renderer` folders. Keep it as a
   folder: Node.js reads the renderer files from disk and cannot load them from
   inside a zipped `.sublime-package`.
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

If Node.js is missing or older than 18, the preview tab shows setup steps for
your system instead of a diagram, with **Download Node.js**, **Set node_path**,
and **Retry** links. Retry checks again without restarting Sublime.

Wiremark runs anywhere Sublime Text 4 and Node.js 18+ run, including Linux ARM.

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
  0.3.0 and `@resvg/resvg-wasm`, run by your Node.js 18+. Text uses bundled
  Comic Neue and a symbol fallback; the font licenses ship in `renderer/fonts/`.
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

`node_path` is the full path to a Node.js 18+ executable. Leave it empty to
detect Node automatically, in this order: your `PATH`, then `/opt/homebrew/bin`,
`/usr/local/bin`, and `/usr/bin`, then one cached lookup through your login
shell (`$SHELL`). Sublime started from the macOS Dock or a desktop launcher does
not see your terminal's `PATH`, so the shell lookup is what finds nvm, fnm,
Volta, and asdf. On Windows, after `PATH` it checks the Node.js installer's
`%ProgramFiles%\nodejs\node.exe` and Volta's `%LOCALAPPDATA%\Volta\bin\node.exe`,
so a Node installed while Sublime is open is found with **Retry**. A found Node older than 18 is skipped in favour of a newer one
later in that order. To set it yourself, run `which node` (macOS/Linux) or
`where node` (Windows) in a terminal and paste the result, for example:

```json
{ "node_path": "/Users/you/.nvm/versions/node/v20.11.0/bin/node" }
```

When `node_path` is set, Wiremark uses only that file and tells you if it does
not exist or is too old. The preview's **Set node_path** link edits this setting
for you. On Windows the installer's default is
`C:\Program Files\nodejs\node.exe` (in JSON, write each `\` as `\\`).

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

Rendering is local and starts no server. Node.js is only started when a
preview renders; highlighting, autocomplete, and plugin startup never run it. The **Open in Wiremark Editor** action opens the
public editor only when invoked. The package does not install dependencies or
update itself in the background.

Automatic completion triggers are merged when a view is configured. If you
change Sublime's global `auto_complete_triggers` while those views remain open,
that change is not synchronized into the configured views in this version.
The existing preview continues to render
locally; it does not depend on these triggers.

MarkdownGlance integration is separate from this standalone package. Releases
are version tags; see [RELEASING.md](RELEASING.md).

## Development and checks

### Run from a checkout

For development, install Node.js 18 or newer and Python 3 for the installation
helper. No separate SVG converter or browser installation is needed. The
checkout includes the built renderer (`renderer/dist/`), so the plugin runs
without `npm`.

From this checkout:

```sh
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


Changing the renderer needs npm. Install the locked dependencies, rebuild the
committed files, and run both suites:

```sh
npm ci --prefix renderer
npm run build --prefix renderer
npm run generate --prefix renderer
python3 -m unittest discover -s tests -v
npm test --prefix renderer
```

`renderer/dist/` is the plugin's renderer: `renderer/render.mjs` and its npm
dependencies bundled into one readable file, plus the resvg WebAssembly module
and the dependencies' licenses. Autocomplete metadata is generated from the
installed Core registry. Do not edit `renderer/dist/` or `lib/metadata.json` by
hand; commit them after rebuilding. CI fails if either differs from a fresh
build. When updating Core, change the exact dependency pin, update the lockfile,
rebuild, regenerate metadata, and run both suites. The raster font
adjustment follows Core 0.3.0's `size-adjust: 110%` and should be checked on upgrade.

The Python adapter tests cover stale render rejection, closed panes, source
locations, worker coalescing, timeout cleanup, Node detection order, the version
check, the login-shell lookup, and the setup guide; integration tests exercise
the real Node subprocess. Renderer tests use the released engine for sign-in,
nested table cells, invalid source, dark mode, and dense flows in both directions.

To uninstall a development link, remove only the `Packages/Wiremark` symlink
(the installer prints its full path), then restart Sublime. The checkout and your
wireframe files remain intact.

## License

MIT. Bundled fonts use the SIL Open Font License; see `renderer/fonts/`.
