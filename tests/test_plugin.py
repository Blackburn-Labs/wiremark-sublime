"""Exercise adapter behavior with minimal editor doubles and the real sidecar."""
import importlib
from pathlib import Path
import subprocess
import sys
import threading
import types
import unittest
from unittest.mock import patch


class Region:
    def __init__(self, a, b=None):
        self.a, self.b = a, a if b is None else b


class Settings(dict):
    def set(self, key, value):
        self[key] = value

    def add_on_change(self, tag, callback):
        self.__dict__.setdefault('callbacks', {})[tag] = callback
        self.callback = callback

    def clear_on_change(self, tag):
        self.__dict__.setdefault('callbacks', {}).pop(tag, None)
        self.callback = None

    def has(self, key):
        return key in self

    def erase(self, key):
        self.pop(key, None)

    def get(self, key, default=None):
        return super().get(key, default)


fake_sublime = types.ModuleType('sublime')
fake_sublime.Region = Region
fake_sublime.load_settings = lambda _: Settings()
fake_sublime.set_timeout = lambda callback, delay=0: callback()
fake_sublime.platform = lambda: 'osx'
fake_sublime.DRAW_SQUIGGLY_UNDERLINE = 1
fake_sublime.DRAW_NO_FILL = 2
fake_sublime.DRAW_NO_OUTLINE = 4
fake_plugin = types.ModuleType('sublime_plugin')
fake_plugin.WindowCommand = type('WindowCommand', (), {})
fake_plugin.EventListener = type('EventListener', (), {})
sys.modules['sublime'] = fake_sublime
sys.modules['sublime_plugin'] = fake_plugin
plugin = importlib.import_module('lib.plugin')
from lib.source import Block


class View:
    def __init__(self):
        self.regions = {}
        self.status = None
        self.background = '#ffffff'
        self.options = Settings()
        self.valid = True
        self.identifier = id(self)
        self.editor_window = None
        self.viewport_width = 600

    def settings(self):
        return self.options

    def style(self):
        return {'background': self.background}

    def id(self):
        return self.identifier

    def is_valid(self):
        return self.valid

    def window(self):
        return self.editor_window

    def viewport_extent(self):
        return (self.viewport_width, 800)

    def scope_name(self, point):
        return 'source.wiremark'

    def file_name(self):
        return '/tmp/<example>.wiremark'

    def text_point(self, row, col):
        return row

    def line(self, point):
        return point

    def add_regions(self, key, regions, *args):
        self.regions[key] = regions

    def erase_regions(self, key):
        self.regions.pop(key, None)

    def set_status(self, key, value):
        self.status = value

    def erase_status(self, key):
        self.status = None


class Sheet:
    def __init__(self):
        self.contents = ''

    def id(self):
        return 42

    def group(self):
        return 1

    def close(self):
        self.owner.items.remove(self)

    def set_contents(self, html):
        self.contents = html


class Window:
    def __init__(self, sheet):
        self.items = [sheet]
        sheet.owner = self
        self.layout_state = {'cols': [0, 0.5, 1], 'rows': [0, 1], 'cells': [[0, 0, 1, 1], [1, 0, 2, 1]]}
        self.open_views = []
        self.active = None
        self.measured_view = None

    def is_valid(self):
        return True

    def id(self):
        return 71

    def active_view(self):
        return self.active

    def active_view_in_group(self, group):
        return self.measured_view

    def views(self):
        return self.open_views

    def get_view_index(self, view):
        return (0, 0)

    def layout(self):
        return self.layout_state

    def set_layout(self, layout):
        self.layout_state = layout

    def sheets_in_group(self, group):
        return [s for s in self.items if s.group() == group]

    def sheets(self):
        return self.items

    def focus_view(self, view):
        pass


