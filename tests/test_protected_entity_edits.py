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

    # Public CadDocument methods that are not guarded, and why (#146). A new public method must be put in one list.
    NOT_GUARDED = {
        'reads only': ('audit_group_unchanged', 'block_reference_counts', 'convert_point', 'find_entities',
                       'get_block_layer_priority', 'get_group_name', 'get_group_scale', 'get_group_state',
                       'get_layer_name', 'get_layer_state', 'get_sxf_color', 'get_sxf_colors', 'get_sxf_linetype',
                       'get_sxf_linetypes', 'get_text_preset', 'line_points', 'open', 'pen_settings', 'save',
                       'search_entities', 'snapshot_group', 'summary', 'write_summary'),
        'adds a definition only (no entity, no group/layer)': ('add_block_definition',),
        'changes no entity (names, display states, write target: #138 rules)': (
            'set_display_states', 'set_group_name', 'set_group_state', 'set_layer_name', 'set_layer_state',
            'set_write_target'),
        'changes only the protection marks, no entity (#146)': ('set_group_protection', 'set_layer_protection'),
        'refuses protected groups and layers itself (#142)': ('set_group_scale',),
    }

    def test_every_public_method_is_guarded_or_listed(self):
        public = {n for n in dir(CadDocument) if not n.startswith('_') and callable(getattr(CadDocument, n))}
        listed = {n for names in self.NOT_GUARDED.values() for n in names}
        self.assertFalse(listed & set(PROTECTION_GUARDED_METHODS))
        self.assertEqual(public, listed | set(PROTECTION_GUARDED_METHODS))

    def test_group_scale_refuses_a_protected_layer_of_a_free_group(self):
        document = CadDocument.open(G0)
        before = document.entities
        with self.assertRaisesRegex(ValueError, '層 1'):
            document.set_group_scale(3, 100, keep_real_size=True)
        self.assertIs(document.entities, before)
        self.assertEqual(document.get_group_scale(3), CadDocument.open(G0).get_group_scale(3))

    def test_unknown_protection_value_is_refused_also_with_allow_protected(self):
        document = CadDocument.open(G0)
        document.header['layer_groups'][5]['protect'] = 3
        for allow in (False, True):
            with self.subTest(allow=allow), self.assertRaisesRegex(ValueError, 'Unknown protection value'):
                document.add_line((0, 0), (1, 0), allow_protected=allow)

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


class RefusedEditLeavesTheBytesTests(TempDirTestCase):
    """A refused edit leaves nothing behind: saving afterwards gives the same bytes as saving without it (#146)."""

    def base(self):
        from jwwkit.model.line import Line
        from test_embedded_images import raw_image
        self.bmp = self.folder / 'a.bmp'
        self.bmp.write_bytes(raw_image('p3_irekae', 1))
        document = CadDocument.open(G0)
        document.add_text((0, 0), None, 'AB', layer_group=2, layer=0, allow_protected=True)       # 8: text on "x"
        document.add_line((0, 0), (10, 0), layer_group=4, layer=1, allow_protected=True)          # 9: line on 4-1
        document.add_image(self.bmp, (20, 20), 50, layer_group=2, layer=0, allow_protected=True)  # 10: image on "x"
        definition = document.add_block_definition('P', [Line((0, 0), (1, 0))])
        document.place_block(definition.number, (5, 5), layer_group=1, layer=0, allow_protected=True)  # 11
        path = self.folder / 'base.jww'
        document.save(path)
        self.definition = definition.number
        return path

    def test_refused_edits_leave_the_same_bytes(self):
        path = self.base()
        plain = self.folder / 'plain.jww'
        CadDocument.open(path).save(plain)
        source = self.folder / 'source.jww'
        source.write_bytes(G0.read_bytes())
        images = lambda d: [i for i, e in enumerate(d.entities) if e.entity_type == 'TEXT'
                            and e.geometry['content'].startswith('^@BM')]
        cases = {
            'add_line': lambda d: d.add_line((0, 0), (1, 1), layer_group=2, layer=0),
            'add_text': lambda d: d.add_text((0, 0), None, 'C', layer_group=3, layer=1),
            'set_text': lambda d: d.set_text(8, 'CD'),
            'recalculate_text_endpoint': lambda d: d.set_text(8, 'CDE', recalculate_end=True),
            'move_entities': lambda d: d.move_entities([9], (1, 0)),
            'copy_entities': lambda d: d.copy_entities([9], (1, 0)),
            'rotate_entities': lambda d: d.rotate_entities([9], 30),
            'reflect_entities': lambda d: d.reflect_entities([9], axis_point=(0, 0), axis_angle=90),
            'scale_entities': lambda d: d.scale_entities([9], 2),
            'delete_entities': lambda d: d.delete_entities([9]),
            'set_entity_attributes': lambda d: d.set_entity_attributes(0, layer_group=1, layer=0),
            'add_image': lambda d: d.add_image(self.bmp, (0, 0), 30, layer_group=2, layer=0),
            'delete_image': lambda d: d.delete_image(images(d)[0]),
            'replace_image': lambda d: d.replace_image(images(d)[0], self.bmp, name='b.bmp'),
            'place_block': lambda d: d.place_block(self.definition, (0, 0), layer_group=2, layer=0),
            'replace_entities_with_block': lambda d: d.replace_entities_with_block([9], 'Q'),
            'set_block_layer_priority': lambda d: d.set_block_layer_priority(11, True),
            'import_group': lambda d: d.import_group(source, 0, 2),
        }
        for name, call in cases.items():
            with self.subTest(name=name):
                document = CadDocument.open(path)
                with self.assertRaises(ValueError) as caught:
                    call(document)
                self.assertIn('allow_protected=True', str(caught.exception))
                refused = self.folder / f'{name}.jww'
                document.save(refused)
                self.assertEqual(refused.read_bytes(), plain.read_bytes())
                document.add_line((0, 0), (1, 1))  # the document still takes a normal edit afterwards
                document.save(self.folder / f'{name}-after.jww')

    def test_a_sign_of_zero_counts_as_a_change(self):
        # 0.0 == -0.0 on the model, but the saved bytes differ; the check compares the saved form.
        from dataclasses import replace
        from jwwkit.model.protection_guard import check_change, protection_of
        document = CadDocument.open(G0)
        document.add_line((0, 0), (10, 0), layer_group=2, layer=0, allow_protected=True)
        line = document.entities[8]
        flipped = replace(line, geometry={**line.geometry, 'start_y': -0.0})
        self.assertEqual(flipped, line)
        with self.assertRaisesRegex(ValueError, 'Group 2 is protected'):
            check_change(protection_of(document.header), document.entities, document.entities[:8] + (flipped,))


if __name__ == '__main__':
    unittest.main()
