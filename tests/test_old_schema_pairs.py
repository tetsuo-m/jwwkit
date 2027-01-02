"""Issue #41: old file versions with class schemas 0/1/230/310/65535 (observed in real drawings, #40),
and (420, 420) (#170, also with extended counts).

Read-only, like the other old versions (#17). The body is read by the file version only. Only the
observed values are accepted; other values, mixes, point styles 2/5 and invalid CP932 text stay rejected.
#174: (420, 230) with extended counts and the long class-reference form from map index 32769 on (6 real
drawings) is read and written back in the same form; other switching points and short references after it are not.
"""
import struct
import unittest

from jwwkit import CadDocument
from jwwkit.line_document import Circle, Line
from jwwkit.normalization import inspect_schema_normalization
from jwwkit.reader.archive import Cursor, RecordError, read_entity_sequences, read_records, read_records_bytes
from jwwkit.reader.jws import JwsDocument
from jwwkit.writer.preserved import capture_source, serialize_body

from test_old_versions import PUBLIC_TYPES, patch_schemas
from test_v600_schema700 import EDIT_OPERATIONS, TempDirTestCase, fixture

ADDED = ((420, 420), (420, 0), (420, 1), (420, 230), (420, 310), (300, 1), (351, 1), (230, 65535))
NOT_ADDED = ((420, 2), (420, 699), (300, 0), (300, 230), (351, 0), (351, 230),
             (230, 0), (230, 1), (420, 65535))


def lines(n):
    return [Line((i, 0), (i, 1)).record() for i in range(n)]


class AddedPairsTests(TempDirTestCase):
    def test_added_pairs_open_save_and_stay_read_only(self):
        for version, schema in ADDED:
            with self.subTest(version=version, schema=schema):
                path = self.write(f'v{version}_{schema}.jww', patch_schemas(fixture(version).read_bytes(), schema))
                document = CadDocument.open(path)
                self.assertEqual(document.version, version)
                self.assertEqual(document._source_records['class_schema'], schema)
                self.assertEqual({d['schema'] for d in document._source_records['class_declarations']}, {schema})
                self.assertEqual(document.entity_counts, PUBLIC_TYPES)
                target = self.folder / f'v{version}_{schema}_copy.jww'
                document.save(target)
                self.assertEqual(target.read_bytes(), path.read_bytes())
                for name, operation in EDIT_OPERATIONS.items():
                    with self.assertRaises(ValueError):
                        operation(CadDocument.open(path))
                converted = CadDocument.open(path)
                converted.version = 700
                with self.assertRaises(ValueError) as caught:
                    converted.save(self.folder / f'v{version}_{schema}_700.jww')
                self.assertIn('read-only', str(caught.exception))

    def test_added_pairs_read_the_same_records_as_the_fixture(self):
        # The body is read by the file version: only the declaration schema words differ.
        for version, schema in ADDED:
            with self.subTest(version=version, schema=schema):
                original = read_records(fixture(version))
                patched = read_records_bytes(patch_schemas(fixture(version).read_bytes(), schema))
                self.assertEqual(patched['entities'], original['entities'])
                self.assertEqual(patched['block_defs'], original['block_defs'])

    def test_normalization_inspection_says_not_needed(self):
        for version, schema in ADDED:
            with self.subTest(version=version, schema=schema):
                path = self.write(f'n{version}_{schema}.jww', patch_schemas(fixture(version).read_bytes(), schema))
                info = inspect_schema_normalization(path)
                self.assertEqual((info['status'], info['reason']), ('not_needed', 'already_standard'))


