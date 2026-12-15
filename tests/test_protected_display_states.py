"""#138: the display state of protected groups and layers, checked against Jw_cad samples.

tests/fixtures/protected_display holds copies of samples saved by Jw_cad 10.03.6 from one synthetic drawing:
- g0: made by hand by the owner from the synthetic drawing (138-g1): protection "/" (1) on group 1 and on layer 1
  of group 3, "x" (2) on group 2 and on layer 1 of group 4. Group 0 is writing; its 8 lines carry flag 2.
- k0..k4 (138-g2, sample maker, normal clicks): k0 g0 saved with no change; k1/k2 group 1 hidden/display only;
  k3/k4 layer 1 of group 3 hidden/display only.
- m1, m2 (138-g2h, owner): group 2 "x" taken off, hidden/display only, "x" put back.
- m3, m4 (138-g2h2, owner): the same for layer 1 of group 4.
- k5 (138-g2h2, owner): "/" of group 1 taken off, layer 2 of group 1 (no mark) hidden, "/" put back.
In every sample only the state field changed; the bytes Jw_cad changes on every save are those where k0 differs
from g0.
"""
import json
import unittest
from pathlib import Path

from jwwkit import CadDocument
from jwwkit.safe_edit import execute_plan, write_plan
from test_v600_schema700 import TempDirTestCase

FOLDER = Path(__file__).resolve().parent / 'fixtures' / 'protected_display'
G0 = FOLDER / 'g0.jww'
# sample: (group, layer or None, state, allow_protected needed)
SAMPLES = {
    'k1': (1, None, 'hidden', False), 'k2': (1, None, 'display_only', False),
    'k3': (3, 1, 'hidden', False), 'k4': (3, 1, 'display_only', False),
    'm1': (2, None, 'hidden', True), 'm2': (2, None, 'display_only', True),
    'm3': (4, 1, 'hidden', True), 'm4': (4, 1, 'display_only', True),
    'k5': (1, 2, 'hidden', True),
}
X_REFUSAL = 'Group/layer protected with "x" (2): pass allow_protected=True to change its display state'
PARENT_REFUSAL = 'Layer of a protected group (1 or 2): pass allow_protected=True to change its display state'


def differences(a, b):
    a, b = Path(a).read_bytes(), Path(b).read_bytes()
    if len(a) != len(b):
        raise AssertionError('the drawings differ in length')
    return {i for i in range(len(a)) if a[i] != b[i]}


def change(document, group, layer, state, allow):
    if layer is None:
        document.set_group_state(group, state, allow_protected=allow)
    else:
        document.set_layer_state(group, layer, state, allow_protected=allow)


def marks(document):
    groups = document.header['layer_groups']
    return ([(g['state'], g['protect']) for g in groups],
            [[(l['state'], l['protect']) for l in g['layers']] for g in groups])


