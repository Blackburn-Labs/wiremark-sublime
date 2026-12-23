"""Sublime adapter; rendering runs off the UI thread with stale results discarded."""
import base64
import functools
import html
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import webbrowser

import sublime
import sublime_plugin

from .completions import sublime_replacements
from .source import MAX_SOURCE_BYTES, FENCE, blocks, diagnostic_rows, share_url

ROOT = Path(__file__).resolve().parent.parent
# Committed, self-contained build of renderer/render.mjs (see renderer/build.mjs).
RENDERER = ROOT / 'renderer/dist/render.mjs'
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


NODE_MINIMUM_MAJOR = 18
NODE_DOWNLOAD_URL = 'https://nodejs.org/en/download'
# Sublime launched from the macOS Dock or a desktop launcher does not inherit
# the shell PATH, so these common install locations are checked explicitly.
KNOWN_NODE_PATHS = ('/opt/homebrew/bin/node', '/usr/local/bin/node', '/usr/bin/node')
VERSION_TIMEOUT_SECONDS = 5
SHELL_TIMEOUT_SECONDS = 5
NODE_CACHE_LOCK = threading.Lock()
SHELL_LOOKUP_LOCK = threading.Lock()
NODE_VERSIONS = {}  # (path, mtime, size) -> (major or None, version text or error)
SHELL_NODE = []     # Empty until looked up, then [path or None].
CACHE_GENERATION = [0]  # Bumped by reset so an in-flight lookup cannot store a stale result.
SHELL_MARKER = '__WIREMARK_NODE__'


class NodeSetupError(Exception):
    """Node is missing, too old, or unusable; the preview shows a setup guide."""
    def __init__(self, kind, path='', detail=''):
        self.kind, self.path, self.detail = kind, path, detail
        messages = {
            'missing': 'Node.js {}+ was not found.'.format(NODE_MINIMUM_MAJOR),
            'bad_path': 'The node_path setting does not point to the node executable ({}): {}'.format(
                detail, path),
            'too_old': 'Node.js {} at {} is too old; version {} or newer is needed.'.format(
                detail, path, NODE_MINIMUM_MAJOR),
            'broken': 'Node.js at {} could not be run: {}'.format(path, detail),
        }
        super().__init__(messages[kind])


def hidden_process_options():
    return {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}


def reset_node_cache():
    """Forget detected Node locations and versions so Retry checks again."""
    with NODE_CACHE_LOCK:
        NODE_VERSIONS.clear()
        del SHELL_NODE[:]
        CACHE_GENERATION[0] += 1


