"""#146 stage 3: set_group_protection / set_layer_protection, and the write target onto protected layers.

p0 (synthetic, made by jwwkit; see test_protected_group_scale): group 1 "/" (1), group 2 "x" (2), layer 3-1 "/" (1),
layer 4-1 "x" (2), write 0-0. 146-h1 (Jw_cad 10.3.6.0, made by the owner from p0, one session, saved n1 to n5):
- n1 / n2: right-click group 3 / 4, then right-click its protected layer 1. Jw_cad moved only the group (3-0 / 4-0).
- n3: write back to 0-0, all four marks taken off.
- n4: marks put on swapped: group 1 "x", group 2 "/", layer 3-1 "x", layer 4-1 "/".
- n5: group 1 ("x") Ctrl+click, group 2 ("/") Ctrl+Shift+click: both marks went off (0), not swapped.
Between n3, n4 and n5 only the protection fields and the bytes Jw_cad changes at every save differ.
"""
import json
import unittest
from pathlib import Path
from unittest import mock

from jwwkit import CadDocument
from jwwkit.edit_result import write_edit_plan
from jwwkit.model import display_state
from jwwkit.safe_edit import execute_plan, write_plan
from test_v600_schema700 import TempDirTestCase

FOLDER = Path(__file__).parent / 'fixtures' / 'protection_marks'
P0 = Path(__file__).parent / 'fixtures' / 'protected_scale' / 'p0.jww'
SAVED = Path(__file__).parent / 'fixtures' / 'jwcad_saved'
# Header bytes Jw_cad changes at every save: VERIFICATION.md 39 (#151: 2396, 2397, 2472, 2473 and from 4680; the
# owner's 151-o1 showed all six). In 146-h1 only 2396, 2397, 2472 and 4680 changed, all within these.
SAVE_BYTES = {2396, 2397, 2472, 2473, 4680, 4681}
GROUP_MARK = {1: 192, 2: 340}           # protection DWORD of groups 1 and 2
LAYER_MARK = {(3, 1): 504, (4, 1): 652}  # protection DWORD of layers 3-1 and 4-1


def marks(document):
    groups = document.header['layer_groups']
    return ([(g, None, groups[g]['protect']) for g in range(16) if groups[g]['protect']]
            + [(g, l, groups[g]['layers'][l]['protect']) for g in range(16) for l in range(16)
               if groups[g]['layers'][l]['protect']])


def differences(a, b):
    a, b = Path(a).read_bytes(), Path(b).read_bytes()
    if len(a) != len(b):
        raise AssertionError(f'lengths differ: {len(a)} and {len(b)}')
    return {i for i in range(len(a)) if a[i] != b[i]}


