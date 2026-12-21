# Releasing Wiremark for Sublime Text

The **Build and release** GitHub Actions workflow tests and packages the plugin
on pull requests, pushes to `main`, manual runs, and published GitHub Releases.
Only a published Release uploads the resulting files to that Release.

## One-time setup

- Enable GitHub Actions for this repository. No custom publishing secret is
  required: the publish job uses the built-in `GITHUB_TOKEN` with `contents: write`.
- Submit the Wiremark entry in `repository.json` to the Package Control default
  channel. It references one `Wiremark.sublime-package` asset on GitHub Releases
  for all platforms. Approval is a
  one-time catalog step; later versions are discovered from subsequent Releases.
- Until the default channel has approved the listing, users can install today
  through **Package Control: Add Repository** with the raw `repository.json` URL
  documented in the README. This uses the same release packages and updates.

## Cut a release

1. Bump `VERSION` to the desired stable plugin version, for example `0.2.0`.
   This version is independent of the bundled Wiremark Core version.
2. Add a `messages/<version>.txt` upgrade note and list it in `messages.json`
   when users need to know about a change; Package Control shows it after
   upgrading. `messages/install.txt` is shown on first install.
3. If updating Core, update `renderer/package.json` and its lockfile, regenerate
   the registry with `npm run generate --prefix renderer`, and check the
   font-size adjustment. If updating `@resvg/resvg-wasm`, update the source link
   in `THIRD-PARTY-NOTICES.md`.
4. Run both test suites, commit, and push the changes to `main`.
5. Wait for the **Build and release** test jobs and the package job to pass. The
   `Wiremark` workflow artifact is an installable package for pre-release
   testing; extract the workflow artifact ZIP to get `Wiremark.sublime-package`.
6. Publish a GitHub Release with a new tag matching `VERSION`, e.g. `v0.2.0`,
   pointing at that tested commit. The workflow validates this match before
   building or uploading, to prevent publishing from an older tag.
7. Wait for **Attach package to GitHub Release** to succeed. Confirm the Release
   has `Wiremark.sublime-package` and `SHA256SUMS.txt`.
8. Install through Package Control and smoke-test preview, autocomplete,
   light/dark selection, and an online share link. Also check the setup guide
   by setting `node_path` to a missing file, then clearing it and choosing Retry.
   When the release removes files (as 0.2.0 removed `runtime/` and
   `renderer/node_modules/@resvg/resvg-js*`), upgrade over the previous release
   and confirm those paths are gone from `Packages/Wiremark`. Package Control
   deletes files that are not in the new archive; manual installs rely on the
   user replacing the folder.

The package contains no compiled native code, so one package serves every
platform. Tests run on Linux, macOS, and Windows, and on Linux with both the
oldest supported Node (18) and the current LTS. The package job then installs
locked production dependencies, checks generated metadata, builds the package,
and renders a clean extraction with Node 18. Both the build and the smoke test
refuse any file that is a native binary (`.node`, `.exe`, `.dll`, `.so`,
`.dylib`, or an ELF, Mach-O, or PE header); the resvg WebAssembly module is the
only non-text code shipped.

The `.no-sublime-package` marker makes Package Control extract the package,
because Node.js reads `renderer/` from disk and cannot load files from inside a
zipped `.sublime-package`. Component licenses ship in the package; see
`THIRD-PARTY-NOTICES.md`.

The Package Control manifest lists `Wiremark.sublime-package` for all platforms
(`"platforms": ["*"]`). Published assets are treated as immutable. On a retry,
the upload helper skips byte-identical existing assets and refuses to replace a
different asset with the same name. If a released build needs changing, bump the
plugin version and publish a new tag rather than moving a tag or overwriting it.

## Build locally

From the checkout, on any platform, with Node.js 18+ on `PATH`:

```sh
npm ci --prefix renderer --omit=dev
python3 scripts/release.py check
python3 scripts/release.py build
python3 scripts/release.py smoke dist/Wiremark.sublime-package
```

Pass `--node /path/to/node` to `smoke` to test with a specific Node version.
Build output is ignored by Git.

To test a release archive manually, extract its contents into a folder named
`Wiremark` in Sublime's Packages directory. Move an existing development symlink
out of the way first so there is only one installation. For normal users, prefer
the Package Control installation described in the README.
