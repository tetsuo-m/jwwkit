"""Issue #174: point line types 2, 5, 31 and 49, read only when asked (allow_unverified_point_styles=True).

By default such points are refused as before. When asked, they are read as points without the code fields (as
ezjww reads them), every such point is reported with its place and value, and the document cannot be edited or
saved, even unedited. Other values stay refused. Also: text ending in 0x96 0x00 with allow_invalid_text (ezjww drops
the 0x00 at the end of a text; jwwkit keeps it as in the file).
"""
import unittest
from pathlib import Path

from jwwkit import CadDocument
from jwwkit.line_document import BlockDefinition, BlockReference, Dimension, Line, Point, Text
from jwwkit.reader.archive import RecordError, read_document, read_records_bytes

from test_invalid_text import MARK, cp932_drawing
from test_rebro_schema0_point_solid import drawing, with_style
from test_v600_schema700 import TempDirTestCase, fixture


ARCHICAD = Path(__file__).resolve().parent / 'fixtures' / 'archicad_dimensions'


def with_dimension_point_style(data, style):
    """The sample with the first auxiliary point inside a dimension changed to the line type."""
    spans = read_records_bytes(data)['spans']
    dimensions = [s for s in spans if s['class_name'] == 'CDataSunpou']
    inner = [s for s in spans if s['class_name'] == 'CDataTen'
             and any(d['base_offset'] < s['base_offset'] < d['end'] for d in dimensions)]
    changed = bytearray(data)
    changed[inner[0]['base_offset'] + 4] = style
    return bytes(changed)

def with_point_style(data, style, which=0):
    """The sample with its which-th point's line type byte changed (points of line type 1 have no code fields)."""
    spans = [s for s in read_records_bytes(data)['spans'] if s['class_name'] == 'CDataTen']
    changed = bytearray(data)
    changed[spans[which]['base_offset'] + 4] = style
    return bytes(changed)


def point_indexes(parsed):
    return [i for i, e in enumerate(parsed['entities']) if e['type'] == 'POINT']


class DefaultRefusesTests(TempDirTestCase):
    def test_default_refuses_and_other_values_stay_refused(self):
        data = fixture(700).read_bytes()
        for style in (2, 5, 31, 49):
            with self.subTest(style=style):
                path = self.write(f'p{style}.jww', with_point_style(data, style))
                with self.assertRaises(RecordError) as caught:
                    CadDocument.open(path)
                self.assertIn('Unsupported point style', str(caught.exception))
        for style in (3, 30, 50, 99, 101):
            with self.subTest(style=style):
                with self.assertRaises(RecordError) as caught:
                    read_records_bytes(with_point_style(data, style), allow_unverified_point_styles=True)
                self.assertIn('Unsupported point style', str(caught.exception))

    def test_argument_must_be_bool(self):
        with self.assertRaises(TypeError):
            read_records_bytes(fixture(700).read_bytes(), allow_unverified_point_styles=1)
        with self.assertRaises(TypeError):
            read_document(fixture(700), allow_unverified_point_styles='yes')