class ProtectionMarkTest(TempDirTestCase):
    def save(self, document, name):
        path = self.folder / f'{name}.jww'
        document.save(path)
        return path

    def test_the_samples(self):
        self.assertEqual(marks(CadDocument.open(FOLDER / 'n1.jww')), [(1, None, 1), (2, None, 2), (3, 1, 1), (4, 1, 2)])
        self.assertEqual(marks(CadDocument.open(FOLDER / 'n3.jww')), [])
        self.assertEqual(marks(CadDocument.open(FOLDER / 'n4.jww')), [(1, None, 2), (2, None, 1), (3, 1, 2), (4, 1, 1)])
        self.assertEqual(marks(CadDocument.open(FOLDER / 'n5.jww')), [(3, 1, 2), (4, 1, 1)])

    def test_putting_marks_on_matches_jw_cad(self):
        document = CadDocument.open(FOLDER / 'n3.jww')
        document.set_group_protection(1, 2)
        document.set_group_protection(2, 1)
        document.set_layer_protection(3, 1, 2)
        document.set_layer_protection(4, 1, 1)
        saved = self.save(document, 'n4')
        self.assertEqual(differences(saved, FOLDER / 'n3.jww'), set(GROUP_MARK.values()) | set(LAYER_MARK.values()))
        self.assertLessEqual(differences(saved, FOLDER / 'n4.jww'), SAVE_BYTES)

    def test_taking_marks_off_matches_jw_cad(self):
        for target, groups_only in (('n5', True), ('n3', False)):
            with self.subTest(target=target):
                document = CadDocument.open(FOLDER / 'n4.jww')
                document.set_group_protection(1, 0)
                document.set_group_protection(2, 0)
                if not groups_only:
                    document.set_layer_protection(3, 1, 0)
                    document.set_layer_protection(4, 1, 0)
                saved = self.save(document, target)
                self.assertLessEqual(differences(saved, FOLDER / f'{target}.jww'), SAVE_BYTES)

    def test_changing_a_mark_directly_gives_the_off_then_on_value(self):
        # Jw_cad takes the mark off when the other mark's click is used (n5); "/" to "x" is two operations there
        # (off, as in n3, then on, as in n4). jwwkit sets the value at once, with the same result as off then on.
        document = CadDocument.open(P0)
        document.set_group_protection(1, 2)
        document.set_layer_protection(4, 1, 1)
        saved = self.save(document, 'direct')
        self.assertEqual(differences(saved, P0), {GROUP_MARK[1], LAYER_MARK[4, 1]})
        sample = CadDocument.open(FOLDER / 'n4.jww').header['layer_groups']
        reloaded = CadDocument.open(saved).header['layer_groups']
        self.assertEqual(reloaded[1]['protect'], sample[1]['protect'])
        self.assertEqual(reloaded[4]['layers'][1]['protect'], sample[4]['layers'][1]['protect'])
        self.assertEqual(CadDocument.open(saved).entities, CadDocument.open(P0).entities)

    def test_the_same_value_changes_nothing(self):
        document = CadDocument.open(P0)
        document.set_group_protection(1, 1)
        document.set_layer_protection(3, 1, 1)
        document.set_layer_protection(5, 2, 0)
        self.assertEqual(document._protect_edits, {})
        self.assertEqual(differences(self.save(document, 'same'), P0), set())

    def test_values_other_than_0_1_2_are_refused(self):
        document = CadDocument.open(P0)
        for value in (3, -1, True, 1.0, '1', None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'Protection must be'):
                    document.set_group_protection(1, value)
                with self.assertRaisesRegex(ValueError, 'Protection must be'):
                    document.set_layer_protection(3, 1, value)
        for args in ((16, 1), (-1, 1), (None, 1)):
            with self.assertRaises(ValueError):
                document.set_group_protection(*args)
        with self.assertRaises(ValueError):
            document.set_layer_protection(3, None, 1)
        self.assertEqual(document._protect_edits, {})

    def test_an_unknown_protection_value_is_refused(self):
        document = CadDocument.open(P0)
        document.header['layer_groups'][1]['protect'] = 3
        with self.assertRaisesRegex(ValueError, 'Unknown protection value 3'):
            document.set_group_protection(1, 0)

    def test_no_mark_on_the_writing_group_or_layer(self):
        document = CadDocument.open(P0)  # write 0-0
        with self.assertRaisesRegex(ValueError, 'writing group/layer cannot be protected'):
            document.set_group_protection(0, 1)
        with self.assertRaisesRegex(ValueError, 'writing group/layer cannot be protected'):
            document.set_layer_protection(0, 0, 2)
        self.assertEqual(document._protect_edits, {})
        document.set_layer_protection(0, 1, 1)  # another layer of the writing group
        self.assertIn((0, 1, 1), marks(CadDocument.open(self.save(document, 'other_layer'))))

    def test_a_new_mark_works_like_one_from_jw_cad(self):
        document = CadDocument.open(FOLDER / 'n3.jww')
        document.set_layer_protection(3, 1, 2)
        with self.assertRaisesRegex(ValueError, 'allow_protected=True'):
            document.set_layer_state(3, 1, 'hidden')
        with self.assertRaisesRegex(ValueError, 'Protected group/layer'):
            document.set_write_target(3, 1)

    def test_the_write_target_stays_off_protected_layers(self):
        # n1 / n2: Jw_cad did not move the write layer onto the protected layer 1; only the group moved.
        for group, name in ((3, 'n1'), (4, 'n2')):
            with self.subTest(name=name):
                document = CadDocument.open(P0)
                with self.assertRaisesRegex(ValueError, 'Protected group/layer'):
                    document.set_write_target(group, 1)
                document.set_write_target(group, 0)
                saved = CadDocument.open(self.save(document, name))
                sample = CadDocument.open(FOLDER / f'{name}.jww')
                self.assertEqual(saved.header['write_layer_group'], sample.header['write_layer_group'])
                for g in range(16):
                    a, b = saved.header['layer_groups'][g], sample.header['layer_groups'][g]
                    self.assertEqual((a['state'], a['write_layer'], a['protect']), (b['state'], b['write_layer'], b['protect']))
                    self.assertEqual([(l['state'], l['protect']) for l in a['layers']],
                                     [(l['state'], l['protect']) for l in b['layers']])

    def test_marks_with_other_edits_in_one_save(self):
        # The protection fields are patched from the source places; state, scale, write target and name edits
        # in the same save must not move them (names change the header length after the group table).
        document = CadDocument.open(FOLDER / 'n3.jww')
        document.set_write_target(5, 0)
        document.set_group_state(6, 'hidden')
        document.set_layer_state(7, 2, 'display_only')
        document.set_group_scale(8, 100)
        document.set_group_name(9, 'a much longer group name than before')
        document.set_layer_name(3, 1, 'x' * 40)
        document.set_group_protection(1, 2)
        document.set_layer_protection(3, 1, 2)
        document.set_layer_protection(7, 2, 1)
        saved = CadDocument.open(self.save(document, 'mixed'))
        self.assertEqual(marks(saved), [(1, None, 2), (3, 1, 2), (7, 2, 1)])
        groups = saved.header['layer_groups']
        self.assertEqual(saved.header['write_layer_group'], 5)
        self.assertEqual((groups[5]['state'], groups[0]['state'], groups[6]['state'], groups[7]['layers'][2]['state']),
                         (3, 2, 0, 1))
        self.assertEqual(saved.get_group_scale(8), 100)
        self.assertEqual(saved.get_group_name(9), 'a much longer group name than before')
        self.assertEqual(saved.get_layer_name(3, 1), 'x' * 40)
        self.assertEqual(saved.entities, CadDocument.open(FOLDER / 'n3.jww').entities)

    def test_no_mark_on_the_write_group_or_a_group_write_layer(self):
        # The drawing's write group and the write layer of every group, not only the fields with state 3.
        document = CadDocument.open(P0)
        document.header['layer_groups'][0]['state'] = 2  # a drawing whose state fields disagree (not saved)
        with self.assertRaisesRegex(ValueError, 'writing group/layer cannot be protected'):
            document.set_group_protection(0, 1)
        document = CadDocument.open(P0)
        with self.assertRaisesRegex(ValueError, 'first move that group'):
            document.set_layer_protection(5, 0, 1)  # layer 0 is the write layer of group 5 (not writing now)

    def test_orders_with_the_write_target(self):
        # 1: take the mark off, then move the writing there (a layer, a group).
        document = CadDocument.open(P0)
        document.set_layer_protection(3, 1, 0)
        document.set_write_target(3, 1)
        self.assertEqual(CadDocument.open(self.save(document, 'off_then_layer')).header['write_layer_group'], 3)
        document = CadDocument.open(P0)
        document.set_group_protection(1, 0)
        document.set_write_target(1, 0)
        self.assertEqual(CadDocument.open(self.save(document, 'off_then_group')).header['write_layer_group'], 1)
        # 2: move the writing, then mark the old write layer / group. Moving to another group leaves 0-0 the
        # write layer of group 0, so the layer case moves inside group 0.
        document = CadDocument.open(P0)
        document.set_write_target(0, 1)
        document.set_layer_protection(0, 0, 1)
        self.assertIn((0, 0, 1), marks(CadDocument.open(self.save(document, 'move_then_layer'))))
        document = CadDocument.open(P0)
        document.set_write_target(5, 0)
        document.set_group_protection(0, 1)
        self.assertIn((0, None, 1), marks(CadDocument.open(self.save(document, 'move_then_group'))))
        # 3: 3-1 stays the write layer of group 3 after the writing goes back to 0-0.
        document = CadDocument.open(P0)
        document.set_layer_protection(3, 1, 0)
        document.set_write_target(3, 1)
        document.set_write_target(0, 0)
        with self.assertRaisesRegex(ValueError, 'first move that group'):
            document.set_layer_protection(3, 1, 1)

    def test_versions(self):
        document = CadDocument.open(SAVED / 'jwcad10036_save_v600.jww')
        document.set_group_protection(1, 1)
        self.assertEqual(marks(CadDocument.open(self.save(document, 'v600'))), [(1, None, 1)])
        with self.assertRaisesRegex(ValueError, 'cannot be edited'):
            CadDocument.open(SAVED / 'jwcad10036_save_v420.jww').set_group_protection(1, 1)

    def test_entity_edits_on_a_new_mark_are_refused(self):
        document = CadDocument.open(FOLDER / 'n3.jww')
        index = next(i for i, e in enumerate(document.entities)
                     if (e.attributes['layer_group'], e.attributes['layer']) == (3, 1))
        document.set_layer_protection(3, 1, 1)
        with self.assertRaisesRegex(ValueError, 'allow_protected=True'):
            document.move_entity(index, (5, 0))
        document.move_entity(index, (5, 0), allow_protected=True)

    def test_a_refused_call_leaves_the_document_unchanged(self):
        document = CadDocument.open(P0)
        document.set_group_protection(1, 0)
        with self.assertRaises(ValueError):
            document.set_group_protection(0, 2)
        self.assertEqual(document._protect_edits, {(1, None): 0})
        self.assertEqual(marks(document), [(2, None, 2), (3, 1, 1), (4, 1, 2)])


