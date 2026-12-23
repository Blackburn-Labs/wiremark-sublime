# Releasing Wiremark for Sublime Text

A release is a version tag. Package Control lists Wiremark with `"tags": true`:
it installs GitHub's zip of the newest `vX.Y.Z` tag, and upgrades users when a
newer tag appears. There is no build step and no release asset to upload.

The repository at a tag is the complete package. The renderer is committed,
already built, in `renderer/dist/`. `.gitattributes` uses `export-ignore` to
keep tests, scripts, CI configuration, and the renderer's source and build
files out of the zip.

## One-time setup

- The Wiremark entry in the Package Control default channel
  (`repository/w.json` in sublimehq/package_control_channel) uses
  `"tags": true`. Approval is a one-time catalog step; later versions are found
  from new tags.
- `repository.json` in this repository uses the same tag-based entry. Users can
  install from it through **Package Control: Add Repository** with the raw URL
  documented in the README, before or instead of the catalog listing.

## Cut a release

1. Bump `VERSION` to the new stable version, for example `0.2.1`. This version
   is independent of the bundled Wiremark Core version.
2. Add a `messages/<version>.txt` upgrade note and list it in `messages.json`
   only when users need to know about a change; Package Control shows it after
   upgrading. `messages/install.txt` is shown on first install.
3. If updating Core or `@resvg/resvg-wasm`, update the exact pins in
   `renderer/package.json` and the lockfile, then run
   `npm run build --prefix renderer` and `npm run generate --prefix renderer`
   and commit `renderer/dist/` and `lib/metadata.json`. For Core, check the
   font-size adjustment. For resvg, update the source link in
   `THIRD-PARTY-NOTICES.md`.
4. Run both test suites, commit, and push to `main`.
5. Wait for the **Test** workflow to pass on that commit. Each test job builds
   the tag zip from the checkout and renders with it before installing any npm
   dependency. The **Committed renderer build is current** job fails if
   `renderer/dist/` or `lib/metadata.json` differs from a fresh build.
6. Publish a GitHub Release with a new tag `v` + `VERSION`, for example
   `v0.2.1`, pointing at that tested commit. Package Control only needs the tag,
   but always publish the Release: the README's manual install downloads
   **Source code (zip)** from the latest Release. Attach no files to it. The
   workflow runs again for the tag and fails if the tag does not match `VERSION`.
7. Install through Package Control and smoke-test preview, autocomplete,
   light/dark selection, and an online share link. Also check the setup guide
   by setting `node_path` to a missing file, then clearing it and choosing
   Retry. Package Control deletes files that are not in the new zip when it
   upgrades; manual installs rely on the user replacing the folder.

### Switching from release assets (0.2.1 only)

Before 0.2.1, releases attached a built `Wiremark.sublime-package`, and the
`v0.2.0` tag's own zip does not contain the renderer. Once `repository.json` on
`main` says `"tags": true`, Package Control installs the newest tag's zip. So
publish the `v0.2.1` Release as soon as that change reaches `main`, and only then
switch the default channel entry to `"tags": true`. After 0.2.1 is out, edit the
v0.2.0 Release notes to point to the latest Release.

Never move or delete a published tag. Package Control and users may already
have installed it. If a release needs changing, bump the version and tag again.

## What the checks cover

The package contains no compiled native code, so one zip serves every platform.
Tests run on Linux, macOS, and Windows, and on Linux with both the oldest
supported Node (18) and the current LTS.

`scripts/release.py smoke` refuses a zip that:

- contains a native binary (`.node`, `.exe`, `.dll`, `.so`, `.dylib`, or an
  ELF, Mach-O, or PE header). The resvg WebAssembly module is the only non-text
  code shipped;
- is missing a file the plugin needs, such as `.no-sublime-package` or
  `renderer/dist/render.mjs`;
- includes development files such as `tests/` or `renderer/node_modules/`.

It then renders the examples from a clean extraction with the system Node,
with and without `--no-liftoff`, which `lib/plugin.py` uses to retry a crashed
render.

The `.no-sublime-package` marker makes Package Control extract the package to a
folder, because Node.js reads `renderer/` from disk and cannot load files from
inside a zipped `.sublime-package`. Component licenses ship in the package; see
`THIRD-PARTY-NOTICES.md`.

## Check locally

From the checkout, with Node.js 18+ on `PATH`:

```sh
python3 scripts/release.py check
python3 scripts/release.py archive
python3 scripts/release.py smoke dist/Wiremark.zip
```

`archive` zips the working tree, including uncommitted changes, the way GitHub
zips a tag. Pass `--node /path/to/node` to `smoke` to test with a specific Node
version. Output in `dist/` is ignored by Git.

To test the zip in Sublime, extract it and move the `Wiremark` folder into
Sublime's Packages directory. Move an existing development symlink out of the
way first so there is only one installation.
