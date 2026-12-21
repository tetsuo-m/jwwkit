"""#146 stage 2: set_group_scale(keep_real_size=True) on groups with protection.

p0 (synthetic, made by jwwkit from g0 of #138): group 1 "/" (1), group 2 "x" (2), layer 3-1 "/" (1), layer 4-1 "x" (2);
a line and a text on 1-0, 2-0, 3-0, 3-1, 4-0, 4-1, and the 8 lines of g0 on 0-0. All groups are 1/50.
146-p1 (Jw_cad 10.3.6.0, by the sample maker):
- groups 1 and 2 could not be made the write group, and their scale was grey in [縮尺・読取 設定], so no sample was saved;
- q3 / q4: group 3 / 4 set to 1/100 with 実寸固定 (no text or marker size). Jw_cad moved the entities of the protected
  layer and the free layer 0 alike, and kept the marks.
"""
import json
import unittest
from pathlib import Path

from jwwkit import CadDocument
from jwwkit.safe_edit import execute_plan, write_plan
from test_group_scale_keep_real_size import compare_with_sample
from test_v600_schema700 import TempDirTestCase

FOLDER = Path(__file__).parent / 'fixtures' / 'protected_scale'
P0 = FOLDER / 'p0.jww'
MARKS = [(1, None, 1), (2, None, 2), (3, 1, 1), (4, 1, 2)]


def marks(document):
    groups = document.header['layer_groups']
    return ([(g, None, groups[g]['protect']) for g in range(16) if groups[g]['protect']]
            + [(g, l, groups[g]['layers'][l]['protect']) for g in range(16) for l in range(16)
               if groups[g]['layers'][l]['protect']])


