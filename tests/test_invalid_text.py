"""Issue #170: text that is not CP932, read only when asked (allow_invalid_text=True).

By default such a drawing is refused as before. When asked, each byte sequence that CP932 cannot decode becomes
U+FFFD (as ezjww gives), every replacement is reported with where it is and its original bytes, ezjww must give the
same text, and the document cannot be edited or saved, even unedited.
"""
import copy
import unittest
from unittest import mock

from jwwkit import CadDocument
from jwwkit.reader import archive
from jwwkit.reader.archive import RecordError, read_document, read_records_bytes
from jwwkit.writer.preserved import serialize_body

from test_v600_schema700 import TempDirTestCase, fixture

MARK = b'\x04QAQB'


def cp932_drawing():
    """The v420 sample with its body written in CP932 and every text set to 'QAQB' (all ASCII)."""
    data = fixture(420).read_bytes()
    parsed = read_records_bytes(data)
    for entity in parsed['entities']:
        if entity['type'] == 'TEXT':
            entity['content'] = 'QAQB'
            entity.source_strings = None
    body = serialize_body(parsed['entities'], parsed['block_defs'], 420, encoding='cp932',
                          raw_trailer=parsed['raw_trailer'])
    return data[:parsed['header_end']] + body


def invalid_drawing():
    """cp932_drawing with the first text's first byte changed to 0x86 (not a CP932 lead byte)."""
    raw = bytearray(cp932_drawing())
    at = raw.find(MARK)
    raw[at + 1] = 0x86
    return bytes(raw)


def every_place_drawing():
    """Invalid bytes in a text after a two-byte character (twice), a dimension's text, a definition's name, and a
    text inside the definition. Each 'X?' marker's first byte becomes 0x86."""
    data = fixture(420).read_bytes()
    parsed = read_records_bytes(data)
    entities, definitions = parsed['entities'], parsed['block_defs']
    texts = [e for e in entities if e['type'] == 'TEXT']
    for entity in texts:
        entity['content'] = 'QAQB'
        entity.source_strings = None
    texts[1]['content'] = '\u3042XCQXD'
    dimension = next(e for e in entities if e['type'] == 'DIMENSION')
    dimension['text']['content'] = 'XEQ'
    dimension['text'].source_strings = None
    definitions[0]['name'] = 'XFname'
    definitions[0].source_strings = None
    inner = copy.deepcopy(texts[2])
    inner['content'] = 'XGQ'
    inner.source_strings = None
    definitions[0]['entities'].append(inner)
    body = serialize_body(entities, definitions, 420, encoding='cp932', raw_trailer=parsed['raw_trailer'])
    raw = bytearray(data[:parsed['header_end']] + body)
    for marker in (b'XC', b'XD', b'XE', b'XF', b'XG'):
        assert raw.count(marker) == 1
        raw[raw.find(marker)] = 0x86
    return bytes(raw), entities.index(texts[1]), entities.index(dimension), len(definitions[0]['entities']) - 1


def first_text_index(parsed):
    return next(i for i, e in enumerate(parsed['entities']) if e['type'] == 'TEXT')


class DefaultRefusesTests(TempDirTestCase):
    def test_default_read_and_open_refuse(self):
        path = self.write('bad.jww', invalid_drawing())
        with self.assertRaises(RecordError) as caught:
            read_records_bytes(path.read_bytes())
        self.assertIn("'cp932' codec can't decode byte 0x86", str(caught.exception))
        with self.assertRaises(RecordError):
            CadDocument.open(path)

    def test_argument_must_be_bool(self):
        with self.assertRaises(TypeError):
            read_records_bytes(fixture(420).read_bytes(), allow_invalid_text='yes')
        for truncated in (False, True):
            with self.subTest(allow_truncated=truncated):
                with self.assertRaises(TypeError):
                    read_document(fixture(420), allow_truncated=truncated, allow_invalid_text='yes')


