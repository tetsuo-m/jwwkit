"""#88: compare_drawings uses less memory (the final JSON check part by part, the drawings let go before the matching,
no copies of the records in its rows) and returns the same result, with the same first error."""
import json
import math
import unittest
from pathlib import Path

from jwwkit import drawing_comparison as dc

FIXTURES = Path(__file__).resolve().parent / 'fixtures'
PAIRS = [
    (FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww', FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww'),
    (FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v600.jww', FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww'),
    (FIXTURES / 'archicad_dimensions' / 'ac2_resave.jww', FIXTURES / 'archicad_dimensions' / 'ac2_gun1_sou2.jww'),
    (FIXTURES / 'archicad_dimensions' / 'ac2_resave.jww', FIXTURES / 'archicad_dimensions' / 'ac2_move.jww'),
    (FIXTURES / 'sxf_linetypes' / 'sxf_random.jww', FIXTURES / 'sxf_linetypes' / 'sxf_random_gun2_sou1.jww'),
]


def error_of(func):
    try:
        func()
    except Exception as exc:  # noqa: BLE001 - the error is what is compared
        return type(exc), str(exc)
    return None


class ComparisonMemoryTests(unittest.TestCase):
    def test_the_rows_without_copies_give_the_same_result(self):
        """The result is the same text as with the copied rows (the old way), for each pair."""
        original = dc._rows

        def copied(*args, **kwargs):
            kwargs['_copy'] = True
            return original(*args, **kwargs)
        for left, right in PAIRS:
            with self.subTest(left=left.name, right=right.name):
                now = dc._json(dc.compare_drawings(left, right))
                dc._rows = copied
                try:
                    before = dc._json(dc.compare_drawings(left, right))
                finally:
                    dc._rows = original
                self.assertEqual(now, before)

    def test_the_drawings_are_let_go_before_the_matching(self):
        """Both opened drawings are gone (no reference left) when the matching starts, and after the return."""
        import weakref
        original_open, original_signature = dc.CadDocument.open, dc._signature
        opened, alive_at_matching = [], []

        class Opener:
            @staticmethod
            def open(*args, **kwargs):
                doc = original_open(*args, **kwargs)
                opened.append(weakref.ref(doc))
                return doc

        def signature(row):
            if not alive_at_matching:
                alive_at_matching.append([r() is not None for r in opened])
            return original_signature(row)
        real = dc.CadDocument
        dc.CadDocument, dc._signature = Opener, signature
        try:
            for left, right in PAIRS:
                with self.subTest(left=left.name, right=right.name):
                    opened.clear(); alive_at_matching.clear()
                    result = dc.compare_drawings(left, right)
                    self.assertEqual(len(opened), 2)
                    self.assertEqual(alive_at_matching, [[False, False]])
                    self.assertTrue(all(r() is None for r in opened))
                    del result
        finally:
            dc.CadDocument, dc._signature = real, original_signature

    def test_unused_block_definitions_are_reported_as_before(self):
        """outside_selected_references (taken before the matching now): the definitions no selected reference uses,
        in the drawing's order, as before; here one placed and two unused ones."""
        import tempfile
        from jwwkit import CadDocument
        from jwwkit.model.line import Line
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / 'blocks.jww'
            doc = CadDocument.open(FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww')
            numbers = [doc.add_block_definition(f'B{n}', [Line((0, 0), (n + 1, 0))]).number for n in range(3)]
            doc.place_block(numbers[1], (10, 10))
            doc.save(path)
            result = dc.compare_drawings(path, path)
            saved = CadDocument.open(path)
            used = {numbers[1]}
            expected = [d for d in saved._source_records['block_defs'] if d['number'] not in used
                        and d['number'] not in {e.geometry.get('def_number') for e in saved.entities if e.entity_type == 'BLOCK'}]
            outside = result['definitions']['outside_selected_references']
            self.assertTrue(outside['left'])
            self.assertEqual(outside['left'], expected)
            self.assertEqual(outside['right'], expected)
            self.assertEqual({d['number'] for d in outside['left']} & {numbers[0], numbers[2]}, {numbers[0], numbers[2]})

    def test_rows_are_copied_by_default(self):
        """layer_tidy calls _rows itself and keeps using its drawing: the default still copies the records."""
        from jwwkit import CadDocument
        doc = CadDocument.open(PAIRS[2][0])
        copied = dc._rows(doc, dc._scope(None), 'real', (0, 0, 0))
        shared = dc._rows(doc, dc._scope(None), 'real', (0, 0, 0), _copy=False)
        self.assertTrue(copied)
        self.assertEqual(len(copied), len(shared))
        for row, again, entity in zip(copied, shared, doc.entities):
            self.assertIsNot(row['raw_record'], entity.raw)
            self.assertEqual(row['raw_record'], entity.raw)
            self.assertIs(again['raw_record'], entity.raw)
            self.assertEqual(row['geometry_paper_mm'], again['geometry_paper_mm'])
        self.assertEqual(dc._json(copied), dc._json(shared))

    def test_the_final_check_raises_the_first_error_of_the_whole_text(self):
        good = dict(b=[1, 2.5, 'x'], a=dict(z=None, y=[True]), c='text')
        self.assertIsNone(error_of(lambda: dc._check_json(good)))
        cases = [
            dict(a=[1, math.nan], b=[object()]),           # nan in the first sorted key's list
            dict(a=[1, 2], b=[{'k': math.inf}], c=[object()]),
            dict(a=[1, {1: 'int key'}], b=[math.nan]),     # a non-text key inside, then nan later
            dict(b=[object()], a=dict(x=math.nan)),         # sorted keys: 'a' is written first
            {1: 'not a text key at the top', 'a': [math.nan]},
            [math.nan, object()],
            dict(a=(1, set())),
        ]
        loop = []; loop.append(loop)
        cases.append(dict(a=[1, loop]))                     # a circular reference
        back = dict(x=1); back['b'] = [back]
        cases.append(back)                                  # a reference back to the top mapping
        for value in cases:
            with self.subTest(value=repr(value)[:60]):
                expected = error_of(lambda: dc._json(value))
                self.assertIsNotNone(expected)
                self.assertEqual(error_of(lambda: dc._check_json(value)), expected)

    def test_a_matching_error_still_comes_before_a_settings_error(self):
        """The settings are taken before the matching now; their error is raised where it was raised before."""
        left, right = PAIRS[2]  # elements on other layers: the matching examines candidates
        original = dc._settings

        def broken(*args, **kwargs):
            raise ValueError('settings error')
        dc._settings = broken
        try:
            self.assertEqual(error_of(lambda: dc.compare_drawings(left, right, max_candidate_pairs=1)),
                             (ValueError, 'Candidate limit exceeded; narrow scopes or raise explicit limit'))
            self.assertEqual(error_of(lambda: dc.compare_drawings(left, right)), (ValueError, 'settings error'))
        finally:
            dc._settings = original

    def test_write_comparison_is_unchanged(self):
        import tempfile
        left, right = PAIRS[2]
        result = dc.compare_drawings(left, right)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'result.json'
            dc.write_comparison(result, path)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), json.loads(dc._json(result)))


if __name__ == '__main__':
    unittest.main()
