"""#146 stage 1: entity edits on protected groups/layers need allow_protected=True; the marks never change.

g0 (#138, made by the owner in Jw_cad): group 1 "/" (1), group 2 "x" (2), layer 3-1 "/" (1), layer 4-1 "x" (2).
Its 8 entities are all on layer 0-0, which is free.
"""
import inspect
import json
import unittest
from pathlib import Path

from jwwkit import CadDocument
from jwwkit.model.document import PROTECTION_GUARDED_METHODS
from jwwkit.safe_edit import execute_plan, write_plan
from jwwkit.writer.preserved import entity_record
from test_v600_schema700 import TempDirTestCase

G0 = Path(__file__).parent / 'fixtures' / 'protected_display' / 'g0.jww'
MARKS = [(1, None, 1), (2, None, 2), (3, 1, 1), (4, 1, 2)]


def marks(document):
    groups = document.header['layer_groups']
    return ([(g, None, groups[g]['protect']) for g in range(16) if groups[g]['protect']]
            + [(g, l, groups[g]['layers'][l]['protect']) for g in range(16) for l in range(16)
               if groups[g]['layers'][l]['protect']])


def on(document, group, layer):
    """g0 with entity 0 put on (group, layer) by an allowed edit, and its index."""
    document.set_entity_attributes(0, layer_group=group, layer=layer, allow_protected=True)
    return 0