class PluginTests(unittest.TestCase):
    def state(self):
        sheet = Sheet()
        state = plugin.Preview(Window(sheet), View())
        state.sheet = sheet
        state.source.editor_window = state.window
        state.window.open_views = [state.source]
        state.window.active = state.source
        state.generation = 3
        return state

    def test_preview_html_keeps_controls_without_technical_subtitle(self):
        state = self.state()
        state.apply(3, ['<p>Diagram</p>'], [])
        self.assertIn('body { margin:', state.sheet.contents)
        self.assertNotIn('example', state.sheet.contents)
        self.assertNotIn('live PNG', state.sheet.contents)
        self.assertNotIn('Core 0.3.0', state.sheet.contents)
        self.assertIn('subl:wiremark_preview_menu', state.sheet.contents)
        self.assertEqual(state.sheet.contents.count('<a '), 1)
        self.assertIn('text-align: right', state.sheet.contents)
        self.assertIn('Diagram', state.sheet.contents)

    def test_an_older_render_cannot_overwrite_newer_source(self):
        state = self.state()
        state.apply(3, ['New result'], [])
        state.apply(2, ['Outdated result'], [(2, 'error', 'old')])
        self.assertIn('New result', state.sheet.contents)
        self.assertNotIn('Outdated', state.sheet.contents)
        self.assertEqual(state.source.regions['wiremark_error'], [])

    def test_result_for_a_closed_sheet_does_not_reopen_it(self):
        state = self.state()
        state.window.items.clear()
        state.apply(3, ['Must not appear'], [])
        self.assertEqual(state.sheet.contents, '')

    def test_warning_and_error_regions_are_mapped_and_cleared(self):
        state = self.state()
        state.apply(3, [], [(4, 'error', 'bad'), (8, 'warning', 'hidden child')])
        self.assertEqual(state.source.regions['wiremark_error'], [4])
        self.assertEqual(state.source.regions['wiremark_warning'], [8])
        self.assertIn('1 error(s), 1 warning(s)', state.source.status)
        state.apply(3, [], [])
        self.assertEqual(state.source.regions['wiremark_error'], [])
        self.assertEqual(state.source.regions['wiremark_warning'], [])

    def test_worker_coalesces_edits_and_only_publishes_the_newest(self):
        state = self.state()
        old, new = Block('old', 0, 3, 1), Block('new', 0, 3, 1)
        state.pending = (3, [old], 600, 'light', 1, 0)
        calls = []

        def render(request, preview):
            calls.append(request['source'])
            if request['source'] == 'old':
                preview.generation = 4
                preview.pending = (4, [new], 600, 'light', 1, 0)
            return {'ok': True, 'png': request['source'], 'width': 20, 'height': 10, 'diagnostics': []}

        with patch.object(plugin, 'run_renderer', side_effect=render):
            state.work()
        self.assertEqual(calls, ['old', 'new'])
        self.assertIn('base64,new', state.sheet.contents)
        self.assertNotIn('base64,old', state.sheet.contents)
        self.assertNotIn('<h3>', state.sheet.contents)
        self.assertNotIn('Diagram 1', state.sheet.contents)
        self.assertFalse(state.running)

    def test_real_subprocess_reports_a_syntax_error_without_crashing_worker(self):
        state = self.state()
        response = plugin.run_renderer({'source': 'Wireframe mobile\n  UnknownThing'}, state)
        self.assertFalse(response['ok'])
        self.assertEqual(response['diagnostics'][0]['loc']['line'], 2)

    def test_real_subprocess_renders_png(self):
        state = self.state()
        response = plugin.run_renderer({'source': 'Wireframe w=200 h=100\n  Typography "Hello"'}, state)
        self.assertTrue(response['ok'])
        self.assertTrue(response['png'].startswith('iVBOR'))

    def test_timeout_kills_and_reaps_renderer(self):
        state = self.state()
        process = unittest.mock.Mock()
        process.communicate.side_effect = [subprocess.TimeoutExpired('node', 15), (b'', b'')]
        with patch.object(plugin.subprocess, 'Popen', return_value=process):
            with self.assertRaisesRegex(ValueError, 'time limit'):
                plugin.run_renderer({'source': 'Wireframe mobile'}, state)
        process.kill.assert_called_once()
        self.assertEqual(process.communicate.call_count, 2)
        self.assertIsNone(state.process)

    def fake_process(self, returncode, output=b'', errors=b''):
        process = unittest.mock.Mock(returncode=returncode)
        process.communicate.return_value = (output, errors)
        return process

    def test_crashed_renderer_is_retried_once_without_liftoff(self):
        state = self.state()
        crashed = self.fake_process(-10, b'', b'')
        good = self.fake_process(0, b'{"ok": true, "png": "x"}')
        crashed.communicate.return_value = (b'', b'Bus error: 10')
        with patch.object(plugin, 'node_command', return_value='/n/node'), \
             patch.object(plugin.subprocess, 'Popen', side_effect=[crashed, good]) as popen, \
             patch('builtins.print') as console:
            self.assertTrue(plugin.run_renderer({'source': 'Wireframe mobile'}, state)['ok'])
        logged = console.call_args.args[0]
        self.assertIn('-10', logged)
        self.assertIn('Bus error: 10', logged)
        self.assertEqual(popen.call_args_list[0].args[0][1:2], [str(plugin.ROOT / 'renderer/dist/render.mjs')])
        self.assertEqual(popen.call_args_list[1].args[0][:2], ['/n/node', '--no-liftoff'])

    def test_reported_render_errors_and_repeated_crashes_are_not_retried_again(self):
        state = self.state()
        failed = self.fake_process(1, b'{"ok": false, "error": "bad"}')
        with patch.object(plugin, 'node_command', return_value='/n/node'), \
             patch.object(plugin.subprocess, 'Popen', return_value=failed) as popen:
            self.assertFalse(plugin.run_renderer({'source': 'x'}, state)['ok'])
            self.assertEqual(popen.call_count, 1)
        with patch.object(plugin, 'node_command', return_value='/n/node'), \
             patch.object(plugin.subprocess, 'Popen', return_value=self.fake_process(-10, b'', b'Bus error')) as popen, \
             patch('builtins.print'):
            with self.assertRaisesRegex(ValueError, 'Bus error'):
                plugin.run_renderer({'source': 'x'}, state)
            self.assertEqual(popen.call_count, 2)

    def test_only_signal_deaths_count_as_crashes(self):
        self.assertTrue(plugin.crashed(-10))
        self.assertFalse(plugin.crashed(0))
        self.assertFalse(plugin.crashed(1))
        self.assertFalse(plugin.crashed(3))
        with patch.object(plugin.os, 'name', 'nt'):
            self.assertTrue(plugin.crashed(0xC0000005))
            self.assertFalse(plugin.crashed(3))
            self.assertFalse(plugin.crashed(1))

    def test_non_signal_exit_without_output_is_not_retried(self):
        state = self.state()
        with patch.object(plugin, 'node_command', return_value='/n/node'), \
             patch.object(plugin.subprocess, 'Popen', return_value=self.fake_process(3, b'', b'boom')) as popen:
            with self.assertRaisesRegex(ValueError, 'boom'):
                plugin.run_renderer({'source': 'x'}, state)
        self.assertEqual(popen.call_count, 1)

    def test_render_killed_by_closing_the_preview_is_not_retried(self):
        state = self.state()
        process = self.fake_process(-9)
        def killed(*args, **kwargs):
            state.closed = True
            return (b'', b'')
        process.communicate.side_effect = killed
        with patch.object(plugin, 'node_command', return_value='/n/node'), \
             patch.object(plugin.subprocess, 'Popen', return_value=process) as popen:
            self.assertIsNone(plugin.run_renderer({'source': 'x'}, state))
            self.assertEqual(popen.call_count, 1)

    def test_closing_preview_cancels_work_and_clears_diagnostics(self):
        state = self.state()
        state.process = unittest.mock.Mock()
        state.process.poll.return_value = None
        state.pending = ('waiting',)
        state.close(False)
        self.assertTrue(state.closed)
        self.assertIsNone(state.pending)
        state.process.kill.assert_called_once()

    def test_close_does_not_kill_a_process_that_already_exited(self):
        state = self.state()
        state.process = unittest.mock.Mock()
        state.process.poll.return_value = 0
        state.close(False)
        state.process.kill.assert_not_called()

    def test_window_close_cancels_and_removes_preview(self):
        state = self.state()
        state.window.id = lambda: 98
        plugin.PREVIEWS[98] = state
        plugin.WiremarkEventListener().on_pre_close_window(state.window)
        self.assertTrue(state.closed)
        self.assertNotIn(98, plugin.PREVIEWS)

    def test_auto_theme_uses_editor_background(self):
        view = View()
        for color, expected in [('#ffffff', 'light'), ('#f8f8f8', 'light'),
                                ('#34404a', 'dark'), ('#000000', 'dark'),
                                ('#7f7f7f', 'dark'), ('#808080', 'light'),
                                ('#202020ff', 'dark'), ('#ffffffcc', 'light')]:
            view.background = color
            self.assertEqual(plugin.preview_theme(view), expected)

    def test_explicit_theme_overrides_editor_background(self):
        view = View()
        for choice in ('light', 'dark'):
            with patch.object(plugin, 'setting', return_value=choice):
                self.assertEqual(plugin.preview_theme(view), choice)

    def test_scheme_switch_rerenders_once_and_close_detaches_observers(self):
        state = self.state()
        state.observed_theme = 'light'
        state.watch_appearance()
        state.source.background = '#202020'
        with patch.object(state, 'schedule') as schedule:
            state.source.options.callback()
            state.source.options.callback()
            schedule.assert_called_once_with(0)
        self.assertEqual(state.observed_theme, 'dark')
        state.close(False)
        self.assertIsNone(state.source.options.callback)

    def test_forced_light_ignores_dark_editor_switch(self):
        state = self.state()
        state.observed_theme = 'light'
        state.source.background = '#202020'
        with patch.object(plugin, 'setting', return_value='light'), patch.object(state, 'schedule') as schedule:
            state.appearance_changed()
            schedule.assert_not_called()

    def test_manual_theme_and_return_to_auto_are_saved_and_rerender(self):
        preferences = Settings(preview_theme='auto')
        state = self.state()
        state.source.background = '#202020'
        state.observed_theme = 'dark'
        command = plugin.WiremarkSetPreviewThemeCommand()
        with patch.object(fake_sublime, 'load_settings', return_value=preferences), \
             patch.object(fake_sublime, 'save_settings', create=True) as save, \
             patch.dict(plugin.PREVIEWS, {99: state}, clear=True), \
             patch.object(state, 'schedule') as schedule:
            command.run(theme='light')
            self.assertEqual(plugin.preview_theme(state.source), 'light')
            command.run(theme='auto')
            self.assertEqual(plugin.preview_theme(state.source), 'dark')
            self.assertEqual(preferences['preview_theme'], 'auto')
            self.assertEqual(save.call_count, 2)
            self.assertEqual(schedule.call_count, 2)

    def test_color_menu_only_offers_the_opposite_and_applicable_default(self):
        for configured, background, opposite in [
            ('auto', '#ffffff', 'Dark'), ('auto', '#202020', 'Light'),
            ('light', '#202020', 'Dark'), ('dark', '#ffffff', 'Light'),
        ]:
            view = View()
            view.background = background
            command = plugin.WiremarkPreviewMenuCommand()
            command.window = unittest.mock.Mock()
            with patch.object(plugin, 'active_source', return_value=view), \
                 patch.object(plugin, 'setting', return_value=configured):
                command.run()
            labels, callback = command.window.show_quick_panel.call_args.args
            colors = [label for label in labels if label.startswith('Switch Color Mode')]
            expected = ['Switch Color Mode (' + opposite + ')']
            if configured != 'auto':
                expected.append('Switch Color Mode (Default)')
            self.assertEqual(colors, expected)
            callback(0)
            command.window.run_command.assert_called_with(
                'wiremark_set_preview_theme', {'theme': opposite.lower()})

    def test_missing_sheet_stops_renders_and_clears_observers_and_marks(self):
        state = self.state()
        state.watch_appearance()
        state.source.regions['wiremark_error'] = [1]
        state.source.status = 'old error'
        state.window.items.clear()  # No close_file command is delivered.
        with patch.dict(plugin.PREVIEWS, {state.window.id(): state}, clear=True), \
             patch.object(plugin, 'run_renderer') as renderer:
            state.snapshot(state.generation)
            state.schedule(0)
            renderer.assert_not_called()
            self.assertNotIn(state.window.id(), plugin.PREVIEWS)
        self.assertTrue(state.closed)
        self.assertIsNone(state.source.options.callback)
        self.assertIsNone(state.source.status)
        self.assertNotIn('wiremark_error', state.source.regions)

    def test_close_by_index_restores_owned_layout_without_waiting_for_an_edit(self):
        state = self.state()
        state.created_layout = state.window.layout()
        state.original_layout = {'cols': [0, 1], 'rows': [0, 1], 'cells': [[0, 0, 1, 1]]}
        state.window.items.clear()
        with patch.dict(plugin.PREVIEWS, {state.window.id(): state}, clear=True):
            plugin.WiremarkEventListener().on_post_window_command(state.window, 'close_by_index', {})
        self.assertTrue(state.closed)
        self.assertEqual(state.window.layout(), state.original_layout)

    def test_uneven_panes_use_preview_group_proportions(self):
        state = self.state()
        state.window.layout_state['cols'] = [0, 0.75, 1]
        self.assertLess(state.available_width(), 200)
        state.window.layout_state['cols'] = [0, 0.25, 1]
        self.assertGreater(state.available_width(), 1500)
        state.window.measured_view = View()
        state.window.measured_view.viewport_width = 350
        self.assertLess(state.available_width(), 350)
        self.assertGreater(state.available_width(), 300)

    def test_malformed_diagnostics_keep_image_and_use_one_location_and_severity(self):
        state = self.state()
        block = Block('source', 20, 26, 10)
        state.pending = (3, [block], 600, 'light', 1, 0)
        response = {'ok': True, 'png': 'image', 'width': 20, 'height': 10,
                    'diagnostics': [{'loc': {'line': 0}, 'severity': 'error'},
                                    {'loc': None, 'message': '<warning>'}]}
        with patch.object(plugin, 'run_renderer', return_value=response):
            state.work()
        self.assertIn('base64,image', state.sheet.contents)
        self.assertIn('class="error">Line 10:', state.sheet.contents)
        self.assertIn('class="warning">Line 10: &lt;warning&gt;', state.sheet.contents)
        self.assertEqual(state.source.regions['wiremark_error'], [9])
        self.assertEqual(state.source.regions['wiremark_warning'], [9])

    def test_refresh_during_render_cannot_reuse_that_inflight_result(self):
        state = self.state()
        block = Block('source', 0, 6, 1)
        state.pending = (3, [block], 600, 'light', 1, 0)
        calls = []
        def render(request, preview):
            calls.append(request['source'])
            if len(calls) == 1:
                preview.invalidate_cache()
                preview.generation = 4
                preview.pending = (4, [block], 600, 'light', 1, preview.cache_epoch)
            return {'ok': True, 'png': str(len(calls)), 'width': 20, 'height': 10, 'diagnostics': []}
        with patch.object(plugin, 'run_renderer', side_effect=render):
            state.work()
        self.assertEqual(len(calls), 2)
        self.assertIn('base64,2', state.sheet.contents)

    def test_worker_recovers_after_unexpected_job_failure(self):
        state = self.state()
        block = Block('source', 0, 6, 1)
        job = (3, [block], 600, 'light', 1, 0)
        state.pending = job
        state.running = True
        with patch.object(state, 'render_job', side_effect=RuntimeError('Unexpected failure')):
            state.work()
        self.assertFalse(state.running)
        self.assertIn('Unexpected failure', state.sheet.contents)
        state.pending = job
        with patch.object(state, 'render_job', return_value=(['Recovered'], [], {})):
            state.work()
        self.assertIn('Recovered', state.sheet.contents)

    def test_activated_source_rebinds_observers_and_clears_old_marks(self):
        state = self.state()
        state.watch_appearance()
        old = state.source
        old.regions['wiremark_warning'] = [3]
        new = View()
        new.editor_window = state.window
        with patch.dict(plugin.PREVIEWS, {state.window.id(): state}, clear=True), \
             patch.object(plugin, 'configure_view'), patch.object(state, 'schedule'):
            plugin.WiremarkEventListener().on_activated(new)
        self.assertIs(state.source, new)
        self.assertIsNone(old.options.callback)
        self.assertNotIn('wiremark_warning', old.regions)
        self.assertTrue(callable(new.options.callback))

    def test_closing_one_source_follows_another_and_last_source_closes_preview(self):
        state = self.state()
        old = state.source
        new = View()
        new.editor_window = state.window
        state.window.open_views = [new]
        state.window.active = new
        with patch.dict(plugin.PREVIEWS, {state.window.id(): state}, clear=True), \
             patch.object(state, 'schedule'):
            plugin.WiremarkEventListener().on_pre_close(old)
            self.assertIs(state.source, new)
            self.assertFalse(state.closed)
            state.window.open_views = []
            state.window.active = None
            plugin.WiremarkEventListener().on_pre_close(new)
            self.assertTrue(state.closed)
            self.assertNotIn(state.window.id(), plugin.PREVIEWS)

    def test_reopening_missing_preview_uses_the_current_source(self):
        old = self.state()
        old.window.items.clear()
        current = View()
        current.editor_window = old.window
        old.window.active = current
        replacement = unittest.mock.Mock()
        with patch.dict(plugin.PREVIEWS, {old.window.id(): old}, clear=True), \
             patch.object(plugin, 'configure_view'), \
             patch.object(plugin, 'Preview', return_value=replacement) as constructor:
            self.assertIs(plugin.ensure_preview(old.window), replacement)
        constructor.assert_called_once_with(old.window, current)
        replacement.show.assert_called_once()

    def test_oversized_unicode_is_rejected_before_a_subprocess_starts(self):
        state = self.state()
        with patch.object(plugin.subprocess, 'Popen') as process:
            with self.assertRaisesRegex(ValueError, '100,000'):
                plugin.run_renderer({'source': '\u00e9' * 50001}, state)
            process.assert_not_called()

    def test_indentation_preferences_are_not_forced_on_activation(self):
        view = View()
        view.options.update(tab_size=4, translate_tabs_to_spaces=False)
        plugin.configure_view(view)
        plugin.configure_view(view)
        self.assertEqual(view.options['tab_size'], 4)
        self.assertFalse(view.options['translate_tabs_to_spaces'])

    def test_first_typed_fence_is_configured_without_reactivation(self):
        for line in ('```wireframe', '~~~~wiremark', '```wireframe\tinfo'):
            view = View()
            view.options['syntax'] = plugin.MARKDOWN_SYNTAX
            view.sel = lambda: [unittest.mock.Mock(begin=lambda: 0)]
            view.substr = lambda region: line
            with patch.object(plugin, 'configure_view') as configure:
                plugin.WiremarkEventListener().on_modified(view)
                configure.assert_called_once_with(view)


