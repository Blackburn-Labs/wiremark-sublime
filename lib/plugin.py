"""Sublime adapter; rendering runs off the UI thread with stale results discarded."""
import base64
import functools
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import webbrowser

import sublime
import sublime_plugin

from .completions import sublime_replacements
from .source import MAX_SOURCE_BYTES, FENCE, blocks, diagnostic_rows, share_url

ROOT = Path(__file__).resolve().parent.parent
MENU_ICONS = {name: base64.b64encode((ROOT / ('assets/menu-' + name + '.png')).read_bytes()).decode('ascii')
              for name in ('light', 'dark')}
SETTINGS = 'Wiremark.sublime-settings'
PREVIEWS = {}
MARKDOWN_SYNTAX = 'Packages/Markdown/Markdown.sublime-syntax'
WIREMARK_MARKDOWN = 'Packages/Wiremark/Markdown (Wiremark).sublime-syntax'


def sheet_exists(window, sheet):
    return bool(sheet and window.is_valid() and any(s.id() == sheet.id() for s in window.sheets()))


def setting(name, default=None):
    return sublime.load_settings(SETTINGS).get(name, default)


def preview_theme(view):
    configured = setting('preview_theme', 'auto')
    if configured in ('light', 'dark'):
        return configured
    # Match minihtml's light/dark classification of the editor background:
    # HSL lightness is (min(channel) + max(channel)) / 2.
    background = view.style().get('background', '#ffffff')
    try:
        if len(background) not in (7, 9) or not background.startswith('#'):
            return 'light'
        channels = [int(background[i:i + 2], 16) for i in (1, 3, 5)]
        return 'dark' if min(channels) + max(channels) < 255 else 'light'
    except (TypeError, ValueError):
        return 'light'


def source_kind(view):
    if not view or not view.is_valid() or view.settings().get('is_widget'):
        return None
    name = (view.file_name() or '').lower()
    scope = view.scope_name(0)
    if name.endswith('.wiremark') or scope.startswith('source.wiremark'):
        return 'standalone'
    if name.endswith(('.md', '.markdown', '.mdown')) or 'text.html.markdown' in scope:
        return 'markdown'
    return None


def view_blocks(view):
    kind = source_kind(view)
    if not kind:
        return []
    return blocks(view.substr(sublime.Region(0, view.size())), kind == 'markdown')


def configure_view(view):
    kind = source_kind(view)
    if not kind:
        return
    if kind == 'markdown' and setting('highlight_markdown', True):
        syntax = view.settings().get('syntax')
        if syntax == MARKDOWN_SYNTAX:
            try:
                if view_blocks(view):
                    view.assign_syntax(WIREMARK_MARKDOWN)
            except ValueError:
                pass  # Preview reports limits; simply focusing a file must stay safe.
    if not view.settings().has('wiremark_previous_triggers'):
        original = list(view.settings().get('auto_complete_triggers', []))
        view.settings().set('wiremark_previous_triggers', original)
        view.settings().set('auto_complete_triggers', original + [
            {'selector': 'source.wiremark', 'characters': '=,#'}])


def node_command():
    configured = setting('node_path', '')
    if configured:
        if os.path.isfile(configured):
            return configured
        raise ValueError('Configured node_path does not exist: ' + configured)
    bundled = ROOT / 'runtime' / ('node.exe' if os.name == 'nt' else 'node')
    if bundled.is_file():
        if os.name != 'nt' and not os.access(str(bundled), os.X_OK):
            # Package extraction may discard executable permission bits.
            bundled.chmod(bundled.stat().st_mode | 0o111)
        return str(bundled)
    found = shutil.which('node')
    if found:
        return found
    # GUI applications on macOS often receive a shorter PATH than the shell.
    for path in ('/opt/homebrew/bin/node', '/usr/local/bin/node', '/usr/bin/node'):
        if os.path.isfile(path):
            return path
    raise ValueError('Node.js 18+ was not found. Set node_path in Preferences > Package Settings > Wiremark.')