class ProtectedEntityEditTests(TempDirTestCase):
    def assertRefusedUnchanged(self, document, call, where):
        before, header = document.entities, json.dumps(document.header, sort_keys=True, default=str)
        records = [entity_record(e) for e in before]
        with self.assertRaises(ValueError) as caught:
            call()
        self.assertIn(where, str(caught.exception))
        self.assertIn('allow_protected=True', str(caught.exception))
        self.assertIs(document.entities, before)
        self.assertEqual([entity_record(e) for e in document.entities], records)
        self.assertEqual(json.dumps(document.header, sort_keys=True, default=str), header)

    def test_marks_of_the_sample(self):
        self.assertEqual(marks(CadDocument.open(G0)), MARKS)

    def test_every_guarded_method_takes_allow_protected(self):
        for name in PROTECTION_GUARDED_METHODS:
            with self.subTest(name=name):
                parameter = inspect.signature(getattr(CadDocument, name)).parameters['allow_protected']
                self.assertIs(parameter.kind, parameter.KEYWORD_ONLY)
                self.assertIs(parameter.default, False)

    def test_every_field_is_either_restored_or_never_edited(self):
        # A refused edit puts back EDITED_FIELDS; the others hold the source and never change after open.
        import dataclasses
        from jwwkit.model.protection_guard import EDITED_FIELDS
        unchanged = {'source', 'version', 'metadata_settings', 'diagnostics', 'includes_metadata', '_source_bytes',
                     '_source_records', '_source_header', '_source_metadata_indices', '_readonly_state'}
        self.assertEqual({f.name for f in dataclasses.fields(CadDocument)}, set(EDITED_FIELDS) | unchanged)

    def test_allow_protected_must_be_a_bool(self):
        document = CadDocument.open(G0)
        with self.assertRaises(TypeError):
            document.move_entity(0, (1, 0), allow_protected=1)

    def test_adding_onto_protected_groups_and_layers_is_refused(self):
        for group, layer, where in [(1, 0, 'Group 1 is protected with "/" (1)'),
                                    (2, 0, 'Group 2 is protected with "x" (2)'),
                                    (3, 1, 'Layer 3-1 is protected with "/" (1)'),
                                    (4, 1, 'Layer 4-1 is protected with "x" (2)')]:
            with self.subTest(group=group, layer=layer):
                document = CadDocument.open(G0)
                self.assertRefusedUnchanged(
                    document, lambda: document.add_line((0, 0), (10, 0), layer_group=group, layer=layer), where)
                self.assertRefusedUnchanged(
                    document, lambda: document.set_entity_attributes(1, layer_group=group, layer=layer), where)

    def test_free_layers_of_a_layer_protected_group_stay_editable(self):
        document = CadDocument.open(G0)
        document.add_line((0, 0), (10, 0), layer_group=3, layer=2)
        document.set_entity_attributes(1, layer_group=4, layer=0)
        self.assertEqual(len(document.entities), 9)

    def test_edits_of_entities_already_on_protected_groups_are_refused(self):
        cases = [('move_entity', lambda d, i: d.move_entity(i, (5, 0))),
                 ('move_entities', lambda d, i: d.move_entities([i], (5, 0))),
                 ('rotate_entities', lambda d, i: d.rotate_entities([i], 30, base_point=(0, 0))),
                 ('copy_entities', lambda d, i: d.copy_entities([i], (5, 0))),
                 ('delete_entity', lambda d, i: d.delete_entity(i)),
                 ('delete_entities', lambda d, i: d.delete_entities([i])),
                 ('set_entity_attributes', lambda d, i: d.set_entity_attributes(i, color=3)),
                 ('set_entity_attributes to free', lambda d, i: d.set_entity_attributes(i, layer_group=0, layer=0))]
        for group, layer, where in [(1, 0, 'Group 1'), (2, 0, 'Group 2'), (3, 1, 'Layer 3-1'), (4, 1, 'Layer 4-1')]:
            for name, call in cases:
                with self.subTest(group=group, layer=layer, name=name):
                    document = CadDocument.open(G0)
                    index = on(document, group, layer)
                    self.assertRefusedUnchanged(document, lambda: call(document, index), where)

    def test_allow_protected_edits_and_keeps_the_marks(self):
        document = CadDocument.open(G0)
        document.add_line((0, 0), (10, 0), layer_group=2, layer=0, allow_protected=True)
        document.move_entity(8, (5, 0), allow_protected=True)  # move_entity calls move_entities inside
        document.set_entity_attributes(0, layer_group=4, layer=1, allow_protected=True)
        document.delete_entity(1, allow_protected=True)
        path = self.folder / 'allowed.jww'
        document.save(path)
        saved = CadDocument.open(path)
        self.assertEqual(marks(saved), MARKS)
        self.assertEqual([(e.attributes['layer_group'], e.attributes['layer']) for e in saved.entities][-1], (2, 0))
        self.assertEqual(saved.entities[-1].geometry['start_x'], 5.0)
        self.assertEqual((saved.entities[0].attributes['layer_group'], saved.entities[0].attributes['layer']), (4, 1))

    def test_edits_on_free_layers_are_unchanged(self):
        document = CadDocument.open(G0)
        document.move_entities([0, 1], (5, 0))
        document.delete_entity(2)
        document.add_line((0, 0), (10, 0))
        self.assertEqual(len(document.entities), 8)

    def plan(self, actions, selection, name):
        source = self.folder / f'{name}.source.jww'
        source.write_bytes(G0.read_bytes())
        receipt = write_plan(CadDocument.open(source), selection, actions,
                             self.folder / f'{name}.jww', self.folder / f'{name}.plan.json')
        return receipt, self.folder / f'{name}.jww'

    def test_a_plan_refuses_without_allow_protected(self):
        # write_plan tries the actions on a copy, so the plan is refused before it is written.
        with self.assertRaisesRegex(ValueError, 'Group 2 is protected with "x" \\(2\\)'):
            self.plan([dict(op='set_entity_attributes', indices=[0], kwargs=dict(layer_group=2, layer=0))], [0], 'refused')
        self.assertFalse((self.folder / 'refused.plan.json').exists())
        self.assertFalse((self.folder / 'refused.jww').exists())

    def test_a_plan_with_allow_protected_shows_the_marks(self):
        receipt, output = self.plan(
            [dict(op='set_entity_attributes', indices=[0], kwargs=dict(layer_group=2, layer=0, allow_protected=True))],
            [0], 'allowed')
        plan = json.loads(Path(receipt['path']).read_text(encoding='utf-8'))
        rows = [r for r in plan['resource_targets'] if r['kind'] == 'allow_protected']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['op'], 'set_entity_attributes')
        self.assertEqual(rows[0]['protected_places'],
                         [dict(layer_group=1, protection_at_plan_start=dict(layer_group=1)),
                          dict(layer_group=2, protection_at_plan_start=dict(layer_group=2)),
                          dict(layer_group=3, layer=1, protection_at_plan_start=dict(layer_group=0, layer=1)),
                          dict(layer_group=4, layer=1, protection_at_plan_start=dict(layer_group=0, layer=2))])
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        saved = CadDocument.open(output)
        self.assertEqual(marks(saved), MARKS)
        self.assertEqual((saved.entities[0].attributes['layer_group'], saved.entities[0].attributes['layer']), (2, 0))


if __name__ == '__main__':
    unittest.main()