class ProtectedDisplayStateTests(TempDirTestCase):
    VARY = differences(FOLDER / 'k0.jww', G0)   # what Jw_cad changes on every save

    def saved(self, document, name):
        path = self.folder / name
        document.save(path)
        return path

    def refusal(self, call):
        try:
            call()
        except (ValueError, TypeError) as exc:
            return type(exc), str(exc)
        return None

    def test_samples_are_as_described(self):
        self.assertEqual(len(self.VARY), 4)
        g0 = CadDocument.open(G0)
        groups = g0.header['layer_groups']
        self.assertEqual([g['protect'] for g in groups], [0, 1, 2] + [0] * 13)
        self.assertEqual([(g, l) for g in range(16) for l in range(16) if groups[g]['layers'][l]['protect']],
                         [(3, 1), (4, 1)])
        self.assertEqual((groups[3]['layers'][1]['protect'], groups[4]['layers'][1]['protect']), (1, 2))
        for name, (group, layer, state, _) in SAMPLES.items():
            with self.subTest(name):
                sample = CadDocument.open(FOLDER / f'{name}.jww')
                self.assertEqual(sample.header['layer_groups'][group]['protect'], groups[group]['protect'])
                self.assertEqual(len(differences(FOLDER / f'{name}.jww', G0) - self.VARY), 1)

    def test_same_bytes_as_jwcad(self):
        for name, (group, layer, state, allow) in SAMPLES.items():
            with self.subTest(name):
                document = CadDocument.open(G0)
                change(document, group, layer, state, allow)
                out = self.saved(document, f'{name}.jww')
                sample = FOLDER / f'{name}.jww'
                state_byte = differences(sample, G0) - self.VARY
                self.assertEqual(differences(out, G0), state_byte)
                self.assertLessEqual(differences(out, sample), self.VARY)
                self.assertEqual(marks(CadDocument.open(out)), marks(CadDocument.open(sample)))

    def test_back_to_editable(self):
        g0 = marks(CadDocument.open(G0))
        for name, (group, layer, state, allow) in SAMPLES.items():
            with self.subTest(name):
                sample = FOLDER / f'{name}.jww'
                document = CadDocument.open(sample)
                change(document, group, layer, 'editable', allow)
                out = self.saved(document, f'{name}_back.jww')
                self.assertEqual(differences(out, sample), differences(sample, G0) - self.VARY)
                self.assertLessEqual(differences(out, FOLDER / 'k0.jww'), self.VARY)
                self.assertEqual(marks(CadDocument.open(out)), g0)

    def test_x_and_protected_parent_are_refused_by_default(self):
        before = G0.read_bytes()
        for name, (group, layer, state, allow) in SAMPLES.items():
            if not allow:
                continue
            with self.subTest(name):
                document = CadDocument.open(G0)
                header = marks(document)
                expected = PARENT_REFUSAL if layer is not None and document.header['layer_groups'][group]['protect'] \
                    else X_REFUSAL
                self.assertEqual(self.refusal(lambda: change(document, group, layer, state, False)),
                                 (ValueError, expected))
                self.assertEqual(marks(document), header)
                self.assertEqual(self.saved(document, f'{name}_refused.jww').read_bytes(), before)

    def synthetic(self, name, marks):
        """A copy of g0 with protection marks written in the file: {byte offset of the mark: value}."""
        data = bytearray(G0.read_bytes())
        for offset, value in marks.items():
            self.assertEqual(data[offset], 0)
            data[offset] = value
        path = self.folder / name
        path.write_bytes(bytes(data))
        return path

    def check_one_state_byte(self, source, group, layer, state_offset, allow):
        """Change one group/layer to hidden; only its state byte changes and every mark stays (read back)."""
        document = CadDocument.open(source)
        before = marks(document)
        change(document, group, layer, 'hidden', allow)
        out = self.saved(document, f'{source.stem}_{group}_{layer}_out.jww')
        self.assertEqual(differences(out, source), {state_offset})
        after = marks(CadDocument.open(out))
        self.assertEqual([p for _, p in after[0]], [p for _, p in before[0]])
        self.assertEqual([[p for _, p in g] for g in after[1]], [[p for _, p in g] for g in before[1]])
        record = after[0][group] if layer is None else after[1][group][layer]
        self.assertEqual(record[0], 0)

    # Byte offsets in g0 (checked by the tests through the marks read back): group g has its state at 28 + 148 g and
    # its mark 16 bytes later; layer l of group g has its state at 48 + 148 g + 8 l and its mark 4 bytes later.

    def test_combinations_without_a_sample(self):
        # Treated like the checked ones (#138); synthetic drawings, not Jw_cad samples.
        # A layer without its own mark in the "x" group 2: refused by default, changed with allow_protected=True.
        self.assertEqual(self.refusal(lambda: CadDocument.open(G0).set_layer_state(2, 3, 'hidden')),
                         (ValueError, PARENT_REFUSAL))
        self.check_one_state_byte(G0, 2, 3, 48 + 148 * 2 + 24, True)
        # A layer with its own mark ("/" or "x") in the "/" group 1 and in the "x" group 2. The parent mark alone
        # already refuses the change by default, so these show that allow_protected=True lets them change.
        for group in (1, 2):
            for mark in (1, 2):
                with self.subTest(group=group, mark=mark):
                    state = 48 + 148 * group + 8 * 4
                    source = self.synthetic(f'marked_layer_{group}_{mark}.jww', {state + 4: mark})
                    document = CadDocument.open(source)
                    self.assertEqual(document.header['layer_groups'][group]['layers'][4]['protect'], mark)
                    self.assertEqual(self.refusal(lambda: document.set_layer_state(group, 4, 'hidden')),
                                     (ValueError, PARENT_REFUSAL))
                    self.check_one_state_byte(source, group, 4, state, True)

    def test_group_holding_a_marked_layer(self):
        # Only the group's own mark counts for a group change (as before #138): groups 3 and 4 of g0 have no mark but
        # hold the "/" and "x" layer 1; they change by default and every mark stays. No Jw_cad sample covers this.
        for group in (3, 4):
            with self.subTest(group):
                self.check_one_state_byte(G0, group, None, 28 + 148 * group, False)

    def test_unknown_protection_values_are_refused(self):
        for where in ('group', 'layer', 'parent'):
            with self.subTest(where):
                document = CadDocument.open(G0)
                groups = document.header['layer_groups']
                if where == 'group':
                    groups[5]['protect'] = 3
                    call = lambda: document.set_group_state(5, 'hidden', allow_protected=True)
                elif where == 'layer':
                    groups[5]['layers'][2]['protect'] = 4
                    call = lambda: document.set_layer_state(5, 2, 'hidden', allow_protected=True)
                else:
                    groups[5]['protect'] = 3
                    call = lambda: document.set_layer_state(5, 2, 'hidden', allow_protected=True)
                value = 4 if where == 'layer' else 3
                self.assertEqual(self.refusal(call), (ValueError, f'Unknown protection value {value} on the group/layer'))

    def test_writing_state_and_argument_type(self):
        document = CadDocument.open(G0)
        self.assertEqual(self.refusal(lambda: document.set_group_state(0, 'hidden', allow_protected=True)),
                         (ValueError, 'Writing-group/layer selection cannot be changed by display-state API'))
        self.assertEqual(self.refusal(lambda: document.set_group_state(2, 'hidden', allow_protected=1)),
                         (TypeError, 'allow_protected must be True or False'))
        self.assertEqual(self.refusal(lambda: document.set_display_states(groups={2: 'hidden'}, allow_protected='yes')),
                         (TypeError, 'allow_protected must be True or False'))
        self.assertEqual(self.refusal(lambda: document.set_group_state(1, 'hidden', True))[0], TypeError)  # keyword only
        # moving the write target to a protected group is still refused, with or without allow_protected
        self.assertEqual(self.refusal(lambda: document.set_display_states(write_target=(1, 0), allow_protected=True)),
                         self.refusal(lambda: CadDocument.open(G0).set_write_target(1, 0)))
        self.assertIsNotNone(self.refusal(lambda: CadDocument.open(G0).set_write_target(1, 0)))

    CHANGES = dict(groups={1: 'display_only', 2: 'hidden'},
                   layers={(3, 1): 'hidden', (4, 1): 'display_only', (1, 2): 'hidden', (2, 5): 'display_only'})

    def one_by_one(self, document, allow):
        for g, state in self.CHANGES['groups'].items():
            document.set_group_state(g, state, allow_protected=allow)
        for (g, l), state in self.CHANGES['layers'].items():
            document.set_layer_state(g, l, state, allow_protected=allow)

    def plan_actions(self, allow):
        actions = [dict(op='set_group_state', kwargs=dict(layer_group=g, state=s, allow_protected=allow))
                   for g, s in self.CHANGES['groups'].items()]
        actions += [dict(op='set_layer_state', kwargs=dict(layer_group=g, layer=l, state=s, allow_protected=allow))
                    for (g, l), s in self.CHANGES['layers'].items()]
        return actions

    def run_plan(self, actions, name):
        source = self.folder / f'{name}.source.jww'
        source.write_bytes(G0.read_bytes())
        receipt = write_plan(CadDocument.open(source), [], actions, self.folder / name, self.folder / f'{name}.plan.json')
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        return self.folder / name

    def test_three_ways_give_the_same_bytes(self):
        single = CadDocument.open(G0)
        self.one_by_one(single, True)
        batch = CadDocument.open(G0)
        batch.set_display_states(**self.CHANGES, allow_protected=True)
        plan = self.run_plan(self.plan_actions(True), 'plan.jww')
        expected = self.saved(single, 'single.jww').read_bytes()
        self.assertEqual(self.saved(batch, 'batch.jww').read_bytes(), expected)
        self.assertEqual(plan.read_bytes(), expected)
        self.assertEqual(len(differences(self.folder / 'single.jww', G0)), 6)

    def test_plan_with_a_wrong_allow_protected_is_not_written(self):
        # a value other than True/False, or allow_protected on set_write_target, makes no plan (#138)
        for name, actions in (
                ('yes', [dict(op='set_group_state', kwargs=dict(layer_group=2, state='hidden', allow_protected='yes'))]),
                ('one', [dict(op='set_layer_state', kwargs=dict(layer_group=4, layer=1, state='hidden', allow_protected=1))]),
                ('write', [dict(op='set_write_target', kwargs=dict(layer_group=5, layer=0, allow_protected=True))])):
            with self.subTest(name):
                with self.assertRaises(TypeError) as caught:
                    self.run_plan(actions, f'{name}.jww')
                if name != 'write':
                    self.assertEqual(str(caught.exception), 'allow_protected must be True or False')
                self.assertFalse((self.folder / f'{name}.jww').exists())
                self.assertFalse((self.folder / f'{name}.jww.plan.json').exists())

    def test_plan_allow_protected_per_action(self):
        # allow_protected belongs to each action: the second action has none and stops the plan (no files written)
        actions = [dict(op='set_group_state', kwargs=dict(layer_group=2, state='hidden', allow_protected=True)),
                   dict(op='set_layer_state', kwargs=dict(layer_group=4, layer=1, state='hidden'))]
        with self.assertRaises(ValueError) as caught:
            self.run_plan(actions, 'mixed.jww')
        self.assertEqual(str(caught.exception), X_REFUSAL)
        self.assertFalse((self.folder / 'mixed.jww').exists())
        self.assertFalse((self.folder / 'mixed.jww.plan.json').exists())

    def test_plan_records_allow_protected_and_the_marks(self):
        actions = self.plan_actions(True)
        actions[0]['kwargs'].pop('allow_protected')        # group 1 ("/") without the argument
        source = self.folder / 'record.source.jww'
        source.write_bytes(G0.read_bytes())
        receipt = write_plan(CadDocument.open(source), [], actions, self.folder / 'record.jww',
                             self.folder / 'record.plan.json')
        plan = json.loads(Path(receipt['path']).read_text(encoding='utf-8'))
        rows = {(r['layer_group'], r.get('layer')): r for r in plan['resource_targets']
                if r['kind'] in ('set_group_state', 'set_layer_state')}
        self.assertNotIn('allow_protected', rows[1, None])
        self.assertNotIn('protection_at_plan_start', rows[1, None])
        self.assertEqual((rows[2, None]['allow_protected'], rows[2, None]['protection_at_plan_start']),
                         (True, dict(layer_group=2)))
        self.assertEqual(rows[4, 1]['protection_at_plan_start'], dict(layer_group=0, layer=2))
        self.assertEqual(rows[1, 2]['protection_at_plan_start'], dict(layer_group=1, layer=0))

    def test_common_result_plan(self):
        # schema5 plans apply action by action with per-action records; allow_protected goes the same way
        from jwwkit.edit_result import execute_plan_result, write_edit_plan
        source = self.folder / 'common.source.jww'
        source.write_bytes(G0.read_bytes())
        output = self.folder / 'common.jww'
        planned = write_edit_plan(CadDocument.open(source), [], self.plan_actions(True), output,
                                  self.folder / 'common.plan.json')
        self.assertEqual(planned['status'], 'planned', planned.get('rejections'))
        done = execute_plan_result(self.folder / 'common.plan.json', approved_sha256=planned['plan']['sha256'])
        self.assertEqual(done['status'], 'applied', done.get('rejections'))
        single = CadDocument.open(G0)
        self.one_by_one(single, True)
        self.assertEqual(output.read_bytes(), self.saved(single, 'common_single.jww').read_bytes())
        refused = write_edit_plan(CadDocument.open(source), [], self.plan_actions(False), self.folder / 'common2.jww',
                                  self.folder / 'common2.plan.json')
        self.assertEqual(refused['status'], 'rejected')
        self.assertFalse((self.folder / 'common2.jww').exists())

    def test_layer_tidy_sample_settings(self):
        # #138: layer_tidy passes no allow_protected; a "/" group takes the sample state, an "x" group is listed
        from jwwkit import layer_tidy
        sample = CadDocument.open(G0)
        sample.set_entity_attributes(0, layer_group=1, layer=0)
        sample.set_entity_attributes(1, layer_group=2, layer=0)
        sample.set_group_state(1, 'hidden')
        sample.set_group_state(2, 'hidden', allow_protected=True)
        sample_path = self.saved(sample, 'tidy_sample.jww')
        target = CadDocument.open(G0)
        target.set_entity_attributes(0, layer_group=5, layer=0)
        target.set_entity_attributes(1, layer_group=6, layer=0)
        target_path = self.saved(target, 'tidy_target.jww')
        settings = layer_tidy.analyze(sample_path, target_path, group_settings='sample')['review']['settings']
        self.assertEqual(settings['changes'], [dict(op='set_group_state', layer_group=1, state=0)])
        self.assertEqual([(r['op'], r['layer_group']) for r in settings['refused']], [('set_group_state', 2)])
        receipt = layer_tidy.write_plan(sample_path, target_path, self.folder / 'tidy_out.jww',
                                        self.folder / 'tidy_plan.json', group_settings='sample')
        execute_plan(receipt['plan']['path'], approved_sha256=receipt['plan']['sha256'])
        out = CadDocument.open(self.folder / 'tidy_out.jww')
        self.assertEqual([out.get_group_state(g)['state'] for g in (1, 2)], ['hidden', 'editable'])
        self.assertEqual([out.header['layer_groups'][g]['protect'] for g in (1, 2)], [1, 2])
        self.assertEqual([(e.attributes['layer_group'], e.attributes['layer']) for e in out.entities[:2]],
                         [(1, 0), (2, 0)])

    def test_three_ways_refuse_alike(self):
        single = self.refusal(lambda: self.one_by_one(CadDocument.open(G0), False))
        self.assertEqual(single, (ValueError, X_REFUSAL))   # group 2 comes after group 1, which "/" lets change
        document = CadDocument.open(G0)
        self.assertEqual(self.refusal(lambda: document.set_display_states(**self.CHANGES)), single)
        self.assertEqual(marks(document), marks(CadDocument.open(G0)))
        with self.assertRaises(ValueError) as caught:
            self.run_plan(self.plan_actions(False), 'refused.jww')
        self.assertEqual(str(caught.exception), X_REFUSAL)
        self.assertFalse((self.folder / 'refused.jww').exists())


if __name__ == '__main__':
    unittest.main()