def run_renderer(request, state):
    if len(request.get('source', '').encode('utf-8')) > MAX_SOURCE_BYTES:
        raise ValueError('Each diagram must be at most 100,000 UTF-8 bytes.')
    if not (ROOT / 'renderer/node_modules/@wiremark/core').is_dir():
        raise ValueError('Renderer dependencies are missing. In the wiremark-sublime checkout run: npm ci --prefix renderer')
    command = [node_command(), str(ROOT / 'renderer/render.mjs')]
    options = {'stdin': subprocess.PIPE, 'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE,
               'cwd': str(ROOT / 'renderer')}
    if os.name == 'nt':
        options['creationflags'] = subprocess.CREATE_NO_WINDOW
    with state.lock:
        if state.closed:
            return None
        process = subprocess.Popen(command, **options)
        state.process = process
    try:
        output, errors = process.communicate(json.dumps(request, ensure_ascii=False).encode('utf-8'),
                                             timeout=max(1, min(60, setting('render_timeout_seconds', 15))))
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise ValueError('Rendering exceeded the time limit. Simplify this diagram or increase render_timeout_seconds.')
    finally:
        with state.lock:
            state.process = None
    try:
        result = json.loads(output.decode('utf-8'))
    except (ValueError, UnicodeError):
        detail = errors.decode('utf-8', errors='replace').strip()[-1500:]
        raise ValueError(detail or 'The renderer stopped without a response.')
    return result


def page(sections):
    return '''<body id="wiremark-preview"><style>
      body { margin: 12px; }
      .toolbar { text-align: right; margin-bottom: 4px; }
      .menu-button { padding: 6px; text-decoration: none; }
      img.menu-icon { margin: 0; }
      .menu-icon-light { display: none; }
      .dark .menu-icon-light { display: inline; }
      .dark .menu-icon-dark { display: none; }
      .error { color: #d9534f; } .warning { color: #ba8b00; }
      img { margin: 6px 0 14px; } p { margin: 6px 0; }
      </style><div class="toolbar">
      <a class="menu-button" href="subl:wiremark_preview_menu" title="Wiremark preview controls"><img class="menu-icon menu-icon-light" src="data:image/png;base64,__MENU_LIGHT__" width="24" height="24"><img class="menu-icon menu-icon-dark" src="data:image/png;base64,__MENU_DARK__" width="24" height="24"></a>
      </div>'''.replace('__MENU_LIGHT__', MENU_ICONS['light']).replace('__MENU_DARK__', MENU_ICONS['dark']) + ''.join(sections) + '</body>'


