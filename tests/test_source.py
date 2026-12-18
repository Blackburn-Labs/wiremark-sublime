import base64
import gzip
import unittest
from lib.source import blocks, diagnostic_rows, share_url


class SourceTests(unittest.TestCase):
    def test_standalone_is_not_trimmed(self):
        source = '\ufeffWireframe mobile\r\n  Typography "Caf\u00e9"\r\n'
        self.assertEqual(blocks(source)[0].source, source)

    def test_markdown_fences_and_line_mapping(self):
        text = '# Title\n\n```wireframe\nWireframe mobile\n  Button "Go"\n```\n\n~~~wiremark\nWireframe mobile\n~~~\n'
        first, second = blocks(text, True)
        self.assertEqual(first.start_line, 4)
        self.assertEqual(second.start_line, 9)
        self.assertEqual(text[first.start:first.end], first.source)
        self.assertEqual(diagnostic_rows([{'loc': {'line': 2}, 'message': 'bad'}], first), [(4, 'warning', 'bad')])

    def test_example_nested_inside_longer_fence_is_not_rendered(self):
        text = '````markdown\n```wireframe\nWireframe mobile\n```\n````\n'
        self.assertEqual(blocks(text, True), [])

    def test_closing_fence_must_match_type_and_length(self):
        text = '````wireframe\nWireframe mobile\n```\n~~~\n````\n'
        self.assertEqual(blocks(text, True)[0].source, 'Wireframe mobile\n```\n~~~\n')

    def test_unfinished_block_and_indented_fence(self):
        block = blocks('  ```wireframe\n  Wireframe mobile\n    Button "Go"', True)[0]
        self.assertEqual(block.source, 'Wireframe mobile\n  Button "Go"')
        self.assertTrue(block.contains(block.end))

    def test_unrelated_fences_and_inline_code_are_ignored(self):
        text = 'Use ```wireframe here.\n```python\nprint("hello")\n```\n'
        self.assertEqual(blocks(text, True), [])

    def test_share_roundtrip_preserves_unicode_and_line_endings(self):
        source = '\ufeffWireframe mobile\r\n  Typography "Caf\u00e9 \U0001f44b"\r\n'
        url = share_url(source)
        payload = url.split('v1.')[1]
        self.assertEqual(gzip.decompress(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4))).decode('utf-8'), source)

    def test_share_and_document_limits(self):
        with self.assertRaises(ValueError):
            share_url('\u00e9' * 50001)
        with self.assertRaises(ValueError):
            blocks('x' * 1000001)
        with self.assertRaises(ValueError):
            blocks('```wireframe\nWireframe mobile\n```\n' * 25, True)

    def test_unicode_separators_are_not_markdown_or_editor_line_breaks(self):
        for character in ('\u2028', '\u2029', '\x0c', '\x0b', '\x85', '\x1c'):
            text = 'Intro' + character + 'still intro\n\n```wireframe\nWireframe mobile\n```\n'
            block = blocks(text, True)[0]
            self.assertEqual(block.start_line, 4)
            self.assertEqual(text[block.start:block.end], block.source)
            self.assertEqual(blocks('Intro' + character + '```wireframe\nWireframe mobile', True), [])

    def test_diagnostics_without_locations_or_messages_are_safe(self):
        block = blocks('Wireframe mobile')[0]
        self.assertEqual(diagnostic_rows([{}, {'loc': None}, {'loc': {'line': 0}},
                                         {'loc': {'line': 'bad'}, 'severity': 'unknown'}], block),
                         [(0, 'warning', '')] * 4)
