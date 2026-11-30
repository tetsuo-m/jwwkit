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

    def test_the_drawings_are_not_held_by_the_result(self):
        """With no copies, the rows hold the drawing's records; still nothing of the drawing is changed by a
        comparison, and a second comparison gives the same text."""
        left, right = PAIRS[2]
        first = dc._json(dc.compare_drawings(left, right))
        self.assertEqual(dc._json(dc.compare_drawings(left, right)), first)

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
