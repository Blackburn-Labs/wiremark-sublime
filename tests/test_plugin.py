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
        self.callback = callback

    def clear_on_change(self, tag):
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

    def test_bundled_runtime_is_preferred_without_a_global_node(self):
        import tempfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            binary = root / 'runtime' / ('node.exe' if plugin.os.name == 'nt' else 'node')
            binary.parent.mkdir()
            binary.write_bytes(b'bundled-runtime')
            binary.chmod(0o644)
            with patch.object(plugin, 'ROOT', root), patch.object(plugin, 'setting', return_value=''), \
                 patch.object(plugin.shutil, 'which') as discover:
                self.assertEqual(plugin.node_command(), str(binary))
                discover.assert_not_called()
            if plugin.os.name != 'nt':
                self.assertTrue(plugin.os.access(str(binary), plugin.os.X_OK))
