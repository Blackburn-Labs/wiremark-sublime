import unittest
from lib.completions import candidates, sublime_replacements, declared_ids

SOURCE = '''Wireframe #members mobile
Wireframe #admins mobile
Wireframe #error mobile
Anchor #content
  Typography "Wireframe #fake" // #not-a-frame
// Wireframe #comment mobile
'''


class CompletionTests(unittest.TestCase):
    def values(self, line, prefix=''):
        return [text for text, _ in sublime_replacements(line, SOURCE, prefix)]

    def test_components_and_directives(self):
        self.assertIn('Button', self.values('  But', 'But'))
        self.assertIn('Flow', self.values('Fl', 'Fl'))
        self.assertNotIn('Flow', self.values('  Fl', 'Fl'))

    def test_valid_props_and_enum_values(self):
        self.assertIn('variant=', self.values('  Button var', 'var'))
        self.assertIn('outlined', self.values('  Button variant=out', 'out'))
        self.assertIn('column', self.values('  Stack col', 'col'))
        self.assertNotIn('type=', self.values('  TextField ty', 'ty'))

    def test_ref_replacement_does_not_duplicate_hash_or_previous_targets(self):
        self.assertEqual(self.values('  Button "Go" to=#ad', 'ad'), ['admins'])
        self.assertEqual(self.values('  Button "Go" to=#members,#ad', 'ad'), ['admins'])
        self.assertEqual(self.values('  Button "Go" href=#members,', ''), ['#admins', '#error'])
        self.assertEqual(self.values('  Button "Go" href=', ''), ['#members', '#admins', '#error'])

    def test_comments_and_quoted_literals_do_not_offer_completion(self):
        self.assertEqual(candidates('  Typography "Button', SOURCE)[1], [])
        self.assertEqual(candidates('  Button // var', SOURCE)[1], [])
        self.assertIn('variant=', self.values('  Button "https://site.example" var', 'var'))
        self.assertIn('variant=', self.values('  Button "Say \\"hello\\"" var', 'var'))

    def test_alias_values_and_anchor_targets(self):
        self.assertEqual(self.values('Wireframe anchor=#co', 'co'), ['content'])
        self.assertEqual(self.values('Wireframe at=#co', 'co'), ['content'])
        self.assertEqual(self.values('Wireframe #ad', 'ad'), [])

    def test_id_harvesting_ignores_labels_and_comments(self):
        self.assertEqual(declared_ids(SOURCE), ['#members', '#admins', '#error'])

    def test_used_properties_are_not_suggested(self):
        self.assertNotIn('variant=', self.values('  Button variant=outlined var', 'var'))

    def test_cell_is_a_container(self):
        self.assertIn(('TableCell', 'container'), candidates('TableC', SOURCE)[1])