class Preview:
    def __init__(self, window, source):
        self.window = window
        self.source = source
        self.sheet = None
        self.generation = 0
        self.zoom = 1
        self.lock = threading.Lock()
        self.pending = None
        self.running = False
        self.closed = False
        self.process = None
        self.cache = {}
        self.cache_epoch = 0
        self.original_layout = None
        self.created_layout = None
        self.appearance_settings = []
        self.appearance_tag = 'wiremark-preview-' + str(id(self))
        self.observed_theme = None

    def show(self):
        source_group = self.window.get_view_index(self.source)[0]
        if self.window.num_groups() == 1:
            self.original_layout = self.window.layout()
            self.created_layout = {'cols': [0.0, 0.5, 1.0], 'rows': [0.0, 1.0],
                                   'cells': [[0, 0, 1, 1], [1, 0, 2, 1]]}
            self.window.set_layout(self.created_layout)
        target_group = (source_group + 1) % self.window.num_groups()
        self.sheet = self.window.new_html_sheet('Wiremark Preview',
            page(['<p>Rendering...</p>']), group=target_group)
        self.window.focus_view(self.source)
        self.watch_appearance()
        self.schedule(0)

    def watch_appearance(self):
        for settings in self.appearance_settings:
            settings.clear_on_change(self.appearance_tag)
        self.appearance_settings = [self.source.settings(),
                                    sublime.load_settings('Preferences.sublime-settings'),
                                    sublime.load_settings(SETTINGS)]
        for settings in self.appearance_settings:
            # Let Sublime finish applying the new scheme before reading style().
            settings.add_on_change(self.appearance_tag,
                                   lambda: sublime.set_timeout(self.appearance_changed, 50))

    def appearance_changed(self):
        if self.closed or not self.source.is_valid():
            return
        theme = preview_theme(self.source)
        if theme != self.observed_theme:
            self.observed_theme = theme
            self.schedule(0)

    def stop_if_detached(self):
        if self.closed:
            return True
        if self.sheet is None:
            return False  # show() has not attached its HTML sheet yet.
        if sheet_exists(self.window, self.sheet):
            return False
        if PREVIEWS.get(self.window.id()) is self:
            PREVIEWS.pop(self.window.id(), None)
        self.close(False)
        return True

    def available_width(self):
        target = self.sheet.group()
        measured = self.window.active_view_in_group(target)
        if measured and measured.is_valid():
            return max(100, measured.viewport_extent()[0] - 32)
        # HtmlSheet has no viewport API. Scale the source's measured viewport
        # using the actual group proportions, allowing for pane chrome/margins.
        layout = self.window.layout()
        source_group = self.window.get_view_index(self.source)[0]
        def fraction(group):
            left, _, right, _ = layout['cells'][group]
            return layout['cols'][right] - layout['cols'][left]
        ratio = fraction(target) / max(0.01, fraction(source_group))
        return max(100, self.source.viewport_extent()[0] * ratio - 32)

    def follow_source(self, view):
        if self.source.is_valid():
            for key in ('wiremark_error', 'wiremark_warning'):
                self.source.erase_regions(key)
            self.source.erase_status('wiremark')
        self.source = view
        self.watch_appearance()
        self.schedule(0)

    def invalidate_cache(self):
        with self.lock:
            self.cache_epoch += 1
            self.cache.clear()

    def schedule(self, delay=None):
        if self.stop_if_detached():
            return
        self.generation += 1
        generation = self.generation
        delay = setting('debounce_ms', 350) if delay is None else delay
        sublime.set_timeout(lambda: self.snapshot(generation), max(0, int(delay)))

    def snapshot(self, generation):
        if self.stop_if_detached() or generation != self.generation or not self.source.is_valid():
            return
        try:
            configure_view(self.source)
            parsed = view_blocks(self.source)
            width = self.available_width()
            theme = preview_theme(self.source)
            self.observed_theme = theme
            with self.lock:
                self.pending = (generation, parsed, width, theme, self.zoom, self.cache_epoch)
                if self.running:
                    return
                self.running = True
            threading.Thread(target=self.work, daemon=True).start()
        except Exception as error:
            self.apply(generation, ['<p class="error">{}</p>'.format(html.escape(str(error)))], [])

    def work(self):
        try:
            while True:
                with self.lock:
                    job, self.pending = self.pending, None
                    if self.closed or job is None:
                        return
                    cached = dict(self.cache) if job[5] == self.cache_epoch else {}
                generation = job[0]
                try:
                    sections, diagnostics, next_cache = self.render_job(job, cached)
                except Exception as error:
                    sections = ['<p class="error">{}</p>'.format(html.escape(str(error)))]
                    diagnostics, next_cache = [], None
                with self.lock:
                    if (not self.closed and generation == self.generation
                            and job[5] == self.cache_epoch and next_cache is not None):
                        self.cache = next_cache
                sublime.set_timeout(functools.partial(self.apply, generation, sections, diagnostics))
        finally:
            # A surprise failure must not permanently strand later requests.
            with self.lock:
                self.running = False
                restart = not self.closed and self.pending is not None
                if restart:
                    self.running = True
            if restart:
                threading.Thread(target=self.work, daemon=True).start()

    def render_job(self, job, cached):
        generation, parsed, width, theme, zoom, _ = job
        sections, diagnostics, next_cache = [], [], {}
        if not parsed:
            sections.append('<p>No Wiremark blocks. Add a fenced <code>wireframe</code> block.</p>')
        for block in parsed:
            with self.lock:
                if self.closed or generation != self.generation:
                    break
            key = (block.source, int(width), theme, zoom)
            try:
                result = cached.get(key) or run_renderer(
                    {'source': block.source, 'width': width, 'theme': theme, 'zoom': zoom}, self)
                if result is None:
                    break
                next_cache[key] = result
                mapped = diagnostic_rows(result.get('diagnostics', []), block)
                diagnostics.extend(mapped)
                if result.get('ok'):
                    sections.append('<img src="data:image/png;base64,{}" width="{}" height="{}">'.format(
                        result['png'], result['width'], result['height']))
                elif not mapped:
                    sections.append('<p class="error">{}</p>'.format(html.escape(result.get('error', 'Unable to render.'))))
                for row, level, message in mapped:
                    sections.append('<p class="{}">Line {}: {}</p>'.format(level, row + 1, html.escape(message)))
            except Exception as error:
                sections.append('<p class="error">{}</p>'.format(html.escape(str(error))))
        return sections, diagnostics, next_cache

    def apply(self, generation, sections, diagnostics):
        if self.closed or generation != self.generation or not sheet_exists(self.window, self.sheet):
            return
        self.sheet.set_contents(page(sections))
        if not self.source.is_valid():
            return
        for severity in ('error', 'warning'):
            regions = [self.source.line(self.source.text_point(row, 0)) for row, level, _ in diagnostics if level == severity]
            self.source.add_regions('wiremark_' + severity, regions,
                                    'invalid' if severity == 'error' else 'comment', 'dot',
                                    sublime.DRAW_SQUIGGLY_UNDERLINE | sublime.DRAW_NO_FILL | sublime.DRAW_NO_OUTLINE)
        errors = sum(1 for _, level, _ in diagnostics if level == 'error')
        warnings = sum(1 for _, level, _ in diagnostics if level == 'warning')
        self.source.set_status('wiremark', 'Wiremark: {} error(s), {} warning(s)'.format(
            errors, warnings) if diagnostics else 'Wiremark: preview up to date')

    def close(self, close_sheet=True):
        if self.closed:
            return
        self.closed = True
        for settings in self.appearance_settings:
            settings.clear_on_change(self.appearance_tag)
        self.appearance_settings = []
        self.generation += 1
        with self.lock:
            self.pending = None
            if self.process and self.process.poll() is None:
                self.process.kill()
        if self.source.is_valid():
            for key in ('wiremark_error', 'wiremark_warning'):
                self.source.erase_regions(key)
            self.source.erase_status('wiremark')
        if close_sheet and sheet_exists(self.window, self.sheet):
            self.sheet.close()
        # Restore only a layout we created, and only if its preview group is empty.
        if (self.original_layout and self.window.is_valid()
                and self.window.layout() == self.created_layout
                and not self.window.sheets_in_group(1)):
            self.window.set_layout(self.original_layout)
        if close_sheet and self.source.is_valid():
            self.window.focus_view(self.source)


