"""#76: move_entities and the plan's set_entity_attributes check every element in order and store the element list
once at the end. Same results, same refusals (first refused element, same error), and nothing changes on a refusal."""
import unittest
from dataclasses import replace

from jwwkit import CadDocument
from jwwkit.model.common_entities import model_entity
from jwwkit.model.editing import entity_record, set_entities_attributes
from jwwkit.safe_edit import execute_plan, write_plan
from test_v600_schema700 import TempDirTestCase, fixture


def with_record(doc, index, change):
    """Replace one element's stored record in memory (a record jwwkit refuses to move)."""
    record = entity_record(doc.entities[index]); change(record)
    updated = model_entity(record)
    entities = list(doc.entities)
    entities[index] = replace(entities[index], attributes=updated.attributes, geometry=updated.geometry)
    doc.entities = tuple(entities)
    return doc


class BatchCommitTests(TempDirTestCase):
    def drawing(self, texts_at=()):
        """The v700 Jw_cad sample with 8 more lines (and texts at the given positions among them), saved and reopened."""
        doc = CadDocument.open(fixture(700))
        start = len(doc.entities)
        for n in range(8):
            if n in texts_at:
                doc.add_text((n * 10.0, 5.0), content=f'T{n}')
            else:
                doc.add_line((n * 10.0, 0.0), (n * 10.0 + 5.0, 3.0), layer=1)
        path = self.folder / f'base_{len(texts_at)}_{"_".join(map(str, texts_at))}.jww'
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
        for position in (0, 4, 7):
            with self.subTest(position=position):
                path, added = self.drawing(texts_at=(position, 7) if position != 7 else (7,))
                single = CadDocument.open(path)
                with self.assertRaises(ValueError) as expected:
                    single.set_entity_attributes(added[position], width=2)
                target, plan = self.folder / f'planned_{position}.jww', self.folder / f'plan_{position}.json'
                with self.assertRaises(ValueError) as got:
                    write_plan(CadDocument.open(path), added,
                               [dict(op='set_entity_attributes', indices=added, kwargs=dict(width=2))], target, plan)
                self.assertEqual(str(got.exception), str(expected.exception))
                self.assertFalse(target.exists())
                self.assertFalse(plan.exists())
                # The private helper itself leaves the list as it was.
                doc = CadDocument.open(path)
                before = doc.entities
                with self.assertRaises(ValueError) as direct:
                    set_entities_attributes(doc, added, width=2)
                self.assertEqual(str(direct.exception), str(expected.exception))
                self.assertIs(doc.entities, before)

    def test_an_index_given_twice_is_changed_twice_as_by_two_calls(self):
        path, added = self.drawing()
        doc = CadDocument.open(path)
        doc.set_group_scale(2, 50)
        twice = [added[0], added[1], added[0]]
        expected = CadDocument.open(path); expected.set_group_scale(2, 50)
        for i in twice:
            expected.set_entity_attributes(i, layer_group=2, preserve='real')
        set_entities_attributes(doc, twice, layer_group=2, preserve='real')
        self.assertEqual([entity_record(e) for e in doc.entities], [entity_record(e) for e in expected.entities])
        a, b = self.folder / 'twice.jww', self.folder / 'expected.jww'
        doc.save(a); expected.save(b)
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_out_of_range_indices_are_refused_as_before(self):
        path, added = self.drawing()
        doc = CadDocument.open(path)
        before = doc.entities
        for bad in (len(doc.entities), -1, True):
            with self.subTest(index=bad):
                with self.assertRaises(IndexError) as single:
                    CadDocument.open(path).set_entity_attributes(bad, layer=2)
                with self.assertRaises(IndexError) as got:
                    set_entities_attributes(doc, [added[0], bad], layer=2)
                self.assertEqual(str(got.exception), str(single.exception))
                self.assertIs(doc.entities, before)


if __name__ == '__main__':
    unittest.main()