class AllowInvalidTextTests(TempDirTestCase):
    def test_records_replace_and_report(self):
        data = invalid_drawing()
        parsed = read_records_bytes(data, allow_invalid_text=True)
        index = first_text_index(parsed)
        self.assertEqual(parsed['entities'][index]['content'], '\ufffdAQB')
        self.assertEqual(parsed['invalid_text'], [dict(where='entities', index=index, entity=None, part=None,
                                                       field='content', char_index=0, bytes='86')])
        # the other texts are read as before
        self.assertEqual([e['content'] for e in parsed['entities'] if e['type'] == 'TEXT'][1:], ['QAQB'] * 8)

    def test_read_document_reports_and_matches_ezjww(self):
        path = self.write('bad.jww', invalid_drawing())
        result = read_document(path, allow_invalid_text=True)
        index = first_text_index(result)
        self.assertEqual(result['entities'][index]['content'], '\ufffdAQB')
        self.assertEqual(len(result['invalid_text']), 1)
        self.assertIn(f'Invalid text replaced (allow_invalid_text): element {index} content, character 0, '
                      'bytes 86 -> U+FFFD', result['diagnostics'])

    def test_replaced_text_must_match_ezjww(self):
        path = self.write('bad.jww', invalid_drawing())
        real = archive.read_native_document

        def changed(p):
            native = real(p)
            text = next(e for e in native['entities'] if e['type'] == 'TEXT')
            text['content'] = '?AQB'
            return native
        with mock.patch.object(archive, 'read_native_document', changed):
            with self.assertRaises(RecordError) as caught:
                read_document(path, allow_invalid_text=True)
        self.assertIn('Replaced text differs from ezjww', str(caught.exception))

    def test_every_place_is_reported_and_matches_ezjww(self):
        data, text, dimension, inner = every_place_drawing()
        path = self.write('places.jww', data)
        result = read_document(path, allow_invalid_text=True)
        place = lambda i: (i['where'], i['index'], i['entity'], i['part'], i['field'], i['char_index'], i['bytes'])
        self.assertEqual([place(i) for i in result['invalid_text']], [
            ('entities', text, None, None, 'content', 1, '86'),
            ('entities', text, None, None, 'content', 4, '86'),
            ('entities', dimension, None, 'text', 'content', 0, '86'),
            ('block_defs', 0, None, None, 'name', 0, '86'),
            ('block_defs', 0, inner, None, 'content', 0, '86')])
        self.assertEqual(result['entities'][text]['content'], '\u3042\ufffdCQ\ufffdD')
        self.assertEqual(result['entities'][dimension]['text']['content'], '\ufffdEQ')
        self.assertEqual(result['block_defs'][0]['name'], '\ufffdFname')
        self.assertEqual(result['block_defs'][0]['entities'][inner]['content'], '\ufffdGQ')
        self.assertEqual(sum(d.startswith('Invalid text replaced') for d in result['diagnostics']
                             if isinstance(d, str)), 5)
        self.assertIn(f'Invalid text replaced (allow_invalid_text): element {dimension} text content, character 0, '
                      'bytes 86 -> U+FFFD', result['diagnostics'])
        self.assertIn(f'Invalid text replaced (allow_invalid_text): block definition 0, element {inner} content, '
                      'character 0, bytes 86 -> U+FFFD', result['diagnostics'])
        with self.assertRaises(ValueError):
            CadDocument.open(path, allow_invalid_text=True).save(self.folder / 'copy.jww')

    def test_open_reads_but_refuses_save_and_edit(self):
        path = self.write('bad.jww', invalid_drawing())
        document = CadDocument.open(path, allow_invalid_text=True)
        self.assertIn('\ufffdAQB', [e.raw.get('content') for e in document.entities])
        target = self.folder / 'copy.jww'
        with self.assertRaises(ValueError) as caught:
            document.save(target)
        self.assertIn('allow_invalid_text', str(caught.exception))
        self.assertFalse(target.exists())
        with self.assertRaises(ValueError) as caught:
            document.add_line((0, 0), (1, 0))
        self.assertIn('cannot be edited or saved', str(caught.exception))

    def test_with_allow_truncated(self):
        data = invalid_drawing()
        path = self.write('cut.jww', data[:-40])
        result = read_document(path, allow_truncated=True, allow_invalid_text=True)
        self.assertTrue(result['truncated'])
        self.assertEqual([i['bytes'] for i in result['invalid_text']], ['86'])
        self.assertTrue(any(d.startswith('Invalid text replaced') for d in result['diagnostics'] if isinstance(d, str)))


class ImportSourceTests(TempDirTestCase):
    def test_import_group_refuses_a_source_with_invalid_text(self):
        # The source of import_group is always read the default way, so invalid text there is refused.
        data = fixture(700).read_bytes()
        parsed = read_records_bytes(data)
        for entity in parsed['entities']:
            if entity['type'] == 'TEXT':
                entity['content'] = 'QAQB'
                entity.source_strings = None
        body = serialize_body(parsed['entities'], parsed['block_defs'], 700, encoding='cp932',
                              raw_trailer=parsed['raw_trailer'])
        raw = bytearray(data[:parsed['header_end']] + body)
        raw[raw.find(MARK) + 1] = 0x86
        source = self.write('source.jww', bytes(raw))
        self.assertTrue(read_records_bytes(bytes(raw), allow_invalid_text=True)['invalid_text'])
        destination = CadDocument.open(fixture(700))
        with self.assertRaises(RecordError) as caught:
            destination.import_group(source, 0, 1)
        self.assertIn("'cp932' codec can't decode byte 0x86", str(caught.exception))


class NothingReplacedTests(TempDirTestCase):
    def test_results_are_unchanged_without_invalid_text(self):
        for name, data in (('v420.jww', fixture(420).read_bytes()), ('cp932.jww', cp932_drawing()),
                           ('v700.jww', fixture(700).read_bytes())):
            with self.subTest(name=name):
                path = self.write(name, data)
                self.assertEqual(read_records_bytes(data, allow_invalid_text=True), read_records_bytes(data))
                self.assertEqual(read_document(path, allow_invalid_text=True), read_document(path))
                document = CadDocument.open(path, allow_invalid_text=True)
                target = self.folder / f'{name}.copy.jww'
                document.save(target)
                self.assertEqual(target.read_bytes(), data)


if __name__ == '__main__':
    unittest.main()