def active_source(window):
    view = window.active_view()
    if source_kind(view):
        return view
    state = PREVIEWS.get(window.id())
    return state.source if state and state.source.is_valid() else None


def ensure_preview(window):
    view = active_source(window)
    state = PREVIEWS.get(window.id())
    if state and sheet_exists(window, state.sheet):
        return state
    if state:
        state.close(False)
    if not view:
        sublime.status_message('Wiremark: open a .wiremark file or Markdown document first.')
        return None
    configure_view(view)
    state = Preview(window, view)
    PREVIEWS[window.id()] = state
    state.show()
    return state


class WiremarkPreviewMenuCommand(sublime_plugin.WindowCommand):
    def run(self):
        view = active_source(self.window)
        current = preview_theme(view) if view else 'light'
        opposite = 'light' if current == 'dark' else 'dark'
        actions = [
            ('Switch Color Mode (' + opposite.title() + ')', 'wiremark_set_preview_theme', {'theme': opposite}),
            ('Open in Wiremark Editor', 'wiremark_open_in_editor', {}),
            ('Copy online share link', 'wiremark_copy_editor_link', {}),
            ('Zoom in', 'wiremark_zoom_preview', {'factor': 1.25}),
            ('Zoom out', 'wiremark_zoom_preview', {'factor': 0.8}),
            ('Fit preview', 'wiremark_zoom_preview', {'reset': True}),
            ('Refresh preview', 'wiremark_refresh_preview', {}),
            ('Settings', 'edit_settings', {'base_file': '${packages}/Wiremark/Wiremark.sublime-settings'}),
            ('Close preview', 'wiremark_close_preview', {}),
        ]

        if setting('preview_theme', 'auto') != 'auto':
            actions.insert(1, ('Switch Color Mode (Default)', 'wiremark_set_preview_theme', {'theme': 'auto'}))

        def selected(index):
            if 0 <= index < len(actions):
                _, command, args = actions[index]
                self.window.run_command(command, args)

        self.window.show_quick_panel([label for label, _, _ in actions], selected,
                                    placeholder='Wiremark preview controls')


class WiremarkSetPreviewThemeCommand(sublime_plugin.WindowCommand):
    def run(self, theme):
        if theme not in ('auto', 'light', 'dark'):
            return
        preferences = sublime.load_settings(SETTINGS)
        preferences.set('preview_theme', theme)
        sublime.save_settings(SETTINGS)
        for preview in list(PREVIEWS.values()):
            preview.appearance_changed()


class WiremarkOpenPreviewCommand(sublime_plugin.WindowCommand):
    def run(self):
        ensure_preview(self.window)


class WiremarkClosePreviewCommand(sublime_plugin.WindowCommand):
    def run(self):
        state = PREVIEWS.pop(self.window.id(), None)
        if state:
            state.close()


class WiremarkRefreshPreviewCommand(sublime_plugin.WindowCommand):
    def run(self):
        state = ensure_preview(self.window)
        if state:
            state.invalidate_cache()
            state.schedule(0)


class WiremarkZoomPreviewCommand(sublime_plugin.WindowCommand):
    def run(self, factor=1, reset=False):
        state = ensure_preview(self.window)
        if state:
            state.zoom = 1 if reset else max(0.25, min(3, state.zoom * factor))
            state.schedule(0)