class ProtectionMarkPlanTest(TempDirTestCase):
    def plan(self, actions, name):
        return write_plan(CadDocument.open(FOLDER / 'n3.jww'), [], actions, self.folder / f'{name}.jww',
                          self.folder / f'{name}.plan.json'), self.folder / f'{name}.jww'

    def test_a_plan_shows_the_marks_and_matches_jw_cad(self):
        actions = [dict(op='set_group_protection', kwargs=dict(layer_group=1, protection=2)),
                   dict(op='set_group_protection', kwargs=dict(layer_group=2, protection=1)),
                   dict(op='set_layer_protection', kwargs=dict(layer_group=3, layer=1, protection=2)),
                   dict(op='set_layer_protection', kwargs=dict(layer_group=4, layer=1, protection=1))]
        receipt, output = self.plan(actions, 'n4')
        plan = json.loads(Path(receipt['path']).read_text(encoding='utf-8'))
        rows = [r for r in plan['resource_targets'] if r['kind'] in ('set_group_protection', 'set_layer_protection')]
        self.assertEqual([(r['layer_group'], r.get('layer'), r['protection_at_plan_start'], r['requested_protection'])
                          for r in rows],
                         [(1, None, dict(layer_group=0), 2), (2, None, dict(layer_group=0), 1),
                          (3, 1, dict(layer_group=0, layer=0), 2), (4, 1, dict(layer_group=0, layer=0), 1)])
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        self.assertLessEqual(differences(output, FOLDER / 'n4.jww'), SAVE_BYTES)

    def test_the_audit_compares_the_last_requested_value(self):
        actions = [dict(op='set_group_protection', kwargs=dict(layer_group=1, protection=2)),
                   dict(op='set_group_protection', kwargs=dict(layer_group=1, protection=1))]
        receipt, output = self.plan(actions, 'twice')
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        self.assertEqual(marks(CadDocument.open(output)), [(1, None, 1)])

    def p0_plan(self, actions, name):
        return write_plan(CadDocument.open(P0), [], actions, self.folder / f'{name}.jww',
                          self.folder / f'{name}.plan.json'), self.folder / f'{name}.jww'

    def test_orders_with_the_write_target_in_a_plan(self):
        def act(op, **kw):
            return dict(op=op, kwargs=kw)
        cases = {
            'off_then_layer': [act('set_layer_protection', layer_group=3, layer=1, protection=0),
                               act('set_write_target', layer_group=3, layer=1)],
            'off_then_group': [act('set_group_protection', layer_group=1, protection=0),
                               act('set_write_target', layer_group=1, layer=0)],
            'move_then_layer': [act('set_write_target', layer_group=0, layer=1),
                                act('set_layer_protection', layer_group=0, layer=0, protection=1)],
            'move_then_group': [act('set_write_target', layer_group=5, layer=0),
                                act('set_group_protection', layer_group=0, protection=1)],
        }
        for name, actions in cases.items():
            with self.subTest(name=name):
                receipt, output = self.p0_plan(actions, name)
                execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
                direct = CadDocument.open(P0)
                for a in actions:
                    getattr(direct, a['op'])(**a['kwargs'])
                saved = CadDocument.open(output)
                self.assertEqual(marks(saved), marks(direct))
                self.assertEqual(saved.header['write_layer_group'], direct.header['write_layer_group'])
        with self.assertRaisesRegex(ValueError, 'first move that group'):
            self.p0_plan([act('set_layer_protection', layer_group=3, layer=1, protection=0),
                          act('set_write_target', layer_group=3, layer=1),
                          act('set_write_target', layer_group=0, layer=0),
                          act('set_layer_protection', layer_group=3, layer=1, protection=1)], 'refused')

    def test_the_report_has_the_marks_before_and_after(self):
        receipt, output = self.plan([dict(op='set_layer_protection', kwargs=dict(layer_group=4, layer=1, protection=2))], 'report')
        report = execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        self.assertEqual(report['protection_changes'], [dict(layer_group=4, layer=1, before=0, after=2)])

    def test_an_unplanned_protection_change_stops_the_plan(self):
        receipt, output = self.plan([dict(op='set_group_protection', kwargs=dict(layer_group=1, protection=2))], 'wrong')
        real = display_state.set_protection
        with mock.patch.object(display_state, 'set_protection',
                               lambda document, g, value, layer=None: real(document, g, 1, layer)):
            with self.assertRaisesRegex(ValueError, 'Unapproved protection change'):
                execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        self.assertFalse(output.exists())

    def test_common_result_plans_refuse_the_protection_actions(self):
        result = write_edit_plan(CadDocument.open(FOLDER / 'n3.jww'), [],
                                 [dict(op='set_group_protection', kwargs=dict(layer_group=1, protection=2))],
                                 self.folder / 'common.jww', self.folder / 'common.plan.json')
        self.assertEqual(result['status'], 'rejected')
        self.assertEqual(result['rejections'][0]['code'], 'PLAN_OPERATION_UNSUPPORTED')

    def test_a_plan_refuses_a_bad_value(self):
        with self.assertRaisesRegex(ValueError, 'Protection must be'):
            self.plan([dict(op='set_group_protection', kwargs=dict(layer_group=1, protection=3))], 'bad')
        self.assertFalse((self.folder / 'bad.plan.json').exists())


if __name__ == '__main__':
    unittest.main()
