"""#76: move_entities and the plan's set_entity_attributes check every element in order and store the element list
once at the end. Same results, same refusals (first refused element, same error), and nothing changes on a refusal."""
import unittest
from pathlib import Path
from dataclasses import replace

from jwwkit import CadDocument
from jwwkit.model.common_entities import model_entity
from jwwkit.model.editing import entity_record, _set_attributes_in_order
from jwwkit.safe_edit import execute_plan, write_plan
from test_v600_schema700 import TempDirTestCase, fixture

ARCHICAD = Path(__file__).resolve().parent / 'fixtures' / 'archicad_dimensions'


def with_record(doc, index, change):
    """Replace one element's stored record in memory (a record jwwkit refuses to move)."""
    record = entity_record(doc.entities[index]); change(record)
    updated = model_entity(record)
    entities = list(doc.entities)
    entities[index] = replace(entities[index], attributes=updated.attributes, geometry=updated.geometry)
    doc.entities = tuple(entities)
    return doc


class BatchCommitTests(TempDirTestCase):
    def drawing(self, texts_at=(), solids_at=()):
        """The v700 Jw_cad sample with 8 more lines (texts and circular solids at the given positions among them),
        saved and reopened."""
        doc = CadDocument.open(fixture(700))
        start = len(doc.entities)
        for n in range(8):
            if n in texts_at:
                doc.add_text((n * 10.0, 5.0), content=f'T{n}')
            elif n in solids_at:
                doc.add_circle_solid((n * 10.0, 5.0), 2.0)
            else:
                doc.add_line((n * 10.0, 0.0), (n * 10.0 + 5.0, 3.0), layer=1)
        path = self.folder / f'base_{"_".join(map(str, texts_at))}_{"_".join(map(str, solids_at))}.jww'
        doc.save(path)
        return path, list(range(start, start + 8))

    def test_move_entities_saves_the_bytes_of_one_by_one_moves(self):
        path, added = self.drawing()
        whole = CadDocument.open(path)
        indices = []
        for i in range(len(whole.entities)):
            probe = CadDocument.open(path)
            try:
                probe.move_entity(i, (10, 5))
            except ValueError:
                continue
            indices.append(i)
        self.assertTrue(set(added) <= set(indices))
        together = CadDocument.open(path)
        returned = together.move_entities(indices, (10, 5))
        one_by_one = CadDocument.open(path)
        singles = [one_by_one.move_entity(i, (10, 5)) for i in indices]
        self.assertEqual([entity_record(e) for e in returned], [entity_record(e) for e in singles])
        self.assertTrue(all(together.entities[i] is r for i, r in zip(indices, returned)))
        a, b = self.folder / 'together.jww', self.folder / 'one_by_one.jww'
        together.save(a); one_by_one.save(b)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertNotEqual(a.read_bytes(), path.read_bytes())

    def test_a_refused_move_raises_the_first_refusal_and_changes_nothing(self):
        path, added = self.drawing()
        for position in (0, 4, 7):
            with self.subTest(position=position):
                doc = with_record(CadDocument.open(path), added[position],
                                  lambda r: r['base'].__setitem__('pen_color', 125))
                if position != 7:  # a second refused element after the first: the first one is reported
                    doc = with_record(doc, added[7], lambda r: r['base'].__setitem__('pen_style', 49))
                single = with_record(CadDocument.open(path), added[position],
                                     lambda r: r['base'].__setitem__('pen_color', 125))
                with self.assertRaises(ValueError) as expected:
                    single.move_entity(added[position], (10, 5))
                self.assertEqual(str(expected.exception), 'Color is not defined in this drawing: 125')
                if position != 7:  # the later refusal has another message
                    later = with_record(CadDocument.open(path), added[7],
                                        lambda r: r['base'].__setitem__('pen_style', 49))
                    with self.assertRaises(ValueError) as other:
                        later.move_entity(added[7], (10, 5))
                    self.assertNotEqual(str(other.exception), str(expected.exception))
                before = doc.entities
                records = [entity_record(e) for e in before]
                with self.assertRaises(ValueError) as got:
                    doc.move_entities(added, (10, 5))
                self.assertEqual(str(got.exception), str(expected.exception))
                self.assertIs(doc.entities, before)
                self.assertEqual([entity_record(e) for e in doc.entities], records)

    def test_the_plan_sets_attributes_like_one_call_per_element(self):
        path, added = self.drawing()
        target, plan = self.folder / 'planned.jww', self.folder / 'plan.json'
        receipt = write_plan(CadDocument.open(path), added,
                             [dict(op='set_entity_attributes', indices=added, kwargs=dict(layer=3, color=5))],
                             target, plan)
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        one_by_one = CadDocument.open(path)
        for i in added:
            one_by_one.set_entity_attributes(i, layer=3, color=5)
        expected = self.folder / 'one_by_one.jww'
        one_by_one.save(expected)
        self.assertEqual(target.read_bytes(), expected.read_bytes())

    def test_a_refused_plan_raises_the_first_refusal_and_writes_nothing(self):
        # A linetype change: a text is refused with one message, a circular solid after it with another one.
        for position in (0, 4, 7):
            with self.subTest(position=position):
                path, added = self.drawing(texts_at=(position,), solids_at=(7,) if position != 7 else ())
                single = CadDocument.open(path)
                with self.assertRaises(ValueError) as expected:
                    single.set_entity_attributes(added[position], linetype=2)
                self.assertIn('TEXT/POINT/BLOCK', str(expected.exception))
                if position != 7:
                    with self.assertRaises(ValueError) as later:
                        CadDocument.open(path).set_entity_attributes(added[7], linetype=2)
                    self.assertNotEqual(str(later.exception), str(expected.exception))
                target, plan = self.folder / f'planned_{position}.jww', self.folder / f'plan_{position}.json'
                with self.assertRaises(ValueError) as got:
                    write_plan(CadDocument.open(path), added,
                               [dict(op='set_entity_attributes', indices=added, kwargs=dict(linetype=2))], target, plan)
                self.assertEqual(str(got.exception), str(expected.exception))
                self.assertFalse(target.exists())
                self.assertFalse(plan.exists())
                # The private helper itself leaves the list as it was.
                doc = CadDocument.open(path)
                before = doc.entities
                with self.assertRaises(ValueError) as direct:
                    _set_attributes_in_order(doc, added, linetype=2)
                self.assertEqual(str(direct.exception), str(expected.exception))
                self.assertIs(doc.entities, before)
                after, opened = self.folder / f'after_{position}.jww', self.folder / f'opened_{position}.jww'
                doc.save(after); CadDocument.open(path).save(opened)
                self.assertEqual(after.read_bytes(), opened.read_bytes())

    def test_an_index_given_twice_reads_the_element_left_by_the_first_change(self):
        """The second change of an index reads the element after the first one: an Archicad-shape dimension moved to
        layer 3 is then already there, so the second call keeps it as it is (PR #79) and returns the same object."""
        path = ARCHICAD / 'ac2_resave.jww'
        doc = CadDocument.open(path)
        dims = [i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION']
        twice = [dims[0], dims[1], dims[0]]
        first = doc.entities[dims[0]]
        results = _set_attributes_in_order(doc, twice, layer=3)
        self.assertIsNot(results[0], first)
        self.assertIs(results[2], results[0])
        self.assertIs(doc.entities[dims[0]], results[0])
        expected = CadDocument.open(path)
        calls = [expected.set_entity_attributes(i, layer=3) for i in twice]
        self.assertIs(calls[2], calls[0])
        a, b = self.folder / 'twice.jww', self.folder / 'expected.jww'
        doc.save(a); expected.save(b)
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_a_plan_selecting_an_index_twice_saves_the_bytes_of_the_calls(self):
        path = ARCHICAD / 'ac2_resave.jww'
        doc = CadDocument.open(path)
        dims = [i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION']
        twice = [dims[0], dims[1], dims[0]]
        target, plan = self.folder / 'twice_planned.jww', self.folder / 'twice_plan.json'
        receipt = write_plan(doc, sorted(set(twice)),
                             [dict(op='set_entity_attributes', indices=twice, kwargs=dict(layer=3))], target, plan)
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        expected = CadDocument.open(path)
        for i in twice:
            expected.set_entity_attributes(i, layer=3)
        saved = self.folder / 'twice_calls.jww'
        expected.save(saved)
        self.assertEqual(target.read_bytes(), saved.read_bytes())

    def test_many_elements_are_stored_once(self):
        """move_entities and the plan's set_entity_attributes do not store element by element (the #76 change)."""
        from jwwkit.model import editing
        path, added = self.drawing()
        original = editing.store
        def refuse(*args, **kwargs):
            raise AssertionError('stored element by element')
        editing.store = refuse
        try:
            CadDocument.open(path).move_entities(added, (10, 5))
            target, plan = self.folder / 'once.jww', self.folder / 'once.json'
            receipt = write_plan(CadDocument.open(path), added,
                                 [dict(op='set_entity_attributes', indices=added, kwargs=dict(layer=3))], target, plan)
            execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
            with self.assertRaises(AssertionError):
                CadDocument.open(path).move_entity(added[0], (10, 5))  # the public one-element call stores
        finally:
            editing.store = original

    def test_out_of_range_indices_raise_the_same_error(self):
        # Same error type and message as the public call; unlike calls one by one, nothing before it changes
        # (the plan never gets here: alias_indices gives valid indices only).
        path, added = self.drawing()
        doc = CadDocument.open(path)
        before = doc.entities
        for bad in (len(doc.entities), -1, True):
            with self.subTest(index=bad):
                with self.assertRaises(IndexError) as single:
                    CadDocument.open(path).set_entity_attributes(bad, layer=2)
                with self.assertRaises(IndexError) as got:
                    _set_attributes_in_order(doc, [added[0], bad], layer=2)
                self.assertEqual(str(got.exception), str(single.exception))
                self.assertIs(doc.entities, before)


if __name__ == '__main__':
    unittest.main()
