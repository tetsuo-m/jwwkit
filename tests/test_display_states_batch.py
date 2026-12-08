"""#121: CadDocument.set_display_states and the plan engine change many display states with one check.

The same changes made one call at a time and in one set_display_states call give the same saved bytes; every
refusal is the one the single method gives, and a refused call leaves the drawing unchanged.
"""
import json
import unittest
from pathlib import Path
from unittest import mock

from jwwkit import CadDocument
from jwwkit.model import display_state
from jwwkit.safe_edit import execute_plan, write_plan
from jwwkit.writer import preserved
from test_v600_schema700 import TempDirTestCase

HERE = Path(__file__).resolve().parent / 'fixtures'
D0 = HERE / 'jwcad_dimensions' / 'd0.jww'          # v700, write target (0, 0), Jw_cad's settings texts
V600 = HERE / 'jwcad_saved' / 'jwcad10036_save_v600.jww'


def one_by_one(document, write_target=None, groups=None, layers=None):
    if write_target is not None:
        document.set_write_target(*write_target)
    for g, state in (groups or {}).items():
        document.set_group_state(g, state)
    for (g, l), state in (layers or {}).items():
        document.set_layer_state(g, l, state)


class DisplayStatesBatchTests(TempDirTestCase):
    def saved(self, document, name):
        # save never overwrites, so every save gets its own file
        self.saves = getattr(self, 'saves', 0) + 1
        path = self.folder / f'{self.saves}_{name}'
        document.save(path)
        return path.read_bytes()

    def refusal(self, call):
        try:
            call()
        except (ValueError, TypeError) as exc:
            return type(exc), str(exc)
        return None

    CASES = [
        ('states only', D0, dict(groups={1: 'display_only', 2: 'hidden', 0xF: 'hidden'},
                                 layers={(0, 5): 'hidden', (3, 1): 'display_only', (0xC, 4): 'display_only'})),
        ('move only', D0, dict(write_target=(1, 2))),
        ('move to another group, then the old write group', D0,
         dict(write_target=(1, 0), groups={0: 'display_only', 2: 'hidden'}, layers={(1, 5): 'hidden', (0, 3): 'hidden'})),
        ('move in the group, then the old write layer', D0,
         dict(write_target=(0, 2), groups={1: 'display_only'}, layers={(0, 0): 'hidden', (4, 4): 'display_only'})),
        ('integer states and no-op entries', D0, dict(groups={0: 'writing', 1: 2, 4: 0}, layers={(0, 0): 3, (2, 2): 1})),
        ('v600 states only', V600, dict(groups={1: 'hidden'}, layers={(0, 3): 'display_only', (5, 5): 'hidden'})),
    ]

    def test_same_bytes_as_one_call_at_a_time(self):
        for label, source, changes in self.CASES:
            with self.subTest(label):
                single = CadDocument.open(source)
                one_by_one(single, **changes)
                batch = CadDocument.open(source)
                batch.set_display_states(**changes)
                self.assertEqual(batch.header, single.header)
                self.assertEqual(self.saved(batch, 'batch.jww'), self.saved(single, 'single.jww'))

    def test_checked_once(self):
        changes = self.CASES[2][2]
        document = CadDocument.open(D0)
        with mock.patch.object(preserved, '_document_bytes', wraps=preserved._document_bytes) as checks:
            document.set_display_states(**changes)
        self.assertEqual(checks.call_count, 1)
        document = CadDocument.open(D0)
        with mock.patch.object(preserved, '_document_bytes', wraps=preserved._document_bytes) as checks:
            one_by_one(document, **changes)
        self.assertEqual(checks.call_count, 1 + len(changes['groups']) + len(changes['layers']))

    def test_nothing_to_change_is_not_checked(self):
        document = CadDocument.open(D0)
        before = self.saved(document, 'before.jww')
        with mock.patch.object(preserved, '_document_bytes', wraps=preserved._document_bytes) as checks:
            document.set_display_states(write_target=(0, 0), groups={1: 'editable'})
            document.set_display_states()
        self.assertEqual(checks.call_count, 0)
        self.assertEqual(self.saved(document, 'after.jww'), before)

    REFUSED = [
        ('writing state', D0, dict(groups={1: 'writing'})),
        ('from the writing state', D0, dict(groups={0: 'hidden'})),
        ('write layer', D0, dict(layers={(0, 0): 'hidden'})),
        ('unknown state', D0, dict(layers={(1, 1): 'half'})),
        ('bool state', D0, dict(groups={1: True})),
        ('group number', D0, dict(groups={16: 'hidden'})),
        ('layer number', D0, dict(layers={(1, 16): 'hidden'})),
        ('string group', D0, dict(groups={'1': 'hidden'})),
        ('move number', D0, dict(write_target=(0, 16))),
        ('move on v600', V600, dict(write_target=(1, 0), groups={2: 'hidden'})),
    ]

    def test_refusals_are_those_of_the_single_methods(self):
        for label, source, changes in self.REFUSED:
            with self.subTest(label):
                single = self.refusal(lambda: one_by_one(CadDocument.open(source), **changes))
                self.assertIsNotNone(single)
                self.assertEqual(self.refusal(lambda: CadDocument.open(source).set_display_states(**changes)), single)

    def test_protected_group_is_refused_like_the_single_method(self):
        def protected():
            document = CadDocument.open(D0)
            document.header['layer_groups'][4]['protect'] = 1   # in memory only: refused before any check
            return document
        single = self.refusal(lambda: protected().set_group_state(4, 'hidden'))
        self.assertEqual(single, (ValueError, 'Protected group/layer display changes are unverified'))
        self.assertEqual(self.refusal(lambda: protected().set_display_states(groups={4: 'hidden'})), single)
        # With an earlier change, the single calls stop there on the edited header (protect was set in memory);
        # set_display_states stops at the same change with the same message.
        changes = dict(groups={1: 'hidden', 4: 'hidden'})
        self.assertEqual(self.refusal(lambda: protected().set_display_states(**changes)),
                         self.refusal(lambda: one_by_one(protected(), **changes)))
        self.assertEqual(self.refusal(lambda: protected().set_display_states(write_target=(4, 0))),
                         self.refusal(lambda: protected().set_write_target(4, 0)))

    def test_drawing_wide_refusals_come_at_the_same_change(self):
        # The save's drawing-wide checks run after each change, as each single call's save check does: the
        # refusal is the one the first real change gets, not a later entry's own refusal.
        def metadata():
            return CadDocument.open(D0, include_metadata=True)

        def edited_header():
            document = CadDocument.open(D0)
            document.header['layer_groups'][5]['state'] = 1     # edited directly, not through the API
            return document

        def unverified():
            document = CadDocument.open(D0)
            document.diagnostics = tuple(document.diagnostics) + ('test: unverified structure',)
            return document

        for label, opened, changes in [
                ('metadata', metadata, dict(groups={1: 'hidden', 0: 'hidden'})),
                ('edited header', edited_header, dict(groups={2: 'hidden', 5: 2})),
                ('edited header, later refusal', edited_header, dict(groups={2: 'hidden', 0: 'hidden'})),
                ('unverified structure', unverified, dict(write_target=(0, 2), layers={(0, 2): 'hidden'})),
                # the read-only save path (_document_checks gives None): refused at the first change
                ('v600 with metadata', lambda: CadDocument.open(V600, include_metadata=True),
                 dict(groups={1: 'hidden', 0: 'hidden'}))]:
            with self.subTest(label):
                single = self.refusal(lambda: one_by_one(opened(), **changes))
                self.assertIsNotNone(single)
                document = opened()
                before = json.dumps(document.header, sort_keys=True, default=str)
                self.assertEqual(self.refusal(lambda: document.set_display_states(**changes)), single)
                self.assertEqual(json.dumps(document.header, sort_keys=True, default=str), before)

    def test_wrong_shapes_are_refused(self):
        document = CadDocument.open(D0)
        for kwargs in (dict(write_target=[1, 0]), dict(write_target=(1,)), dict(groups=[(1, 'hidden')]),
                       dict(layers={1: 'hidden'}), dict(layers={(1, 2, 3): 'hidden'})):
            with self.subTest(kwargs=kwargs), self.assertRaises(TypeError):
                document.set_display_states(**kwargs)

    def test_a_refusal_anywhere_changes_nothing(self):
        good = dict(write_target=(1, 0), groups={0: 'display_only', 2: 'hidden'})
        for label, changes in [
                ('first', dict(groups={16: 'hidden', 2: 'hidden'})),
                ('middle', dict(write_target=(1, 0), groups={0: 'display_only', 1: 'hidden', 2: 'hidden'})),
                ('last', dict(good, layers={(3, 3): 'hidden', (1, 0): 'hidden'})),
                ('move', dict(write_target=(16, 0), groups={2: 'hidden'}))]:
            with self.subTest(label):
                document = CadDocument.open(D0)
                before = self.saved(document, 'before.jww')
                header = json.dumps(document.header, sort_keys=True)
                with self.assertRaises(ValueError):
                    document.set_display_states(**changes)
                self.assertEqual(json.dumps(document.header, sort_keys=True), header)
                self.assertEqual((document._state_edits, document._write_moves), ({}, ()))
                self.assertEqual(self.saved(document, 'after.jww'), before)

    def test_a_failed_final_check_changes_nothing(self):
        document = CadDocument.open(D0)
        before = self.saved(document, 'before.jww')
        with mock.patch.object(preserved, '_document_bytes', side_effect=ValueError('final check')):
            with self.assertRaisesRegex(ValueError, 'final check'):
                document.set_display_states(write_target=(1, 0), groups={0: 'hidden'}, layers={(2, 2): 'hidden'})
        self.assertEqual((document._state_edits, document._write_moves), ({}, ()))
        self.assertEqual(self.saved(document, 'after.jww'), before)

    def test_write_target_goes_first(self):
        # One at a time, a state change before the move is refused for the groups the move touches;
        # set_display_states always moves first, as a call order of move-then-states would.
        document = CadDocument.open(D0)
        document.set_group_state(1, 'display_only')
        with self.assertRaisesRegex(ValueError, 'move the write group/layer first'):
            document.set_write_target(1, 0)
        # A move inside group 0 frees its old write layer (0, 0); its state then changes in the same call.
        changes = dict(write_target=(0, 2), groups={1: 'hidden'}, layers={(0, 0): 'display_only'})
        batch = CadDocument.open(D0)
        batch.set_display_states(**changes)
        single = CadDocument.open(D0)
        one_by_one(single, **changes)
        self.assertEqual(self.saved(batch, 'batch.jww'), self.saved(single, 'single.jww'))
        self.assertEqual(batch.get_layer_state(0, 0)['state'], 'display_only')
        self.assertEqual(batch.get_layer_state(0, 2)['state'], 'writing')


