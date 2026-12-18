# Releasing Wiremark for Sublime Text

The **Build and release** GitHub Actions workflow tests and packages the plugin
on pull requests, pushes to `main`, manual runs, and published GitHub Releases.
Only a published Release uploads the resulting files to that Release.

## One-time setup

- Enable GitHub Actions for this repository. No custom publishing secret is
  required: the publish job uses the built-in `GITHUB_TOKEN` with `contents: write`.
- Submit the Wiremark entry in `repository.json` to the Package Control default
  channel. It references platform assets on GitHub Releases. Approval is a
  one-time catalog step; later versions are discovered from subsequent Releases.
- Until the default channel has approved the listing, users can install today
  through **Package Control: Add Repository** with the raw `repository.json` URL
  documented in the README. This uses the same release packages and updates.

## Cut a release

1. Bump `VERSION` to the desired stable plugin version, for example `0.1.0`.
   This version is independent of the bundled Wiremark Core version.
2. If updating the runtime, update the exact `.node-version` pin. If updating
   Core, update `renderer/package.json` and its lockfile, regenerate the registry
   with `npm run generate --prefix renderer`, and check the font-size adjustment.
3. Run both test suites, commit, and push the changes to `main`.
4. Wait for all four **Build and release** jobs to pass. Their workflow artifacts
   are installable packages for pre-release testing; extract the workflow artifact
   ZIP to get the `.sublime-package` file.
5. Publish a GitHub Release with a new tag matching `VERSION`, e.g. `v0.1.0`,
   pointing at that tested commit. The workflow validates this match before
   building or uploading, to prevent publishing from an older tag.
6. Wait for **Attach packages to GitHub Release** to succeed. Confirm the Release
   has four `.sublime-package` assets and `SHA256SUMS.txt`.
7. Install through Package Control and smoke-test preview, autocomplete,
   light/dark selection, and an online share link on each supported platform.

The workflow uses separate native runners for Apple Silicon macOS, Intel macOS,
Windows x64, and Linux x64. Each build installs locked production dependencies,
checks generated metadata, runs Python/renderer tests, downloads the exact
Node runtime from nodejs.org, verifies its SHA-256 against the vendor manifest,
and builds a self-contained package. A clean extraction is then rendered with
no Node executable on `PATH` to verify the bundle is sufficient.

The `.no-sublime-package` marker makes Package Control extract the package so its
bundled runtime/native PNG converter can execute. The adapter restores the
runtime's executable bit when extraction has discarded it. Runtime and component
licenses ship in the package; see `THIRD-PARTY-NOTICES.md`.

The Package Control manifest selects `Wiremark-${platform}.sublime-package` for
each supported platform. Published assets are treated as immutable. On a retry,
the upload helper skips byte-identical existing assets and refuses to replace a
different asset with the same name. If a released build needs changing, bump the
plugin version and publish a new tag rather than moving a tag or overwriting it.

## Build locally

From the checkout, on the platform being built:

```sh
npm ci --prefix renderer --omit=dev
python3 scripts/release.py check
python3 scripts/release.py fetch-runtime --platform osx-arm64
python3 scripts/release.py build --platform osx-arm64
python3 scripts/release.py smoke dist/Wiremark-osx-arm64.sublime-package
```

Use `osx-x64`, `windows-x64`, or `linux-x64` on the matching machine. Build output
is ignored by Git. Do not copy a Homebrew Node binary into the package: it may
have external dynamic-library dependencies. The helper downloads the official
self-contained distribution and includes its license.

To test a release archive manually, extract its contents into a folder named
`Wiremark` in Sublime's Packages directory. Move an existing development symlink
out of the way first so there is only one installation. For normal users, prefer
the Package Control installation described in the README.