class AllowTests(TempDirTestCase):
    def test_line_types_2_and_5_are_read_when_asked(self):
        for style in (2, 5):
            with self.subTest(style=style):
                data = with_point_style(fixture(700).read_bytes(), style)
                parsed = read_records_bytes(data, allow_unverified_point_styles=True)
                index = point_indexes(parsed)[0]
                self.assertEqual(parsed['unverified_points'], [dict(where='entities', index=index, entity=None,
                                                                    part=None, pen_style=style)])
                path = self.write(f'p{style}.jww', data)
                self.assertEqual(len(read_document(path, allow_unverified_point_styles=True)['unverified_points']), 1)
                with self.assertRaises(ValueError):
                    CadDocument.open(path, allow_unverified_point_styles=True).save(self.folder / f'c{style}.jww')

    def test_read_report_match_ezjww_and_refuse_save_and_edit(self):
        data = with_point_style(fixture(700).read_bytes(), 31, which=1)
        parsed = read_records_bytes(data, allow_unverified_point_styles=True)
        index = point_indexes(parsed)[1]
        point = parsed['entities'][index]
        self.assertEqual((point['base']['pen_style'], point['code'], point['angle'], point['scale']), (31, 0, 0.0, 0.0))
        self.assertEqual(parsed['unverified_points'], [dict(where='entities', index=index, entity=None, part=None, pen_style=31)])
        path = self.write('p31.jww', data)
        result = read_document(path, allow_unverified_point_styles=True)
        self.assertEqual(len(result['unverified_points']), 1)
        self.assertIn(f'Unverified point style (allow_unverified_point_styles): element {index}, style 31; read as a '
                      'point without the code fields, the meaning of this style is not verified', result['diagnostics'])
        document = CadDocument.open(path, allow_unverified_point_styles=True)
        target = self.folder / 'copy.jww'
        with self.assertRaises(ValueError) as caught:
            document.save(target)
        self.assertIn('allow_unverified_point_styles', str(caught.exception))
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError) as caught:
            document.add_line((0, 0), (1, 0))
        self.assertIn('cannot be edited or saved', str(caught.exception))

    def test_points_inside_definitions_with_rebro_schema0(self):
        # schema-0 v700 drawing (rebro_schema0): a line type 49 point inside a definition, one of 31 at the top.
        records = [Line((0, 0), (1, 0)).record(), with_style(Point((1, 1)).record(), 31),
                   BlockReference((3, 3), 1).record()]
        definitions = [BlockDefinition(1, 'synthetic block', [Line((0, 0), (1, 1)), Point((2, 2))]).record(True)]
        raw = drawing(records, definitions)
        # the top point is style 31 already; the definition list comes after the elements, so its point is the last
        spans = read_records_bytes(raw, schema_profile='rebro_schema0', allow_unverified_point_styles=True)['spans']
        inner = [s for s in spans if s['class_name'] == 'CDataTen'][-1]
        changed = bytearray(raw)
        changed[inner['base_offset'] + 4] = 49
        path = self.write('rebro.jww', bytes(changed))
        with self.assertRaises(RecordError):
            CadDocument.open(path, schema_profile='rebro_schema0')
        result = read_document(path, schema_profile='rebro_schema0', allow_unverified_point_styles=True)
        self.assertEqual([(i['where'], i['pen_style']) for i in result['unverified_points']],
                         [('entities', 31), ('block_defs', 49)])
        self.assertEqual(result['unverified_points'][1]['entity'], 1)
        self.assertIn('Unverified point style (allow_unverified_point_styles): block definition 0, element 1, '
                      'style 49; read as a point without the code fields, the meaning of this style is not verified',
                      result['diagnostics'])
        with self.assertRaises(ValueError):
            CadDocument.open(path, schema_profile='rebro_schema0', allow_unverified_point_styles=True).save(
                self.folder / 'copy.jww')

    def test_results_are_unchanged_without_such_points(self):
        for name, data in (('v700.jww', fixture(700).read_bytes()), ('v420.jww', fixture(420).read_bytes())):
            with self.subTest(name=name):
                path = self.write(name, data)
                self.assertEqual(read_records_bytes(data, allow_unverified_point_styles=True), read_records_bytes(data))
                self.assertEqual(read_document(path, allow_unverified_point_styles=True), read_document(path))
                target = self.folder / f'{name}.copy.jww'
                CadDocument.open(path, allow_unverified_point_styles=True).save(target)
                self.assertEqual(target.read_bytes(), data)