class PlanBatchTests(TempDirTestCase):
    ACTIONS = [dict(op='set_write_target', kwargs=dict(layer_group=0, layer=2)),
               dict(op='set_group_state', kwargs=dict(layer_group=1, state='display_only')),
               dict(op='set_layer_state', kwargs=dict(layer_group=0, layer=0, state='hidden')),
               dict(op='set_group_name', kwargs=dict(layer_group=3, name='x')),
               dict(op='set_layer_state', kwargs=dict(layer_group=5, layer=5, state='hidden')),
               dict(op='set_group_state', kwargs=dict(layer_group=6, state='hidden'))]

    def run_plan(self, actions, name):
        path = self.folder / 'src.jww'
        if not path.exists():
            path.write_bytes(D0.read_bytes())
        receipt = write_plan(CadDocument.open(path), [], actions, self.folder / name, self.folder / f'{name}.plan.json')
        return execute_plan(receipt['path'], approved_sha256=receipt['sha256'])

    def test_plan_gives_the_bytes_of_one_call_at_a_time(self):
        self.run_plan(self.ACTIONS, 'plan.jww')
        single = CadDocument.open(D0)
        for a in self.ACTIONS:
            getattr(single, a['op'])(**a['kwargs'])
        single.save(self.folder / 'single.jww')
        self.assertEqual((self.folder / 'plan.jww').read_bytes(), (self.folder / 'single.jww').read_bytes())

    def test_runs_of_display_actions_are_checked_once(self):
        # Two runs (split by the group name action): two checks for six actions, not five.
        calls = []
        real = display_state.apply_in_order

        def counted(document, actions):
            calls.append([a[0] for a in actions])
            return real(document, actions)

        with mock.patch.object(display_state, 'apply_in_order', counted):
            self.run_plan(self.ACTIONS, 'plan.jww')
        # write_plan's dry run and execute_plan each apply the plan once.
        self.assertEqual(calls, [['set_write_target', 'set_group_state', 'set_layer_state'],
                                 ['set_layer_state', 'set_group_state']] * 2)

    def test_write_target_moved_twice_in_one_run(self):
        # Only the final state is written out: moving the write target twice (in the group, then to another
        # group) gives the bytes of one call at a time.
        actions = [dict(op='set_write_target', kwargs=dict(layer_group=0, layer=2)),
                   dict(op='set_layer_state', kwargs=dict(layer_group=0, layer=0, state='hidden')),
                   dict(op='set_write_target', kwargs=dict(layer_group=0, layer=3)),
                   dict(op='set_layer_state', kwargs=dict(layer_group=0, layer=2, state='display_only')),
                   dict(op='set_write_target', kwargs=dict(layer_group=1, layer=0)),
                   dict(op='set_group_state', kwargs=dict(layer_group=0, state='display_only'))]
        self.assert_plan_matches_single(actions, 'twice.jww')

    def test_layer_none(self):
        # CadDocument.set_layer_state(g, None, state) changes the group; set_display_states does the same.
        single = CadDocument.open(D0)
        single.set_layer_state(1, None, 'hidden')
        single.set_layer_state(2, 4, 'hidden')
        together = CadDocument.open(D0)
        together.set_display_states(layers={(1, None): 'hidden', (2, 4): 'hidden'})
        self.assertEqual(together.header['layer_groups'][1]['state'], 0)
        single.save(self.folder / 'single_none.jww')
        together.save(self.folder / 'together_none.jww')
        self.assertEqual((self.folder / 'single_none.jww').read_bytes(), (self.folder / 'together_none.jww').read_bytes())
        # write_plan refuses a layer of None before anything is applied, as before #121
        actions = [dict(op='set_layer_state', kwargs=dict(layer_group=1, layer=None, state='hidden'))]
        with self.assertRaises(ValueError):
            self.run_plan(actions, 'none.jww')
        self.assertFalse((self.folder / 'none.jww').exists())

    def assert_plan_matches_single(self, actions, name):
        self.run_plan(actions, name)
        single = CadDocument.open(D0)
        for a in actions:
            getattr(single, a['op'])(**a['kwargs'])
        single.save(self.folder / f'single_{name}')
        self.assertEqual((self.folder / name).read_bytes(), (self.folder / f'single_{name}').read_bytes())

    def test_refused_plan_action_has_the_single_method_message(self):
        path = self.folder / 'src.jww'
        path.write_bytes(D0.read_bytes())
        actions = [dict(op='set_group_state', kwargs=dict(layer_group=2, state='hidden')),
                   dict(op='set_group_state', kwargs=dict(layer_group=0, state='hidden'))]
        with self.assertRaises(ValueError) as caught:
            write_plan(CadDocument.open(path), [], actions, self.folder / 'out.jww', self.folder / 'plan.json')
        single = CadDocument.open(D0)
        single.set_group_state(2, 'hidden')
        with self.assertRaises(ValueError) as expected:
            single.set_group_state(0, 'hidden')
        self.assertEqual(str(caught.exception), str(expected.exception))
        self.assertFalse((self.folder / 'out.jww').exists())


if __name__ == '__main__':
    unittest.main()