class StillRejectedTests(TempDirTestCase):
    def test_values_not_added_are_rejected(self):
        for version, schema in NOT_ADDED:
            with self.subTest(version=version, schema=schema):
                with self.assertRaises(RecordError) as caught:
                    read_records_bytes(patch_schemas(fixture(version).read_bytes(), schema))
                self.assertIn('Unsupported class schema', str(caught.exception))

    def test_mixes_with_the_file_version_or_700_are_rejected(self):
        for version, schema in ADDED:
            for other in (version, 700):
                if other == schema:
                    continue
                with self.subTest(version=version, schema=schema, other=other):
                    data = patch_schemas(patch_schemas(fixture(version).read_bytes(), schema), other, index=0)
                    with self.assertRaises(RecordError) as caught:
                        read_records_bytes(data)
                    self.assertIn('Unsupported class schema', str(caught.exception))

    def test_mixes_of_added_values_are_rejected(self):
        # Each added value is accepted only when every declaration uses it.
        for first, second in ((0, 230), (0, 1), (0, 310), (230, 310), (1, 310), (1, 230),
                              (0, 420), (230, 420), (1, 420), (310, 420), (420, 700)):
            for a, b in ((first, second), (second, first)):
                with self.subTest(declarations=(a, b)):
                    data = patch_schemas(patch_schemas(fixture(420).read_bytes(), a), b, index=0)
                    with self.assertRaises(RecordError) as caught:
                        read_records_bytes(data)
                    self.assertIn('Unsupported class schema', str(caught.exception))

    def test_point_styles_2_and_5_are_rejected(self):
        for version in (300, 351):
            data = patch_schemas(fixture(version).read_bytes(), 1)
            point = next(s for s in read_records_bytes(data)['spans'] if s['class_name'] == 'CDataTen')
            for style in (2, 5):
                with self.subTest(version=version, style=style):
                    changed = bytearray(data)
                    changed[point['base_offset'] + 4] = style
                    with self.assertRaises(RecordError) as caught:
                        read_records_bytes(bytes(changed))
                    self.assertIn('Unsupported point style', str(caught.exception))

    def test_extended_counts_only_for_420_0_and_420_in_the_short_form(self):
        data = fixture(420).read_bytes()
        end = read_records_bytes(data)['header_end']
        records = lines(65535)
        # (420, 230) only with the long class-reference form (test_420_230_long_class_references_are_written_back)
        for schema, accepted in ((0, True), (420, True), (230, False), (1, False), (310, False)):
            with self.subTest(schema=schema):
                body = serialize_body(records, [], 420, encoding='utf-16le', old_extended_counts=True,
                                      class_schema=schema)
                raw = data[:end] + body
                self.assertEqual(struct.unpack_from('<HI', raw, end), (65535, 65535))
                path = self.write(f'extended{schema}.jww', raw)
                if accepted:
                    source, parsed = capture_source(path)
                    self.assertEqual((len(parsed['entities']), parsed['class_schema']), (65535, schema))
                    document = CadDocument.open(path)
                    target = self.folder / f'extended{schema}_copy.jww'
                    document.save(target)
                    self.assertEqual(target.read_bytes(), raw)
                else:
                    with self.assertRaises(RecordError) as caught:
                        read_records_bytes(raw)
                    self.assertIn(f'Extended sequence count unobserved for (420, {schema})', str(caught.exception))

    def test_extended_counts_rejected_for_the_other_added_pairs(self):
        # Only (420, 0) was observed with extended counts among the added pairs (#40).
        for version, schema in ((300, 1), (351, 1), (230, 65535)):
            with self.subTest(version=version, schema=schema):
                data = fixture(version).read_bytes()
                end = read_records_bytes(data)['header_end']
                body = serialize_body(lines(65535), [], version, encoding='utf-16le', old_extended_counts=True,
                                      class_schema=schema)
                raw = data[:end] + body
                self.assertEqual(struct.unpack_from('<HI', raw, end), (65535, 65535))
                with self.assertRaises(RecordError) as caught:
                    read_records_bytes(raw)
                self.assertIn(f'Extended sequence count unobserved for ({version}, {schema})', str(caught.exception))

    def long_form(self, schema=230, count=40000, switch=32767, short_after=None):
        """A v420 drawing of `count` lines, whose class references are written as 0x7fff + DWORD from the
        element `switch` on (the map index is the element number + 2: one class). short_after keeps that one
        element in the short form."""
        data = fixture(420).read_bytes()
        end = read_records_bytes(data)['header_end']
        raw = data[:end] + serialize_body(lines(count), [], 420, encoding='utf-16le', class_schema=schema)
        spans = read_records_bytes(raw)['spans']
        out = bytearray(raw[:spans[switch]['base_offset'] - 2])
        for k in range(switch, count):
            start = spans[k]['base_offset']
            self.assertEqual(raw[start - 2:start], struct.pack('<H', 0x8001))
            stop = spans[k + 1]['base_offset'] - 2 if k + 1 < count else len(raw)
            tag = struct.pack('<H', 0x8001) if k == short_after else struct.pack('<HI', 0x7fff, 0x80000001)
            out += tag + raw[start:stop]
        return raw, bytes(out)

    def test_420_230_long_class_references_are_written_back(self):
        # Real (420, 230) drawings write every reference from the 32767th element (map index 32769) on in the
        # 0x7fff + DWORD form (#174). jwwkit reads it read-only and writes it back in the same form.
        short, long_form = self.long_form()
        parsed = read_records_bytes(long_form)
        self.assertEqual((len(parsed['entities']), parsed['class_schema'], parsed['reference_form']),
                         (40000, 230, 'map_count'))
        self.assertEqual(parsed['entities'], read_records_bytes(short)['entities'])
        self.assertNotIn('reference_form', read_records_bytes(short))
        path = self.write('long_form.jww', long_form)
        document = CadDocument.open(path)
        self.assertEqual(document.entity_counts, {'LINE': 40000})
        target = self.folder / 'long_form_copy.jww'
        document.save(target)
        self.assertEqual(target.read_bytes(), long_form)
        with self.assertRaises(ValueError):
            CadDocument.open(path).add_line((0, 0), (1, 0))
        # The short form (what jwwkit writes otherwise) still opens and saves unchanged.
        target = self.folder / 'short_form_copy.jww'
        CadDocument.open(self.write('short_form.jww', short)).save(target)
        self.assertEqual(target.read_bytes(), short)

    def test_420_230_long_counts_and_long_references_with_two_classes(self):
        # The form of the real drawings (#174, #176): 65535 or more elements (the long count) and the long class
        # references from map index 32769 on, here with two classes (lines and circles).
        data = fixture(420).read_bytes()
        end = read_records_bytes(data)['header_end']
        records = [Circle((i, 0), 1).record() if i % 3 == 1 else Line((i, 0), (i, 1)).record() for i in range(65540)]
        def body(schema):
            return data[:end] + serialize_body(records, [], 420, encoding='utf-16le', class_schema=schema,
                                               old_extended_counts=True)
        short = body(230)
        self.assertEqual(struct.unpack_from('<HI', short, end), (65535, 65540))
        # (420, 0) has the same bytes but the schema words, and reads in the short form: its element offsets
        spans = [s for s in read_records_bytes(body(0))['spans'] if s['class_name'] in ('CDataSen', 'CDataEnko')]
        self.assertEqual(len(spans), 65540)
        # map indexes counted here, not by the writer: a new class takes one index and its element the next,
        # an element of a declared class (short reference 0x8000 | class index) one
        out, last, next_index, switched = bytearray(), 0, 1, 0
        for span in spans:
            start = span['base_offset']
            tag, = struct.unpack_from('<H', short, start - 2)
            if tag & 0x8000:
                if next_index >= 32769:
                    out += short[last:start - 2] + struct.pack('<HI', 0x7fff, 0x80000000 | (tag & 0x7fff))
                    last, switched = start, switched + 1
                next_index += 1
            else:
                next_index += 2
        long_form = bytes(out + short[last:])
        self.assertEqual(switched, 65540 - 32766)
        parsed = read_records_bytes(long_form)
        self.assertEqual((len(parsed['entities']), parsed['class_schema'], parsed['reference_form']),
                         (65540, 230, 'map_count'))
        path = self.write('long_counts.jww', long_form)
        document = CadDocument.open(path)
        self.assertEqual(document.entity_counts, {'LINE': 43693, 'CIRCLE': 21847})
        target = self.folder / 'long_counts_copy.jww'
        document.save(target)
        self.assertEqual(target.read_bytes(), long_form)
        with self.assertRaises(ValueError) as caught:
            CadDocument.open(path).add_line((0, 0), (1, 0))
        self.assertIn('read-only', str(caught.exception))
        with self.assertRaises(RecordError) as caught:     # the short references with the long count stay refused
            read_records_bytes(short)
        self.assertIn('without the long class-reference form', str(caught.exception))

    def test_long_class_references_are_rejected_in_jws(self):
        # #176: JWS reading does not go through the pair checks; the form is not observed in JWS.
        body = serialize_body(lines(40000), [], 600, encoding='cp932')
        spans = read_entity_sequences(Cursor(body), 600)[2]
        out, last = bytearray(), 0
        for span in spans[32767:]:                    # from map index 32769 on (one class)
            start = span['base_offset']
            self.assertEqual(body[start - 2:start], struct.pack('<H', 0x8001))
            out += body[last:start - 2] + struct.pack('<HI', 0x7fff, 0x80000001)
            last = start
        long_body = bytes(out + body[last:])
        header = (b'JwsData.' + b'.' * 192 + struct.pack('<I', 600) + struct.pack('<dd', 0, 0)
                  + struct.pack('<16d', *([1.0] * 16)) + bytes(72) + struct.pack('<4d', 0, 0, 1, 1))
        JwsDocument.from_bytes(header + body)         # the short form reads
        with self.assertRaises(RecordError) as caught:
            JwsDocument.from_bytes(header + long_body)
        self.assertIn('Unobserved long class reference form in JWS', str(caught.exception))

    def test_other_long_class_reference_forms_are_rejected(self):
        cases = {'switch at map index 32768': (dict(switch=32766), 'Unobserved switch to long class references'),
                 'switch at map index 32770': (dict(switch=32768), 'Unobserved switch to long class references'),
                 'short reference after the switch': (dict(short_after=35000),
                                                      'Unsupported mix of class-reference forms'),
                 'another pair (420, 0)': (dict(schema=0), 'Map-count class-reference form unobserved for (420, 0)')}
        for name, (options, text) in cases.items():
            with self.subTest(case=name):
                _, raw = self.long_form(**options)
                with self.assertRaises(RecordError) as caught:
                    read_records_bytes(raw)
                self.assertIn(text, str(caught.exception))

    def test_invalid_cp932_text_is_rejected(self):
        data = fixture(300).read_bytes()
        parsed = read_records(fixture(300))
        text = dict(next(r for r in parsed['entities'] if r['type'] == 'TEXT'), content='ZQZQ')
        body = serialize_body([text], [], 300, encoding='cp932', class_schema=1)
        self.assertIn(b'ZQZQ', body)
        raw = data[:parsed['header_end']] + body.replace(b'ZQZQ', b'\x81\x20ZQ', 1)
        with self.assertRaises(RecordError) as caught:
            read_records_bytes(raw)
        self.assertIn("codec can't decode", str(caught.exception))
        # Valid CP932 text in the same drawing is read.
        self.assertEqual(read_records_bytes(data[:parsed['header_end']] + body)['entities'][0]['content'], 'ZQZQ')


if __name__ == '__main__':
    unittest.main()
