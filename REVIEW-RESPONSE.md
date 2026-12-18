# Response to prototype code review

Reviewed against the current local prototype, including the later menu and color
mode changes. The original review is left unchanged in `REVIEW.md`.

## Implemented

| Finding | Resolution |
| --- | --- |
| H1: closed preview keeps rendering | Check sheet existence before scheduling/snapshotting and after every window command, including `close_by_index`. Retire detached states, cancel processes, remove observers/diagnostics, and restore a layout we own when safe. |
| M1: plugin/syntax settings overlap | Use the review's option (b): deliberately keep the existing settings filename, add normal indentation defaults there, and remove forced per-view indentation changes. This preserves installed user settings and menu bindings. Repeated appearance notifications are coalesced by the existing theme comparison. |
| M2: wrong pane width | Use a text viewport in the preview group when available, otherwise estimate from the source viewport and the actual source/preview group proportions. Unequal splits and narrow groups now influence fitting correctly. Exact HtmlSheet viewport sizing is not exposed by Sublime's public API; the remaining gutter/minimap approximation is documented. |
| M3: Unicode line separators | Split Markdown and reference declarations on LF only. Keep CRLF bytes and source offsets intact; embedded form feeds and Unicode separators cannot invent fences or editor rows. |
| M4: inconsistent diagnostics | Normalize locations, missing messages, and severity once. Use those same rows for both preview text and source markers. Keep successfully rendered images even when warnings are incomplete. Render errors also show document-relative rows. |
| L1: source close closes preview | Defer source-close handling, follow another eligible open source when possible, and close only when none remains. Respect a switch already performed by `on_activated`. |
| L3: Refresh cache race | Tag requests with a cache epoch. Refresh invalidates the epoch under the lock; stale/in-flight jobs cannot repopulate a newer cache. Publish cache contents only for a completed current generation. |
| L4: stranded worker flag | Release the running flag in `finally`; retain and restart pending work safely. Unexpected job failures are reported and later jobs can render. |
| L7: duplicated engine version | Read the installed Core manifest via its resolved public entry. Renderer responses and metadata generation use the same helper. The raster font adjustment remains explicitly tied to Core's font behavior and is called out for upgrades. |
| L8: first typed fence | Detect a newly typed Wiremark opening fence in normal Markdown and configure highlighting immediately. Also configure the source during preview snapshots. Other Markdown packages' custom syntaxes remain untouched. |

Implemented the small compatibility suggestions too: add the Markdown raw-fence
scope; let ordinary word completions work when we have no candidates; close the
specific HTML sheet directly; accept normalized RGBA background colors; validate
source bytes before spawning Node and send UTF-8 JSON; wrap the README; and avoid
reloading freshly imported helper modules on the first plugin load.

The direct sheet-close API sets the minimum Sublime build to 4088; the README now
states that requirement.

## Deliberately retained or deferred

| Finding | Decision and reason |
| --- | --- |
| L2: persistent Node sidecar | Deferred. The current per-block process is isolated, bounded by a timeout, killed on close, and only invoked for changed blocks. A persistent process adds protocol, restart, and shutdown behavior. Profile larger real documents before changing that architecture for packaging. |
| L5: global forced theme | Retained intentionally. Light/Dark is a saved user-wide preference; Default detects each source view's scheme. Documented this scope. The menu uses the user's requested labels and only offers applicable choices. The explicit update call and settings observer are harmlessly coalesced, and the explicit call makes updating all open previews reliable. |
| L6: contrasting pinned diagram/sheet | Retained intentionally. The controls and host sheet continue to match Sublime; selecting a fixed diagram palette affects the diagram. A light diagram on a dark editor is useful when checking a share/export appearance. Recoloring all host UI would change that behavior without a user request. |
| L9: frozen completion-trigger merge | Deferred and documented. Fixing synchronization correctly requires deciding precedence between global, syntax-specific, and deliberate per-view overrides; blindly copying new global settings would replace user choices. This does not affect parsing, rendering, or manually invoked completion. Resolve that settings contract before distribution. |

## Verification

Regression coverage includes tab closure without a `close_file` event, owned
layout restoration, re-opening a detached preview against the current source,
source handoff and observer rebinding, refresh during an in-flight render,
unexpected worker failure, uneven preview groups, malformed diagnostics, Unicode
line separators, pre-spawn byte limits, RGBA scheme detection, installed engine
versions, and rendering into a narrow preview.

Color-menu coverage checks automatic light/dark schemes and both forced modes:
Default offers only the opposite color; a forced mode offers the opposite color
and Default. The copy-link report was left unchanged after decoding the supplied
URL confirmed the exact current source and the user confirmed sharing works.

Both automated suites pass. Native Sublime checks verified preview startup,
Refresh after resizing to an unequal split, tab-button closure, and clearing the
source's preview status. The no-background-render and safe layout-restoration
cases have explicit automated regression tests.

All work remains local and unpushed.