POSIX_ONLY = unittest.skipIf(plugin.os.name == 'nt', 'POSIX shells and install locations')


class NodeDetectionTests(unittest.TestCase):
    """node_path, then PATH, known locations, and a cached login-shell lookup."""

    def setUp(self):
        plugin.reset_node_cache()
        self.addCleanup(plugin.reset_node_cache)

    def detect(self, node_path='', which=None, files=(), shell=None, versions=None):
        versions = versions or {}
        lookups = []

        def login_shell():
            lookups.append(True)
            return shell
        with patch.object(plugin, 'setting', side_effect=lambda name, default=None: node_path if name == 'node_path' else default), \
             patch.object(plugin.shutil, 'which', return_value=which), \
             patch.object(plugin.os.path, 'isfile', side_effect=lambda path: path in files), \
             patch.object(plugin, 'login_shell_node', side_effect=login_shell), \
             patch.object(plugin, 'node_version', side_effect=lambda path: versions.get(path, (None, 'not found'))):
            try:
                return plugin.node_command(), lookups
            except plugin.NodeSetupError as error:
                return error, lookups

    def test_configured_node_path_wins_and_skips_discovery(self):
        found, lookups = self.detect('/custom/node', which='/path/node', files={'/custom/node'},
                                     versions={'/custom/node': (20, 'v20.1.0'), '/path/node': (22, 'v22.0.0')})
        self.assertEqual(found, '/custom/node')
        self.assertEqual(lookups, [])

    def test_missing_node_path_file_is_reported_without_falling_back(self):
        error, _ = self.detect('/gone/node', which='/path/node', versions={'/path/node': (22, 'v22.0.0')})
        self.assertEqual(error.kind, 'bad_path')
        self.assertEqual(error.path, '/gone/node')

    def test_node_path_that_is_a_folder_or_not_a_file_says_so(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            cases = [(temp, 'a folder')]
            if hasattr(plugin.os, 'mkfifo'):
                fifo = plugin.os.path.join(temp, 'fifo')
                plugin.os.mkfifo(fifo)
                cases.append((fifo, 'not a file'))
            cases.append((plugin.os.path.join(temp, 'missing'), 'does not exist'))
            for path, detail in cases:
                with patch.object(plugin, 'setting', side_effect=lambda name, default=None: path if name == 'node_path' else default):
                    with self.assertRaises(plugin.NodeSetupError) as caught:
                        plugin.node_command()
                self.assertEqual((caught.exception.kind, caught.exception.detail), ('bad_path', detail))
        folder = plugin.setup_guide(plugin.NodeSetupError('bad_path', '/usr/local/bin', 'a folder'), 'osx')
        self.assertIn('points to the folder <code>/usr/local/bin</code>', folder)
        self.assertNotIn('does not exist', folder)
        self.assertIn('which is not a file', plugin.setup_guide(plugin.NodeSetupError('bad_path', '/x', 'not a file'), 'osx'))
        self.assertIn('which does not exist', plugin.setup_guide(plugin.NodeSetupError('bad_path', '/x', 'does not exist'), 'osx'))

    def test_leftover_bundled_runtime_from_0_1_is_never_used(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            runtime = Path(temp) / 'runtime' / ('node.exe' if plugin.os.name == 'nt' else 'node')
            runtime.parent.mkdir()
            runtime.write_text('#!/bin/sh\necho v24.0.0\n')
            runtime.chmod(0o755)
            # Real file system: only discovery outside the package is disabled.
            with patch.object(plugin, 'ROOT', Path(temp)), \
                 patch.object(plugin, 'setting', return_value=''), \
                 patch.object(plugin.shutil, 'which', return_value=None), \
                 patch.object(plugin, 'KNOWN_NODE_PATHS', ()), \
                 patch.object(plugin, 'windows_node_paths', return_value=[]), \
                 patch.object(plugin, 'login_shell_node', return_value=None):
                with self.assertRaises(plugin.NodeSetupError) as caught:
                    plugin.node_command()
        self.assertEqual(caught.exception.kind, 'missing')

    def test_too_old_node_path_is_reported_without_falling_back(self):
        error, _ = self.detect('/old/node', which='/path/node', files={'/old/node'},
                               versions={'/old/node': (16, 'v16.20.0'), '/path/node': (22, 'v22.0.0')})
        self.assertEqual((error.kind, error.detail), ('too_old', 'v16.20.0'))

    def test_unrunnable_node_path_is_reported(self):
        error, _ = self.detect('/bad/node', files={'/bad/node'}, versions={'/bad/node': (None, 'Permission denied')})
        self.assertEqual((error.kind, error.detail), ('broken', 'Permission denied'))

    def test_path_is_used_before_known_locations_and_login_shell(self):
        found, lookups = self.detect(which='/path/node', files={'/usr/local/bin/node'}, shell='/shell/node',
                                     versions={'/path/node': (18, 'v18.0.0'), '/usr/local/bin/node': (22, 'v22.0.0')})
        self.assertEqual(found, '/path/node')
        self.assertEqual(lookups, [])

    @POSIX_ONLY
    def test_known_locations_are_checked_in_order_before_login_shell(self):
        versions = {path: (20, 'v20.0.0') for path in plugin.KNOWN_NODE_PATHS}
        found, lookups = self.detect(files=set(plugin.KNOWN_NODE_PATHS[1:]), shell='/shell/node', versions=versions)
        self.assertEqual(found, '/usr/local/bin/node')
        self.assertEqual(lookups, [])
        self.assertEqual(plugin.KNOWN_NODE_PATHS, ('/opt/homebrew/bin/node', '/usr/local/bin/node', '/usr/bin/node'))

    @POSIX_ONLY
    def test_login_shell_is_the_last_resort(self):
        found, lookups = self.detect(shell='/home/me/.nvm/versions/node/v20.0.0/bin/node',
                                     versions={'/home/me/.nvm/versions/node/v20.0.0/bin/node': (20, 'v20.0.0')})
        self.assertEqual(found, '/home/me/.nvm/versions/node/v20.0.0/bin/node')
        self.assertEqual(lookups, [True])

    @POSIX_ONLY
    def test_old_system_node_falls_through_to_a_newer_login_shell_node(self):
        found, _ = self.detect(files={'/usr/bin/node'}, shell='/nvm/node',
                               versions={'/usr/bin/node': (12, 'v12.22.9'), '/nvm/node': (20, 'v20.0.0')})
        self.assertEqual(found, '/nvm/node')

    def test_only_old_node_reports_too_old_with_its_version(self):
        error, _ = self.detect(which='/usr/bin/node', versions={'/usr/bin/node': (16, 'v16.20.0')})
        self.assertEqual((error.kind, error.path, error.detail), ('too_old', '/usr/bin/node', 'v16.20.0'))
        self.assertIn('too old', str(error))

    def test_nothing_found_reports_missing(self):
        error, _ = self.detect()
        self.assertEqual(error.kind, 'missing')

    def test_login_shell_is_skipped_on_windows(self):
        with patch.object(plugin.os, 'name', 'nt'), patch.object(plugin.subprocess, 'Popen') as popen:
            self.assertIsNone(plugin.login_shell_node())
            popen.assert_not_called()

    def test_shell_output_is_read_only_after_the_marker(self):
        marker = plugin.SHELL_MARKER.encode()
        with patch.object(plugin.os.path, 'isfile', side_effect=lambda path: path in ('/real/node', '/etc/motd')):
            parse = plugin.parse_shell_output
            self.assertEqual(parse(b'/etc/motd\nWelcome\n\n' + marker + b'\n/real/node\n'), '/real/node')
            self.assertIsNone(parse(b'/etc/motd\n/real/node\n'))  # No marker: never guess.
            self.assertIsNone(parse(b'\n' + marker + b'\nnode: aliased to lazy_nvm\n'))
            self.assertIsNone(parse(b'\n' + marker + b'\n'))
            self.assertEqual(parse(marker + b'\n/x\n' + marker + b'\n/real/node\n'), '/real/node')

    def fake_shell(self, temp, body):
        """A $SHELL that runs startup-file `body`, then the -c command like a real shell."""
        bin_dir = Path(temp) / 'bin'
        bin_dir.mkdir(exist_ok=True)
        node = bin_dir / 'node'
        node.write_text('#!/bin/sh\necho v20.0.0\n')
        node.chmod(0o755)
        calls = Path(temp) / 'calls'
        shell = Path(temp) / 'shell'
        shell.write_text('#!/bin/sh\necho call >> "{}"\nPATH="{}:$PATH"\n{}\n'
                         'for last; do :; done\neval "$last"\n'.format(calls, bin_dir, body))
        shell.chmod(0o755)
        return str(shell), str(node), calls

    @POSIX_ONLY
    def test_real_login_shell_lookup_ignores_banners_and_is_cached_until_reset(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            shell, node, calls = self.fake_shell(temp, 'echo "motd: /etc/hosts"')
            with patch.dict(plugin.os.environ, {'SHELL': shell}):
                self.assertEqual(plugin.login_shell_node(), node)
                self.assertEqual(plugin.login_shell_node(), node)
                self.assertEqual(calls.read_text().count('call'), 1)
                plugin.reset_node_cache()
                self.assertEqual(plugin.login_shell_node(), node)
                self.assertEqual(calls.read_text().count('call'), 2)

    @POSIX_ONLY
    def test_real_background_job_in_a_startup_file_does_not_block_or_lose_the_path(self):
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as temp:
            shell, node, _ = self.fake_shell(temp, '( sleep 30 ) &')
            started = time.monotonic()
            with patch.dict(plugin.os.environ, {'SHELL': shell}):
                self.assertEqual(plugin.login_shell_node(), node)
            self.assertLess(time.monotonic() - started, 3)

    @POSIX_ONLY
    def test_real_shell_that_hangs_after_printing_keeps_the_path(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            shell, node, _ = self.fake_shell(temp, '')
            Path(shell).write_text(Path(shell).read_text() + 'sleep 30\n')
            # Not shorter: macOS scans a new executable on first launch (~0.15s+).
            with patch.dict(plugin.os.environ, {'SHELL': shell}), \
                 patch.object(plugin, 'SHELL_TIMEOUT_SECONDS', 2):
                self.assertEqual(plugin.login_shell_node(), node)

    @POSIX_ONLY
    def test_real_login_shell_lookup_with_a_hanging_startup_file_is_bounded(self):
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as temp:
            shell, _, _ = self.fake_shell(temp, 'sleep 30 &\nsleep 30')
            started = time.monotonic()
            with patch.dict(plugin.os.environ, {'SHELL': shell}), \
                 patch.object(plugin, 'SHELL_TIMEOUT_SECONDS', 0.5):
                self.assertIsNone(plugin.login_shell_node())
            self.assertLess(time.monotonic() - started, 5)
            self.assertEqual(plugin.SHELL_NODE, [None])

    @POSIX_ONLY
    def test_reset_during_a_lookup_discards_its_stale_result(self):
        import tempfile
        real_popen = plugin.subprocess.Popen

        def popen(*args, **kwargs):
            plugin.reset_node_cache()  # Retry clicked while the shell runs.
            return real_popen(*args, **kwargs)
        with tempfile.TemporaryDirectory() as temp:
            shell, node, _ = self.fake_shell(temp, '')
            with patch.dict(plugin.os.environ, {'SHELL': shell}), \
                 patch.object(plugin.subprocess, 'Popen', side_effect=popen):
                self.assertEqual(plugin.login_shell_node(), node)
        self.assertEqual(plugin.SHELL_NODE, [])

    @POSIX_ONLY
    def test_unset_shell_falls_back_to_the_account_shell(self):
        import pwd
        environment = {key: value for key, value in plugin.os.environ.items() if key != 'SHELL'}
        with patch.dict(plugin.os.environ, environment, clear=True), \
             patch.object(plugin.subprocess, 'Popen', side_effect=OSError('stop')) as popen:
            plugin.login_shell_node()
        self.assertEqual(popen.call_args.args[0][0], pwd.getpwuid(plugin.os.getuid()).pw_shell)
        self.assertEqual(popen.call_args.args[0][1:4], ['-l', '-i', '-c'])

    def test_windows_checks_installer_and_volta_locations_after_path(self):
        program_files = plugin.os.path.join('C:\\Program Files', 'nodejs\\node.exe')
        volta = plugin.os.path.join('C:\\Users\\me\\AppData\\Local', 'Volta\\bin\\node.exe')
        environment = {'ProgramFiles': 'C:\\Program Files', 'LOCALAPPDATA': 'C:\\Users\\me\\AppData\\Local'}
        with patch.object(plugin.os, 'name', 'nt'), patch.dict(plugin.os.environ, environment):
            found, lookups = self.detect(files={program_files, volta},
                                         versions={program_files: (16, 'v16.0.0'), volta: (20, 'v20.0.0')})
            self.assertEqual(found, volta)
            found, _ = self.detect(which='C:\\bin\\node.exe', files={program_files},
                                   versions={'C:\\bin\\node.exe': (22, 'v22.0.0'), program_files: (20, 'v20.0.0')})
            self.assertEqual(found, 'C:\\bin\\node.exe')
        self.assertEqual(lookups, [])

    def completed(self, stdout=b'', returncode=0, stderr=b''):
        return subprocess.CompletedProcess([], returncode, stdout, stderr)

    def test_version_is_parsed_and_cached_per_path_until_reset(self):
        with patch.object(plugin.os, 'stat', return_value=unittest.mock.Mock(st_mtime_ns=1, st_size=2)), \
             patch.object(plugin.subprocess, 'run', return_value=self.completed(b'v18.19.1\n')) as run:
            self.assertEqual(plugin.node_version('/a/node'), (18, 'v18.19.1'))
            self.assertEqual(plugin.node_version('/a/node'), (18, 'v18.19.1'))
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], ['/a/node', '--version'])
            self.assertEqual(run.call_args.kwargs['timeout'], plugin.VERSION_TIMEOUT_SECONDS)
            self.assertEqual(run.call_args.kwargs['cwd'], str(plugin.ROOT / 'renderer'))
            plugin.node_version('/b/node')
            self.assertEqual(run.call_count, 2)
            plugin.reset_node_cache()
            plugin.node_version('/a/node')
            self.assertEqual(run.call_count, 3)

    def test_replaced_executable_is_checked_again(self):
        stats = [unittest.mock.Mock(st_mtime_ns=1, st_size=2), unittest.mock.Mock(st_mtime_ns=5, st_size=2)]
        with patch.object(plugin.os, 'stat', side_effect=stats), \
             patch.object(plugin.subprocess, 'run', side_effect=[self.completed(b'v16.0.0'), self.completed(b'v20.0.0')]):
            self.assertEqual(plugin.node_version('/a/node')[0], 16)
            self.assertEqual(plugin.node_version('/a/node')[0], 20)

    def test_unusable_version_output_is_an_error(self):
        cases = [self.completed(b'hello'), self.completed(b'', 1, b'bad CPU type'),
                 subprocess.TimeoutExpired('node', 5), PermissionError('Permission denied')]
        for outcome in cases:
            plugin.reset_node_cache()
            kwargs = {'side_effect': outcome} if isinstance(outcome, Exception) else {'return_value': outcome}
            with patch.object(plugin.os, 'stat', return_value=unittest.mock.Mock(st_mtime_ns=1, st_size=2)), \
                 patch.object(plugin.subprocess, 'run', **kwargs):
                major, detail = plugin.node_version('/a/node')
            self.assertIsNone(major)
            self.assertTrue(detail)

    def test_version_check_against_the_real_node(self):
        node = plugin.shutil.which('node')
        if not node:
            self.skipTest('Node.js is not installed')
        major, text = plugin.node_version(node)
        self.assertGreaterEqual(major, plugin.NODE_MINIMUM_MAJOR, text)

    @POSIX_ONLY
    def test_real_too_old_executable_is_detected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            node = Path(temp) / 'node'
            node.write_text('#!/bin/sh\necho v16.20.2\n')
            node.chmod(0o755)
            with patch.object(plugin, 'setting', side_effect=lambda name, default=None: str(node) if name == 'node_path' else default):
                with self.assertRaises(plugin.NodeSetupError) as caught:
                    plugin.node_command()
        self.assertEqual((caught.exception.kind, caught.exception.detail), ('too_old', 'v16.20.2'))


class SetupGuideTests(unittest.TestCase):
    def setUp(self):
        plugin.reset_node_cache()
        self.addCleanup(plugin.reset_node_cache)

    def test_guide_explains_the_requirement_and_offers_the_three_actions(self):
        for kind in ('missing', 'bad_path', 'too_old', 'broken'):
            for platform in ('osx', 'windows', 'linux'):
                guide = plugin.setup_guide(plugin.NodeSetupError(kind, '/x/node', 'v16.0.0'), platform)
                self.assertIn('Wiremark needs Node.js 18 or newer to draw previews', guide)
                self.assertIn('href="subl:wiremark_download_node"', guide)
                self.assertIn('href="subl:wiremark_set_node_path"', guide)
                self.assertIn('href="subl:wiremark_retry_node"', guide)
                self.assertIn('Highlighting and autocomplete already work', guide)
                self.assertIn('which node' if platform != 'windows' else 'where node', guide)

    def test_guide_describes_each_problem(self):
        self.assertIn('could not find Node.js', plugin.setup_guide(plugin.NodeSetupError('missing'), 'osx'))
        self.assertIn('does not exist', plugin.setup_guide(plugin.NodeSetupError('bad_path', '/x'), 'osx'))
        old = plugin.setup_guide(plugin.NodeSetupError('too_old', '/usr/bin/node', 'v12.22.9'), 'linux')
        self.assertIn('v12.22.9', old)
        self.assertIn('too old', old)

    def test_guide_has_os_specific_install_steps(self):
        error = plugin.NodeSetupError('missing')
        self.assertIn('brew install node', plugin.setup_guide(error, 'osx'))
        self.assertIn('Windows installer', plugin.setup_guide(error, 'windows'))
        linux = plugin.setup_guide(error, 'linux')
        self.assertIn('distribution is often older than 18', linux)

    def test_guide_escapes_paths_and_errors(self):
        guide = plugin.setup_guide(plugin.NodeSetupError('broken', '/a<i>/node', '<script>'), 'osx')
        self.assertNotIn('<i>', guide)
        self.assertNotIn('<script>', guide)
        self.assertIn('/a&lt;i&gt;/node', guide)

    def test_missing_node_shows_one_guide_instead_of_errors_and_no_popup(self):
        state = PluginTests.state(None)
        state.pending = (3, [Block('a', 0, 1, 1), Block('b', 2, 3, 3)], 600, 'light', 1, 0)
        error_message = unittest.mock.Mock()
        with patch.object(plugin, 'node_command', side_effect=plugin.NodeSetupError('missing')), \
             patch.object(plugin, 'ROOT', Path(__file__).parent.parent), \
             patch.object(fake_sublime, 'error_message', error_message, create=True), \
             patch.object(plugin.subprocess, 'Popen') as popen:
            state.work()
            popen.assert_not_called()
        error_message.assert_not_called()
        self.assertEqual(state.sheet.contents.count('class="setup"'), 1)
        self.assertNotIn('class="error"', state.sheet.contents)
        self.assertIn('subl:wiremark_preview_menu', state.sheet.contents)
        self.assertIn('needs Node.js 18+', state.source.status)
        self.assertTrue(state.needs_node)
        self.assertEqual(state.cache, {})

    def test_retry_rechecks_without_restart_and_renders(self):
        state = PluginTests.state(None)
        plugin.NODE_VERSIONS[('/x', 1, 1)] = (None, 'stale')
        plugin.SHELL_NODE[:] = [None]
        state.cache = {'old': 'result'}
        epoch = state.cache_epoch
        with patch.dict(plugin.PREVIEWS, {state.window.id(): state}, clear=True), \
             patch.object(state, 'schedule') as schedule:
            plugin.WiremarkRetryNodeCommand().run()
        self.assertEqual(plugin.NODE_VERSIONS, {})
        self.assertEqual(plugin.SHELL_NODE, [])
        self.assertEqual(state.cache, {})
        self.assertGreater(state.cache_epoch, epoch)
        schedule.assert_called_once_with(0)

    def test_retry_after_installing_node_replaces_the_guide_with_the_diagram(self):
        state = PluginTests.state(None)
        job = (3, [Block('Wireframe mobile', 0, 1, 1)], 600, 'light', 1, 0)
        state.pending = job
        with patch.object(plugin, 'node_command', side_effect=plugin.NodeSetupError('missing')):
            state.work()
        self.assertTrue(state.needs_node)
        state.pending = job
        state.work()  # Real Node and renderer.
        self.assertIn('data:image/png;base64,', state.sheet.contents)
        self.assertNotIn('class="setup"', state.sheet.contents)
        self.assertFalse(state.needs_node)
        self.assertIn('up to date', state.source.status)

    def test_only_wiremark_settings_changes_recheck_while_the_guide_is_shown(self):
        state = PluginTests.state(None)
        wiremark, preferences = Settings(), Settings()
        state.observed_theme = plugin.preview_theme(state.source)
        with patch.object(fake_sublime, 'load_settings',
                          side_effect=lambda name: wiremark if name == plugin.SETTINGS else preferences):
            state.watch_appearance()
        node_callback = wiremark.callbacks[state.node_tag]
        with patch.object(state, 'schedule') as schedule:
            node_callback()
            schedule.assert_not_called()
            state.needs_node = True
            state.appearance_changed()  # Preferences or view settings: theme unchanged.
            preferences.callbacks[state.appearance_tag]()
            state.source.options.callbacks[state.appearance_tag]()
            schedule.assert_not_called()
            node_callback()
            schedule.assert_called_once_with(0)
        state.close(False)
        self.assertNotIn(state.node_tag, wiremark.callbacks)

    def test_set_node_path_saves_the_setting_and_rechecks(self):
        preferences = Settings(node_path='')
        command = plugin.WiremarkSetNodePathCommand()
        command.window = unittest.mock.Mock()
        with patch.object(fake_sublime, 'load_settings', return_value=preferences), \
             patch.object(fake_sublime, 'save_settings', create=True) as save, \
             patch.object(plugin, 'recheck_node') as recheck:
            command.run()
            done = command.window.show_input_panel.call_args.args[2]
            done('  /usr/local/bin/node  ')
        self.assertEqual(preferences['node_path'], '/usr/local/bin/node')
        save.assert_called_once()
        recheck.assert_called_once()

    def test_download_opens_nodejs_org(self):
        with patch.object(plugin.webbrowser, 'open') as browser:
            plugin.WiremarkDownloadNodeCommand().run()
        browser.assert_called_once_with('https://nodejs.org/en/download')

    def test_highlighting_completion_and_startup_never_look_for_node(self):
        view = View()
        text = 'Wireframe mobile\n  Butt'
        view.substr = lambda region: text[region.a:region.b]
        view.size = lambda: len(text)
        view.sel = lambda: [unittest.mock.Mock(begin=lambda: len(text))]
        view.line = lambda point: unittest.mock.Mock(begin=lambda: 17)
        window = unittest.mock.Mock()
        window.id.return_value = 12345
        view.editor_window = window
        listener = plugin.WiremarkEventListener()
        with patch.object(plugin, 'node_command') as node, \
             patch.object(fake_sublime, 'INHIBIT_WORD_COMPLETIONS', 8, create=True), \
             patch.object(fake_sublime, 'INHIBIT_EXPLICIT_COMPLETIONS', 16, create=True), \
             patch.object(plugin.subprocess, 'Popen') as popen, \
             patch.object(plugin.subprocess, 'run') as run, \
             patch.dict(plugin.PREVIEWS, {}, clear=True):
            listener.on_load(view)
            listener.on_activated(view)
            listener.on_modified(view)
            completions = listener.on_query_completions(view, 'Butt', [len(text)])
            self.assertIn('Button', [value for _, value in completions[0]])
            plugin.configure_view(view)
            node.assert_not_called()
            popen.assert_not_called()
            run.assert_not_called()