def node_version(path):
    """Return (major, version text) for a Node executable, or (None, error)."""
    try:
        stat = os.stat(path)
    except OSError as error:
        return None, str(error)
    # Keyed by file identity so an in-place upgrade is noticed without Retry.
    key = (path, stat.st_mtime_ns, stat.st_size)
    with NODE_CACHE_LOCK:
        if key in NODE_VERSIONS:
            return NODE_VERSIONS[key]
    try:
        # Same cwd as the renderer, so asdf/Volta shims pick the same Node.
        completed = subprocess.run([path, '--version'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, timeout=VERSION_TIMEOUT_SECONDS,
                                   cwd=str(ROOT / 'renderer'), **hidden_process_options())
        text = completed.stdout.decode('utf-8', errors='replace').strip()
        match = re.match(r'v(\d+)\.\d+\.\d+', text)
        if completed.returncode == 0 and match:
            result = (int(match.group(1)), text)
        else:
            error = completed.stderr.decode('utf-8', errors='replace').strip()
            result = (None, (error or text or 'unexpected output from --version')[-300:])
    except subprocess.TimeoutExpired:
        result = (None, '--version did not finish within {} seconds'.format(VERSION_TIMEOUT_SECONDS))
    except OSError as error:
        result = (None, str(error))
    with NODE_CACHE_LOCK:
        NODE_VERSIONS[key] = result
    return result


def user_shell():
    shell = os.environ.get('SHELL')
    if not shell:
        try:
            import pwd
            shell = pwd.getpwuid(os.getuid()).pw_shell
        except (ImportError, KeyError, OSError):
            shell = None
    return shell or '/bin/sh'


def parse_shell_output(output):
    """Return the node path printed after our marker, ignoring startup-file noise."""
    lines = output.decode('utf-8', errors='replace').splitlines()
    markers = [index for index, line in enumerate(lines) if line.strip() == SHELL_MARKER]
    if not markers:
        return None
    for line in lines[markers[-1] + 1:]:
        line = line.strip()
        if line:
            return line if os.path.isabs(line) and os.path.isfile(line) else None
    return None


def kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except OSError:
        pass  # The group has already exited.


def login_shell_node():
    """Ask the user's shell once where node is; finds nvm, fnm, Volta, and asdf."""
    if os.name == 'nt':
        return None
    with SHELL_LOOKUP_LOCK:  # Concurrent previews share one lookup.
        with NODE_CACHE_LOCK:
            if SHELL_NODE:
                return SHELL_NODE[0]
            generation = CACHE_GENERATION[0]
        found = None
        try:
            # Output goes to a file, not a pipe: a background job started by a
            # startup file cannot hold it open, and we wait only for the shell.
            with tempfile.TemporaryFile() as output:
                # Login (-l) reads profile files; interactive (-i) also reads
                # ~/.zshrc and ~/.bashrc, where version managers usually install.
                process = subprocess.Popen(
                    [user_shell(), '-l', '-i', '-c', 'echo; echo ' + SHELL_MARKER + '; command -v node'],
                    stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                    start_new_session=True)
                try:
                    process.wait(timeout=SHELL_TIMEOUT_SECONDS)
                except subprocess.TimeoutExpired:
                    pass
                # Also stops anything the startup files left running in our session.
                kill_group(process)
                process.wait()
                output.seek(0)
                found = parse_shell_output(output.read())
        except OSError:
            pass
        with NODE_CACHE_LOCK:
            if CACHE_GENERATION[0] == generation:
                SHELL_NODE[:] = [found]
        return found


def windows_node_paths():
    # Sublime keeps the PATH it started with, so a Node installed while it is
    # open is invisible to which(); check the installer and Volta defaults.
    for variable, relative in (('ProgramFiles', 'nodejs\\node.exe'),
                               ('LOCALAPPDATA', 'Volta\\bin\\node.exe')):
        base = os.environ.get(variable)
        if base:
            yield os.path.join(base, relative)


def node_candidates():
    yield shutil.which('node')
    if os.name == 'nt':
        for path in windows_node_paths():
            if os.path.isfile(path):
                yield path
    else:
        for path in KNOWN_NODE_PATHS:
            if os.path.isfile(path):
                yield path
        yield login_shell_node()  # Lazy: only runs if nothing earlier qualified.


def node_command():
    """Resolve Node 18+: node_path, then PATH, known locations, login shell."""
    configured = setting('node_path', '') or ''
    if configured:
        # An explicit setting is authoritative; never silently use another Node.
        configured = os.path.expanduser(configured)
        if not os.path.isfile(configured):
            # Say why: a folder (e.g. the bin directory) is a common mistake.
            raise NodeSetupError('bad_path', configured,
                                 'a folder' if os.path.isdir(configured)
                                 else 'not a file' if os.path.exists(configured) else 'does not exist')
        major, detail = node_version(configured)
        if major is None:
            raise NodeSetupError('broken', configured, detail)
        if major < NODE_MINIMUM_MAJOR:
            raise NodeSetupError('too_old', configured, detail)
        return configured
    too_old = broken = None
    seen = set()
    for path in node_candidates():
        if not path or path in seen:
            continue
        seen.add(path)
        major, detail = node_version(path)
        if major is None:
            broken = broken or (path, detail)
        elif major >= NODE_MINIMUM_MAJOR:
            return path
        else:
            # Keep looking: e.g. an old distro /usr/bin/node beside a newer nvm install.
            too_old = too_old or (path, detail)
    if too_old:
        raise NodeSetupError('too_old', *too_old)
    if broken:
        raise NodeSetupError('broken', *broken)
    raise NodeSetupError('missing')


INSTALL_STEPS = {
    'osx': ['Download the macOS installer from nodejs.org and run it, or run '
            '<code>brew install node</code> if you use Homebrew.'],
    'windows': ['Download the Windows installer from nodejs.org and run it, then choose Retry.',
                'If you installed Node somewhere else and Retry cannot find it, set node_path to its '
                '<code>node.exe</code>, or restart Sublime Text so it sees the new PATH.'],
    'linux': ['Install the current LTS release from nodejs.org, or with a version manager such as nvm or fnm.',
              'The <code>nodejs</code> package from your distribution is often older than {}. '
              'Check with <code>node --version</code>.'.format(NODE_MINIMUM_MAJOR)],
}


def setup_guide(error, platform=None):
    """Return preview HTML explaining how to provide Node.js."""
    platform = platform or sublime.platform()
    path = html.escape(error.path)
    detail = html.escape(error.detail)
    problem = {
        'missing': 'Wiremark could not find Node.js on this computer.',
        'bad_path': {
            'a folder': 'Your <code>node_path</code> setting points to the folder <code>{}</code>. '
                        'Set it to the <code>node</code> executable itself.'.format(path),
            'not a file': 'Your <code>node_path</code> setting points to <code>{}</code>, '
                          'which is not a file.'.format(path),
        }.get(error.detail, 'Your <code>node_path</code> setting points to <code>{}</code>, '
                            'which does not exist.'.format(path)),
        'too_old': 'Wiremark found Node.js {} at <code>{}</code>, which is too old.'.format(detail, path),
        'broken': 'Wiremark found <code>{}</code> but could not run it: {}'.format(path, detail),
    }[error.kind]
    steps = INSTALL_STEPS.get(platform, INSTALL_STEPS['linux'])
    finder = 'where node' if platform == 'windows' else 'which node'
    return ''.join([
        '<div class="setup">',
        '<h3>Set up Node.js to see previews</h3>',
        '<p>Wiremark needs Node.js {} or newer to draw previews.</p>'.format(NODE_MINIMUM_MAJOR),
        '<p class="warning">{}</p>'.format(problem),
        '<p><b>To fix this:</b></p>',
        ''.join('<p>• {}</p>'.format(step) for step in steps),
        '<p>• If Node is already installed (for example with nvm, fnm, Volta, or asdf) but is not found, '
        'run <code>{}</code> in a terminal and set <code>node_path</code> to the path it prints.</p>'.format(finder),
        '<p>• Then choose Retry. You do not need to restart Sublime Text.</p>',
        '<p class="actions"><a href="subl:wiremark_download_node">Download Node.js</a>'
        '<a href="subl:wiremark_set_node_path">Set node_path</a>'
        '<a href="subl:wiremark_retry_node">Retry</a></p>',
        '<p class="note">Highlighting and autocomplete already work without Node.js.</p>',
        '</div>',
    ])


def run_renderer(request, state):
    if len(request.get('source', '').encode('utf-8')) > MAX_SOURCE_BYTES:
        raise ValueError('Each diagram must be at most 100,000 UTF-8 bytes.')
    if not RENDERER.is_file():
        raise ValueError('The bundled renderer (renderer/dist/render.mjs) is missing. Reinstall Wiremark.')
    node = node_command()
    payload = json.dumps(request, ensure_ascii=False).encode('utf-8')
    attempt = spawn_renderer([node, str(RENDERER)], payload, state)
    if attempt is None:
        return None
    returncode, output, errors = attempt
    if not output and crashed(returncode):
        # Early Node 18 releases on Apple Silicon intermittently crash in V8's
        # baseline WebAssembly compiler; retry once with it disabled.
        print('Wiremark: renderer crashed (exit code {}); retrying with --no-liftoff. {}'.format(
            returncode, errors.decode('utf-8', errors='replace').strip()[-500:]))
        attempt = spawn_renderer([node, '--no-liftoff', str(RENDERER)], payload, state)
        if attempt is None:
            return None
        returncode, output, errors = attempt
    try:
        result = json.loads(output.decode('utf-8'))
    except (ValueError, UnicodeError):
        detail = errors.decode('utf-8', errors='replace').strip()[-1500:]
        raise ValueError(detail or 'The renderer stopped without a response.')
    return result


def crashed(returncode):
    """True when the process died from a signal or a Windows exception, not an exit."""
    if os.name == 'nt':
        return returncode >= 0xC0000000
    return returncode < 0


def spawn_renderer(command, payload, state):
    """Run one render process; return (returncode, stdout, stderr), or None if closed."""
    options = {'stdin': subprocess.PIPE, 'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE,
               'cwd': str(ROOT / 'renderer')}
    options.update(hidden_process_options())
    with state.lock:
        if state.closed:
            return None
        process = subprocess.Popen(command, **options)
        state.process = process
    try:
        output, errors = process.communicate(payload, timeout=max(1, min(60, setting('render_timeout_seconds', 15))))
    except subprocess.TimeoutExpired:
        process.kill()
        process.communicate()
        raise ValueError('Rendering exceeded the time limit. Simplify this diagram or increase render_timeout_seconds.')
    finally:
        with state.lock:
            state.process = None
    with state.lock:
        if state.closed:
            return None  # close() killed it; do not retry or report.
    return process.returncode, output, errors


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
      .setup { max-width: 640px; } .setup h3 { margin: 4px 0 10px; }
      .setup .actions { margin: 14px 0; } .setup .actions a { padding: 4px 0; margin-right: 18px; }
      .setup .note { color: color(var(--foreground) alpha(0.7)); }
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
        self.node_tag = self.appearance_tag + '-node'
        self.node_settings = None
        self.observed_theme = None
        self.needs_node = False  # Showing the Node setup guide instead of diagrams.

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
        if self.node_settings is not None:
            self.node_settings.clear_on_change(self.node_tag)
        self.node_settings = sublime.load_settings(SETTINGS)
        self.node_settings.add_on_change(self.node_tag,
                                         lambda: sublime.set_timeout(self.wiremark_settings_changed, 50))

    def appearance_changed(self):
        if self.closed or not self.source.is_valid():
            return
        theme = preview_theme(self.source)
        if theme != self.observed_theme:
            self.observed_theme = theme
            self.schedule(0)

    def wiremark_settings_changed(self):
        # A hand-edited node_path fixes the preview while the guide shows.
        if not self.closed and self.needs_node:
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
                needs_node = False
                try:
                    sections, diagnostics, next_cache = self.render_job(job, cached)
                except NodeSetupError as error:
                    sections, diagnostics, next_cache = [setup_guide(error)], [], None
                    needs_node = True
                except Exception as error:
                    sections = ['<p class="error">{}</p>'.format(html.escape(str(error)))]
                    diagnostics, next_cache = [], None
                with self.lock:
                    if (not self.closed and generation == self.generation
                            and job[5] == self.cache_epoch and next_cache is not None):
                        self.cache = next_cache
                sublime.set_timeout(functools.partial(self.apply, generation, sections, diagnostics, needs_node))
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
            except NodeSetupError:
                raise  # One setup guide replaces the whole preview; see work().
            except Exception as error:
                sections.append('<p class="error">{}</p>'.format(html.escape(str(error))))
        return sections, diagnostics, next_cache

    def apply(self, generation, sections, diagnostics, needs_node=False):
        if self.closed or generation != self.generation or not sheet_exists(self.window, self.sheet):
            return
        self.sheet.set_contents(page(sections))
        self.needs_node = needs_node
        if not self.source.is_valid():
            return
        for severity in ('error', 'warning'):
            regions = [self.source.line(self.source.text_point(row, 0)) for row, level, _ in diagnostics if level == severity]
            self.source.add_regions('wiremark_' + severity, regions,
                                    'invalid' if severity == 'error' else 'comment', 'dot',
                                    sublime.DRAW_SQUIGGLY_UNDERLINE | sublime.DRAW_NO_FILL | sublime.DRAW_NO_OUTLINE)
        errors = sum(1 for _, level, _ in diagnostics if level == 'error')
        warnings = sum(1 for _, level, _ in diagnostics if level == 'warning')
        if self.needs_node:
            self.source.set_status('wiremark', 'Wiremark: preview needs Node.js {}+'.format(NODE_MINIMUM_MAJOR))
        else:
            self.source.set_status('wiremark', 'Wiremark: {} error(s), {} warning(s)'.format(
                errors, warnings) if diagnostics else 'Wiremark: preview up to date')

    def close(self, close_sheet=True):
        if self.closed:
            return
        self.closed = True
        for settings in self.appearance_settings:
            settings.clear_on_change(self.appearance_tag)
        self.appearance_settings = []
        if self.node_settings is not None:
            self.node_settings.clear_on_change(self.node_tag)
            self.node_settings = None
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


def recheck_node():
    """Forget cached Node detection and re-render every open preview."""
    reset_node_cache()
    for preview in list(PREVIEWS.values()):
        preview.invalidate_cache()
        preview.schedule(0)


class WiremarkRetryNodeCommand(sublime_plugin.WindowCommand):
    def run(self):
        recheck_node()


class WiremarkDownloadNodeCommand(sublime_plugin.WindowCommand):
    def run(self):
        webbrowser.open(NODE_DOWNLOAD_URL)


class WiremarkSetNodePathCommand(sublime_plugin.WindowCommand):
    def run(self):
        def done(value):
            preferences = sublime.load_settings(SETTINGS)
            preferences.set('node_path', value.strip())
            sublime.save_settings(SETTINGS)
            recheck_node()
        hint = 'C:\\Program Files\\nodejs\\node.exe' if sublime.platform() == 'windows' else '/usr/local/bin/node'
        self.window.show_input_panel('Path to Node.js {}+ (e.g. {}; empty = detect):'.format(NODE_MINIMUM_MAJOR, hint),
                                     setting('node_path', '') or '', done, None, None)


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