class ProtectedGroupScaleTests(TempDirTestCase):
    def assertUnchanged(self, document, call, error, words):
        entities, header = document.entities, json.dumps(document.header, default=str)
        with self.assertRaises(error) as caught:
            call()
        self.assertIn(words, str(caught.exception))
        self.assertIs(document.entities, entities)
        self.assertEqual(json.dumps(document.header, default=str), header)

    def test_the_samples_keep_the_marks(self):
        for name, group in (('q3', 3), ('q4', 4)):
            with self.subTest(name=name):
                sample = CadDocument.open(FOLDER / f'{name}.jww')
                self.assertEqual(marks(sample), MARKS)
                self.assertEqual([sample.get_group_scale(g) for g in range(5)],
                                 [100.0 if g == group else 50.0 for g in range(5)])

    def test_protected_layers_match_jw_cad_with_allow_protected(self):
        for name, group in (('q3', 3), ('q4', 4)):
            with self.subTest(name=name):
                document = CadDocument.open(P0)
                document.set_group_scale(group, 100, keep_real_size=True, allow_protected=True)
                self.assertEqual(marks(document), MARKS)
                sample = CadDocument.open(FOLDER / f'{name}.jww')
                compare_with_sample(self, document, sample, group)
                # Both layers of the group moved, the protected one and the free layer 0.
                original = CadDocument.open(P0)
                moved = {(o.attributes['layer_group'], o.attributes['layer'], o.entity_type)
                         for o, n in zip(original.entities, document.entities) if dict(o.geometry) != dict(n.geometry)}
                self.assertEqual(moved, {(group, 0, 'LINE'), (group, 0, 'TEXT'), (group, 1, 'LINE'), (group, 1, 'TEXT')})
                output = self.folder / f'{name}.jww'
                document.save(output)
                compare_with_sample(self, CadDocument.open(output), sample, group)

    def test_protected_layers_are_refused_by_default(self):
        for group in (3, 4):
            with self.subTest(group=group):
                document = CadDocument.open(P0)
                self.assertUnchanged(document, lambda: document.set_group_scale(group, 100, keep_real_size=True),
                                     ValueError, 'allow_protected=True')

    def test_protected_groups_are_refused_even_with_allow_protected(self):
        # Jw_cad keeps the scale of a protected group grey (146-p1 q1, q2).
        for group in (1, 2):
            for allow in (False, True):
                with self.subTest(group=group, allow=allow):
                    document = CadDocument.open(P0)
                    self.assertUnchanged(
                        document, lambda: document.set_group_scale(group, 100, keep_real_size=True, allow_protected=allow),
                        ValueError, 'allow_protected=True でも変えません')

    def test_allow_protected_must_be_bool(self):
        document = CadDocument.open(P0)
        self.assertUnchanged(document, lambda: document.set_group_scale(3, 100, keep_real_size=True, allow_protected=1),
                             TypeError, 'allow_protected')

    def test_unknown_protection_value_is_refused_with_allow_protected(self):
        document = CadDocument.open(P0)
        document.header['layer_groups'][3]['layers'][1]['protect'] = 3
        self.assertUnchanged(document, lambda: document.set_group_scale(3, 100, keep_real_size=True, allow_protected=True),
                             ValueError, 'Unknown protection value')

    def test_paper_fixed_on_protected_groups_needs_allow_protected(self):
        # Jw_cad keeps the scale of a protected group grey; 図寸固定 changes only the scale value, so allow_protected=True passes.
        for group in (1, 2):
            with self.subTest(group=group):
                document = CadDocument.open(P0)
                self.assertUnchanged(document, lambda: document.set_group_scale(group, 100), ValueError,
                                     'allow_protected=True を指定してください')
                entities = document.entities
                document.set_group_scale(group, 100, allow_protected=True)
                self.assertIs(document.entities, entities)
                self.assertEqual(document.get_group_scale(group), 100)
                self.assertEqual(marks(document), MARKS)

    def test_paper_fixed_on_groups_with_protected_layers_is_unchanged(self):
        for group in (3, 4):
            with self.subTest(group=group):
                document = CadDocument.open(P0)
                entities = document.entities
                document.set_group_scale(group, 100)
                self.assertIs(document.entities, entities)
                self.assertEqual(document.get_group_scale(group), 100)

    def test_the_same_scale_does_not_look_at_protection(self):
        for group in (1, 2, 3, 4):
            for keep in (False, True):
                with self.subTest(group=group, keep=keep):
                    document = CadDocument.open(P0)
                    entities = document.entities
                    document.set_group_scale(group, 50, keep_real_size=keep)
                    self.assertIs(document.entities, entities)
                    self.assertEqual(marks(document), MARKS)

    def test_unknown_protection_value_elsewhere_is_refused(self):
        for keep in (False, True):
            with self.subTest(keep=keep):
                document = CadDocument.open(P0)
                document.header['layer_groups'][7]['protect'] = 3
                self.assertUnchanged(document, lambda: document.set_group_scale(0, 100, keep_real_size=keep),
                                     ValueError, 'Unknown protection value')

    def test_protected_layers_with_text_or_marker_size_are_refused(self):
        for option in ('scale_text_size', 'scale_point_markers'):
            with self.subTest(option=option):
                document = CadDocument.open(P0)
                self.assertUnchanged(
                    document, lambda: document.set_group_scale(3, 100, keep_real_size=True, allow_protected=True,
                                                               **{option: True}),
                    ValueError, '見本で確かめていません')

    def plan(self, kwargs, name):
        source = self.folder / f'{name}.source.jww'
        source.write_bytes(P0.read_bytes())
        return write_plan(CadDocument.open(source), [], [dict(op='set_group_scale', kwargs=kwargs)],
                          self.folder / f'{name}.jww', self.folder / f'{name}.plan.json'), self.folder / f'{name}.jww'

    def test_a_plan_refuses_protected_layers_without_allow_protected(self):
        with self.assertRaisesRegex(ValueError, 'allow_protected=True'):
            self.plan(dict(layer_group=3, scale=100, keep_real_size=True), 'refused')
        self.assertFalse((self.folder / 'refused.plan.json').exists())
        self.assertFalse((self.folder / 'refused.jww').exists())

    def test_a_plan_refuses_a_protected_group_even_with_allow_protected(self):
        with self.assertRaisesRegex(ValueError, 'allow_protected=True でも変えません'):
            self.plan(dict(layer_group=2, scale=100, keep_real_size=True, allow_protected=True), 'group')
        self.assertFalse((self.folder / 'group.plan.json').exists())

    def test_a_plan_of_paper_fixed_on_a_protected_group(self):
        with self.assertRaisesRegex(ValueError, 'allow_protected=True を指定してください'):
            self.plan(dict(layer_group=1, scale=100), 'paper_refused')
        self.assertFalse((self.folder / 'paper_refused.plan.json').exists())
        receipt, output = self.plan(dict(layer_group=1, scale=100, allow_protected=True), 'paper_allowed')
        plan = json.loads(Path(receipt['path']).read_text(encoding='utf-8'))
        rows = [r for r in plan['resource_targets'] if r['kind'] == 'set_group_scale']
        self.assertEqual(rows[0]['protection_at_plan_start'], dict(layer_group=1, layers=[0] * 16))
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        saved = CadDocument.open(output)
        self.assertEqual(saved.get_group_scale(1), 100)
        self.assertEqual(marks(saved), MARKS)
        original = CadDocument.open(P0)
        self.assertEqual([dict(e.geometry) for e in saved.entities], [dict(e.geometry) for e in original.entities])

    def test_a_plan_with_allow_protected_shows_the_marks_and_matches_jw_cad(self):
        receipt, output = self.plan(dict(layer_group=3, scale=100, keep_real_size=True, allow_protected=True), 'allowed')
        plan = json.loads(Path(receipt['path']).read_text(encoding='utf-8'))
        rows = [r for r in plan['resource_targets'] if r['kind'] == 'set_group_scale']
        self.assertEqual(len(rows), 1)
        self.assertIs(rows[0]['allow_protected'], True)
        self.assertEqual(rows[0]['protection_at_plan_start'], dict(layer_group=0, layers=[0, 1] + [0] * 14))
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        saved = CadDocument.open(output)
        self.assertEqual(marks(saved), MARKS)
        compare_with_sample(self, saved, CadDocument.open(FOLDER / 'q3.jww'), 3)


if __name__ == '__main__':
    unittest.main()