class DimensionPointTests(TempDirTestCase):
    def test_points_inside_dimensions_are_reported_and_guarded(self):
        # #175: a dimension's auxiliary point is reported too (one real drawing has such points), and guards the
        # document like any other such point.
        for name in ('ac2_copy.jww', 'ac2_gun1_sou2.jww'):
            data = with_dimension_point_style((ARCHICAD / name).read_bytes(), 31)
            path = self.write(name, data)
            with self.subTest(name=name, asked=False):
                with self.assertRaises(RecordError) as caught:
                    read_records_bytes(data)
                self.assertIn('Unsupported point style', str(caught.exception))
                with self.assertRaises(RecordError) as caught:
                    CadDocument.open(path)
                self.assertIn('Unsupported point style', str(caught.exception))
                # read_document (strict): the limited reading, without unverified_points
                result = read_document(path)
                self.assertNotIn('unverified_points', result)
                self.assertTrue(any('Unsupported point style' in d for d in result['diagnostics']))
            with self.subTest(name=name, asked=True):
                parsed = read_records_bytes(data, allow_unverified_point_styles=True)
                index = next(i for i, e in enumerate(parsed['entities']) if e['type'] == 'DIMENSION')
                self.assertEqual(parsed['entities'][index]['aux_points'][0]['base']['pen_style'], 31)
                expected = [dict(where='entities', index=index, entity=None, part='aux_points[0]', pen_style=31)]
                self.assertEqual(parsed['unverified_points'], expected)
                result = read_document(path, allow_unverified_point_styles=True)
                self.assertEqual(result['unverified_points'], expected)
                self.assertIn(f'Unverified point style (allow_unverified_point_styles): element {index}, dimension '
                              'aux_points[0], style 31; read as a point without the code fields, the meaning of '
                              'this style is not verified', result['diagnostics'])
                target = self.folder / f'copy_{name}'
                with self.assertRaises(ValueError) as caught:
                    CadDocument.open(path, allow_unverified_point_styles=True).save(target)
                self.assertIn('allow_unverified_point_styles', str(caught.exception))
                self.assertFalse(target.exists())
                with self.assertRaises(ValueError) as caught:
                    CadDocument.open(path, allow_unverified_point_styles=True).add_line((0, 0), (1, 0))
                self.assertIn('allow_unverified_point_styles and has points', str(caught.exception))

    def test_points_of_a_dimension_inside_a_definition(self):
        dimension = Dimension(Line((0, 20), (10, 20)), Text((4, 21), (6, 21), '10'))
        definitions = [BlockDefinition(1, 'synthetic block', [Line((0, 0), (1, 1)), dimension]).record(True)]
        raw = drawing([Line((0, 0), (1, 0)).record(), BlockReference((3, 3), 1).record()], definitions, zero=False)
        data = with_dimension_point_style(raw, 31)
        path = self.write('inner.jww', data)
        with self.assertRaises(RecordError) as caught:
            CadDocument.open(path)
        self.assertIn('Unsupported point style', str(caught.exception))
        result = read_document(path, allow_unverified_point_styles=True)
        self.assertEqual(result['unverified_points'],
                         [dict(where='block_defs', index=0, entity=1, part='aux_points[0]', pen_style=31)])
        self.assertIn('Unverified point style (allow_unverified_point_styles): block definition 0, element 1, '
                      'dimension aux_points[0], style 31; read as a point without the code fields, the meaning of '
                      'this style is not verified', result['diagnostics'])
        target = self.folder / 'inner_copy.jww'
        with self.assertRaises(ValueError) as caught:
            CadDocument.open(path, allow_unverified_point_styles=True).save(target)
        self.assertIn('allow_unverified_point_styles', str(caught.exception))
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError) as caught:
            CadDocument.open(path, allow_unverified_point_styles=True).add_line((0, 0), (1, 0))
        self.assertIn('allow_unverified_point_styles and has points', str(caught.exception))


class TextEndingInZeroTests(TempDirTestCase):
    def test_text_ending_in_0x96_0x00(self):
        raw = bytearray(cp932_drawing())
        at = raw.find(MARK)
        raw[at + 3:at + 5] = b'\x96\x00'        # 'QA' + 0x96 0x00: the text ends in an invalid pair and a 0x00
        path = self.write('end.jww', bytes(raw))
        result = read_document(path, allow_invalid_text=True)
        text = next(e for e in result['entities'] if e['type'] == 'TEXT')
        self.assertEqual(text['content'], 'QA�\x00')   # as in the file; ezjww gives 'QA�'
        self.assertEqual([i['bytes'] for i in result['invalid_text']], ['96'])


if __name__ == '__main__':
    unittest.main()