def choose_block(window, callback):
    view = active_source(window)
    if not view:
        sublime.status_message('Wiremark: open a source file first.')
        return
    try:
        parsed = view_blocks(view)
        if not parsed:
            raise ValueError('No Wiremark blocks in this document.')
        cursor = view.sel()[0].begin() if view.sel() else 0
        selected = next((b for b in parsed if b.contains(cursor)), None)
        if selected or len(parsed) == 1:
            callback((selected or parsed[0]).source)
        else:
            window.show_quick_panel(['Diagram {} - line {}'.format(i + 1, b.start_line) for i, b in enumerate(parsed)],
                                    lambda index: callback(parsed[index].source) if index >= 0 else None)
    except ValueError as error:
        sublime.error_message('Wiremark: ' + str(error))


def editor_link(source, copy=False):
    try:
        url = share_url(source)
        if copy:
            sublime.set_clipboard(url)
            sublime.status_message('Wiremark online share link copied.')
        else:
            webbrowser.open(url)
    except ValueError as error:
        sublime.error_message('Wiremark: ' + str(error))


class WiremarkOpenInEditorCommand(sublime_plugin.WindowCommand):
    def run(self):
        choose_block(self.window, editor_link)


class WiremarkCopyEditorLinkCommand(sublime_plugin.WindowCommand):
    def run(self):
        choose_block(self.window, lambda source: editor_link(source, copy=True))


class WiremarkNewExampleCommand(sublime_plugin.WindowCommand):
    def run(self):
        view = self.window.open_file(str(ROOT / 'examples/sign-in.wiremark'))
        self.window.focus_view(view)


class WiremarkEventListener(sublime_plugin.EventListener):
    def on_load(self, view):
        configure_view(view)

    def on_activated(self, view):
        configure_view(view)
        window = view.window()
        state = PREVIEWS.get(window.id()) if window else None
        if state and source_kind(view) and view.id() != state.source.id():
            state.follow_source(view)

    def on_modified(self, view):
        # Detect the first fence as it is typed, without parsing every Markdown
        # document on every edit or replacing third-party Markdown syntaxes.
        if view.settings().get('syntax') == MARKDOWN_SYNTAX and view.sel():
            fence = FENCE.match(view.substr(view.line(view.sel()[0].begin())))
            info = fence.group(3).split() if fence else []
            if info and info[0].lower() in ('wireframe', 'wiremark'):
                configure_view(view)
        window = view.window()
        state = PREVIEWS.get(window.id()) if window else None
        if state and view.id() == state.source.id():
            state.schedule()

    def on_pre_close(self, view):
        window = view.window()
        state = PREVIEWS.get(window.id()) if window else None
        if state and view.id() == state.source.id():
            closing_id = view.id()
            def after_close():
                if PREVIEWS.get(window.id()) is not state or state.closed:
                    return
                if state.source.id() != closing_id:
                    return  # on_activated already switched to another source.
                candidates = [window.active_view()] + list(window.views())
                following = next((candidate for candidate in candidates
                                  if candidate and candidate.is_valid()
                                  and candidate.id() != closing_id and source_kind(candidate)), None)
                if following:
                    state.follow_source(following)
                else:
                    PREVIEWS.pop(window.id(), None)
                    state.close()
            sublime.set_timeout(after_close)

    def on_pre_close_window(self, window):
        state = PREVIEWS.pop(window.id(), None)
        if state:
            state.close(False)

    def on_post_window_command(self, window, command_name, args):
        state = PREVIEWS.get(window.id())
        if state:
            state.stop_if_detached()

    def on_query_completions(self, view, prefix, locations):
        if not locations or not source_kind(view):
            return None
        try:
            point = locations[0]
            block = next((b for b in view_blocks(view) if b.contains(point)), None)
            if not block:
                return None
            line = view.substr(sublime.Region(view.line(point).begin(), point))
            values = sublime_replacements(line, block.source, prefix)
            if not values:
                return None
            return [(value + '\t' + note, value) for value, note in values], (
                sublime.INHIBIT_WORD_COMPLETIONS | sublime.INHIBIT_EXPLICIT_COMPLETIONS)
        except ValueError:
            return None


def unload():
    for state in list(PREVIEWS.values()):
        state.close()
    PREVIEWS.clear()
    for window in sublime.windows():
        for view in window.views():
            if view.settings().has('wiremark_previous_triggers'):
                view.settings().set('auto_complete_triggers', view.settings().get('wiremark_previous_triggers'))
                view.settings().erase('wiremark_previous_triggers')
            if view.settings().get('syntax') == WIREMARK_MARKDOWN:
                view.assign_syntax(MARKDOWN_SYNTAX)
