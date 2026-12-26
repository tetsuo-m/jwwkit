"""途中で切れた図面を、頼んだときだけ読む read_document(allow_truncated=True)（Issue #130）。

- 既定（allow_truncated=False）は今のまま拒否する（#117・#124・#127）。
- allow_truncated=True のときは、jwwkit が最後まで読み切り、ezjww の結果と一致した記録だけを返す。
  途中で切れた記録（定義の中の要素も含む）は返さない。ezjww は、末尾の近くで切れた図面で、最後のブロック定義を
  要素が欠けたまま診断なしで返すことがあるので、ezjww の結果をそのまま返さない。
- 結果には、いつも truncated と truncated_at を付ける（切れていなければ False と None）。
- ヘッダーの中で切れたもの、ezjww 自身が読めないもの、クラスの版の理由、strict 以外、照合が合わないものは、
  allow_truncated=True でも拒否する。
同梱の見本を切った図面と、合成の図面だけを使う。
"""
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jwwkit import CadDocument, JwwDocument
from jwwkit._ezjww_adapter import read_native_document
from jwwkit.line_document import Line
from jwwkit.reader import archive
from jwwkit.reader.archive import BLOCK_LIST_TRUNCATED, ENTITY_LIST_TRUNCATED, IMAGE_LIST_TRUNCATED, RecordError

FIXTURES = Path(__file__).resolve().parent / 'fixtures'
SAVED = FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww'
IMAGES = FIXTURES / 'jwcad_images' / 'a1.jww'
AT_KEYS = {'reason', 'stopped_in', 'offset', 'file_bytes', 'entities', 'block_defs', 'images', 'dropped_partial'}


def codes(result):
    return {d.get('code') for d in result['diagnostics'] if isinstance(d, dict)}


class AllowTruncatedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='jwwkit-allow-truncated-'))
        cls.whole = archive.read_document(SAVED)
        raw = archive.read_records(SAVED)
        data = SAVED.read_bytes()
        span = raw['spans'][10]                                  # the 11th entity: a block reference
        cls.cut = {}
        for name, end in (('in_entity', (span['base_offset'] + span['end']) // 2),       # ezjww: ENTITY_LIST_TRUNCATED
                          ('in_definition', raw['tail_offset'] - 2),                     # ezjww: no diagnostic
                          ('in_trailer', len(data) - 1),                                 # in the image count
                          ('in_header', raw['header_end'] // 2)):
            path = cls.folder / f'{name}.jww'
            path.write_bytes(data[:end])
            cls.cut[name] = path
        tail = archive.read_records(IMAGES)['tail_offset']
        images = IMAGES.read_bytes()
        cls.cut['in_images'] = cls.folder / 'in_images.jww'
        cls.cut['in_images'].write_bytes(images[:(tail + len(images)) // 2])
        cls.whole_images = archive.read_document(IMAGES)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def assert_prefix(self, result, whole):
        k, d = len(result['entities']), len(result['block_defs'])
        self.assertEqual(result['entities'], whole['entities'][:k])
        self.assertEqual(result['block_defs'], whole['block_defs'][:d])
        self.assertEqual(result['header'], whole['header'])
        return k, d

    def test_default_still_refuses(self):
        expected = {'in_entity': 'Entity list truncated', 'in_definition': 'File truncated',
                    'in_trailer': 'File truncated', 'in_images': 'Image list truncated'}
        for name, start in expected.items():
            with self.subTest(name=name):
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(self.cut[name])
                self.assertTrue(str(caught.exception).startswith(start), caught.exception)
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(self.cut[name], allow_truncated=False)
                self.assertTrue(str(caught.exception).startswith(start))

    def test_whole_drawing_gets_the_two_keys(self):
        result = archive.read_document(SAVED, allow_truncated=True)
        self.assertIs(result['truncated'], False)
        self.assertIsNone(result['truncated_at'])
        self.assertEqual({k: v for k, v in result.items() if k not in ('truncated', 'truncated_at')}, self.whole)
        self.assertNotIn('truncated', self.whole)

    def test_cut_in_an_entity_returns_the_entities_before_it(self):
        native = read_native_document(self.cut['in_entity'])
        self.assertIn(ENTITY_LIST_TRUNCATED, codes(native))
        result = archive.read_document(self.cut['in_entity'], allow_truncated=True)
        k, d = self.assert_prefix(result, self.whole)
        self.assertEqual((k, d), (10, 0))
        self.assertIs(result['truncated'], True)
        at = result['truncated_at']
        self.assertEqual(set(at), AT_KEYS)
        self.assertEqual((at['stopped_in'], at['entities'], at['block_defs'], at['images'], at['dropped_partial']),
                         ('entities', 10, 0, 0, True))
        self.assertEqual(at['file_bytes'], self.cut['in_entity'].stat().st_size)
        self.assertLessEqual(at['offset'], at['file_bytes'])
        self.assertIn(ENTITY_LIST_TRUNCATED, codes(result))                 # ezjww's diagnostic is kept
        self.assertTrue(result['diagnostics'][-1].startswith('File truncated: '))
        self.assertEqual(sum(result['entity_counts'].values()), 10)

    def test_the_last_definition_cut_in_its_elements_is_not_returned(self):
        # ezjww returns that definition with only part of its elements and no diagnostic.
        native = read_native_document(self.cut['in_definition'])
        self.assertFalse(codes(native) & {ENTITY_LIST_TRUNCATED, BLOCK_LIST_TRUNCATED, IMAGE_LIST_TRUNCATED})
        self.assertEqual(len(native['block_defs']), 1)
        self.assertLess(len(native['block_defs'][0]['entities']), len(self.whole['block_defs'][0]['entities']))
        result = archive.read_document(self.cut['in_definition'], allow_truncated=True)
        k, d = self.assert_prefix(result, self.whole)
        self.assertEqual((k, d), (len(self.whole['entities']), 0))
        self.assertEqual(result['truncated_at']['stopped_in'], 'block_defs')
        self.assertIs(result['truncated_at']['dropped_partial'], True)
        # the block reference stays, marked as unresolved; the name ezjww took from the definition is gone
        self.assertEqual(result['validation'], dict(total_references=1, resolved_references=0,
                                                    unresolved_def_numbers=[0], has_unresolved=True))
        self.assertEqual(result['block_def_names'], {})

    def test_cut_in_the_trailer_returns_the_whole_lists(self):
        result = archive.read_document(self.cut['in_trailer'], allow_truncated=True)
        self.assert_prefix(result, self.whole)
        self.assertEqual(len(result['entities']), len(self.whole['entities']))
        self.assertEqual(len(result['block_defs']), len(self.whole['block_defs']))
        self.assertEqual(result['truncated_at']['stopped_in'], 'images')
        self.assertIs(result['truncated_at']['dropped_partial'], False)
        self.assertEqual(result['validation'], self.whole['validation'])
        self.assertEqual(result['entity_counts'], self.whole['entity_counts'])
        self.assertEqual(result['metadata_settings'], self.whole['metadata_settings'])
        self.assertEqual(result['block_def_names'], self.whole['block_def_names'])
        # every other key of the result is ezjww's, as for the whole drawing; the keys themselves are fixed here,
        # so that a key a new ezjww version adds is noticed (it might be derived from the whole result)
        self.assertEqual(set(result) - {'truncated', 'truncated_at'}, set(self.whole))
        self.assertEqual({k: v for k, v in result.items() if k not in ('truncated', 'truncated_at', 'diagnostics')},
                         {k: v for k, v in self.whole.items() if k != 'diagnostics'})
        self.assertEqual(result['truncated_at']['reason'], 'file_end')

    def test_cut_in_the_images(self):
        self.assertIn(IMAGE_LIST_TRUNCATED, codes(read_native_document(self.cut['in_images'])))
        result = archive.read_document(self.cut['in_images'], allow_truncated=True)
        self.assert_prefix(result, self.whole_images)
        self.assertEqual(len(result['entities']), len(self.whole_images['entities']))
        at = result['truncated_at']
        self.assertEqual(at['stopped_in'], 'images')
        self.assertLess(at['images'], len(archive.read_records(IMAGES)['images']))

    def test_metadata_settings_follow_the_returned_entities(self):
        result = archive.read_document(self.cut['in_entity'], allow_truncated=True)
        self.assertTrue(all(s['entity_index'] < len(result['entities']) for s in result['metadata_settings']))
        self.assertEqual(result['metadata_settings'],
                         [s for s in self.whole['metadata_settings'] if s['entity_index'] < 10])

    def cut_where(self, source, stop, low, high):
        # the first length that makes jwwkit's own read stop on the count check named by stop
        data = source.read_bytes()
        for end in range(low, high):
            try:
                archive.read_records_bytes(data[:end])
            except RecordError as exc:
                if str(exc).startswith(stop):
                    path = self.folder / f'count_{source.stem}_{end}.jww'
                    path.write_bytes(data[:end])
                    return path
        self.fail(f'no cut found for {stop}')

    def test_cut_just_after_the_element_count(self):
        # jwwkit stops on the count check; ezjww cannot read such a file either, so it stays refused.
        raw = archive.read_records(SAVED)
        path = self.cut_where(SAVED, 'Sequence count exceeds remaining record-tag capacity', raw['header_end'],
                              raw['header_end'] + 32)
        with self.assertRaises(RecordError) as own:
            archive.read_records(path)
        self.assertTrue(archive._marked(own.exception, 'count_overrun'))   # the count check, marked
        for kwargs in ({'allow_truncated': True}, {}):
            with self.assertRaises(ValueError) as caught:
                archive.read_document(path, **kwargs)
            self.assertIn('unexpected EOF', str(caught.exception))          # ezjww's own refusal

    def test_cut_just_after_the_element_count_inside_a_definition(self):
        raw = archive.read_records(SAVED)
        span = next(s for s in raw['spans'] if s['class_name'] == 'CDataList')
        path = self.cut_where(SAVED, 'Sequence count exceeds remaining record-tag capacity; element=block_defs[0]',
                              span['base_offset'], span['end'])
        # the default refuses: ezjww's last definition would come back with none of its 4 elements (#132)
        with self.assertRaises(RecordError) as caught:
            archive.read_document(path)
        message = str(caught.exception)
        self.assertTrue(message.startswith('Count exceeds the bytes left (Sequence count'))
        self.assertIn('may be cut just after a count', message)
        self.assertIn('may not know how this count is written', message)
        self.assertIn('allow_truncated=True', message)
        self.assertTrue(archive._marked(caught.exception, 'count_overrun'))
        result = archive.read_document(path, allow_truncated=True)
        self.assertIs(result['truncated'], True)
        self.assertEqual((result['truncated_at']['stopped_in'], result['truncated_at']['block_defs']), ('block_defs', 0))
        self.assertIs(result['truncated_at']['dropped_partial'], True)
        self.assertEqual(result['truncated_at']['reason'], 'count_check')
        self.assertTrue(result['diagnostics'][-1].startswith('Count exceeds the bytes left: '))
        self.assert_prefix(result, self.whole)
        self.assertEqual(len(result['entities']), len(self.whole['entities']))
        self.assertTrue(result['validation']['has_unresolved'])

    def test_cut_just_after_the_image_count(self):
        tail = archive.read_records(IMAGES)['tail_offset']
        path = self.cut_where(IMAGES, 'Invalid embedded image: image count exceeds the remaining bytes', tail, tail + 8)
        with self.assertRaises(RecordError) as caught:
            archive.read_document(path)
        self.assertTrue(str(caught.exception).startswith('Image list truncated'))
        result = archive.read_document(path, allow_truncated=True)
        self.assertIs(result['truncated'], True)
        self.assertEqual((result['truncated_at']['stopped_in'], result['truncated_at']['images']), ('images', 0))
        self.assert_prefix(result, self.whole_images)
        self.assertEqual(len(result['entities']), len(self.whole_images['entities']))

    def test_cut_in_the_header_is_refused(self):
        # ezjww cannot read such a file either; with a result from it, jwwkit still refuses.
        with patch.object(archive, 'read_native_document', lambda path: read_native_document(SAVED)):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_header'], allow_truncated=True)
        self.assertTrue(str(caught.exception).startswith('File truncated in the header'))
        self.assertIsInstance(caught.exception.__cause__, RecordError)
        with self.assertRaises(ValueError):                    # ezjww itself cannot read it
            archive.read_document(self.cut['in_header'], allow_truncated=True)

    def test_ezjww_with_fewer_records_is_refused(self):
        def fewer(path):
            native = read_native_document(path)
            native['entities'] = native['entities'][:5]
            return native

        with patch.object(archive, 'read_native_document', fewer):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_definition'], allow_truncated=True)
        self.assertIn('ezjww returned 5 entities where jwwkit read', str(caught.exception))

    def test_ezjww_with_more_records_in_a_list_read_to_its_end_is_refused(self):
        # The cut is in the definitions: jwwkit read the element list to its end, so the counts must agree.
        def more(path):
            native = read_native_document(path)
            native['entities'] = native['entities'] + native['entities'][-1:]
            return native

        with patch.object(archive, 'read_native_document', more):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_definition'], allow_truncated=True)
        self.assertIn('stopped in block_defs', str(caught.exception))

    def test_an_extra_element_in_the_list_it_stopped_in_is_refused(self):
        # ezjww's element list was never longer than jwwkit's on the cut samples (unobserved): refused.
        def one_more(path):
            native = read_native_document(path)
            native['entities'] = native['entities'] + read_native_document(SAVED)['entities'][10:11]
            return native

        with patch.object(archive, 'read_native_document', one_more):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_entity'], allow_truncated=True)
        self.assertIn('ezjww returned 11 entities where jwwkit read 10 completely (stopped in entities)',
                      str(caught.exception))

    def test_definitions_one_more_is_the_cut_one_and_two_more_are_refused(self):
        # Stopped in the definitions: ezjww's list may hold the definition that was cut (seen on the samples).
        whole = read_native_document(SAVED)['block_defs']
        def more(count):
            def native(path):
                result = read_native_document(path)
                result['block_defs'] = (whole * 3)[:count]
                return result
            return native

        with patch.object(archive, 'read_native_document', more(1)):
            self.assertEqual(archive.read_document(self.cut['in_definition'], allow_truncated=True)['block_defs'], [])
        with patch.object(archive, 'read_native_document', more(2)):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_definition'], allow_truncated=True)
        self.assertIn('ezjww returned 2 block_defs where jwwkit read 0 completely', str(caught.exception))

    def test_definitions_after_the_list_it_stopped_in_are_refused(self):
        # Stopped in the elements: ezjww cannot have read any definition.
        def with_definition(path):
            native = read_native_document(path)
            native['block_defs'] = read_native_document(SAVED)['block_defs']
            return native

        with patch.object(archive, 'read_native_document', with_definition):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_entity'], allow_truncated=True)
        self.assertIn('block_defs where jwwkit read 0', str(caught.exception))

    def test_checks_on_what_was_read_can_refuse(self):
        # The checks made after both lists are read (class schema mix, old versions, count forms) also run on
        # what was read before the cut; a refusal there is kept, with the cut named.
        reason = 'Unsupported class schema mix (mixed class schemas are unobserved): [600, 700]'
        with patch.object(archive, '_check_sequences', side_effect=RecordError(reason)):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_definition'], allow_truncated=True)
        self.assertTrue(str(caught.exception).startswith(reason))
        self.assertIn('the file also ends early', str(caught.exception))

    def test_a_count_form_inside_the_cut_definition_is_not_counted(self):
        class Seen:
            schema_profile = 'strict'
            class_declarations = [dict(schema=700)]
            old_extended_counts = 0
            noncanonical_counts = ['block_defs[1].entities']      # in the definition that was cut

        progress = dict(version=700, stopped_in='block_defs', block_defs=[dict(entities=[])])
        archive._check_partial(Seen, progress)                    # not refused
        self.assertEqual(Seen.noncanonical_counts, ['block_defs[1].entities'])   # restored
        two = dict(progress, block_defs=[dict(entities=[])] * 2)
        # the forms of the definitions read completely are counted: all of them alike is accepted ...
        Seen.noncanonical_counts = ['block_defs[0].entities', 'block_defs[1].entities', 'block_defs[7].entities']
        archive._check_partial(Seen, two)
        # ... and a mix of forms among them is refused, as for a whole drawing
        Seen.noncanonical_counts = ['block_defs[1].entities', 'block_defs[7].entities']
        with self.assertRaises(RecordError) as caught:
            archive._check_partial(Seen, two)
        self.assertIn(archive.MIXED_DEFINITION_COUNT_MESSAGE, str(caught.exception))

    def test_a_mismatch_with_ezjww_is_refused(self):
        def changed(path):
            native = read_native_document(path)
            line = next(e for e in native['entities'] if e['type'] == 'LINE')
            line['end_x'] = line['end_x'] + 1.0
            return native

        with patch.object(archive, 'read_native_document', changed):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_definition'], allow_truncated=True)
        self.assertIn('Native/raw', str(caught.exception))

    def test_class_schema_and_other_profile_reasons_win(self):
        reason = 'Unsupported class schema: 600, class=CDataSen'
        with patch.object(archive, '_read_records_bytes', side_effect=RecordError(reason)):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut['in_definition'], allow_truncated=True)
        self.assertEqual(str(caught.exception), reason)
        with self.assertRaises(RecordError) as own:
            archive.read_records(self.cut['in_definition'], schema_profile='rebro_schema0')
        with self.assertRaises(RecordError) as caught:
            archive.read_document(self.cut['in_definition'], schema_profile='rebro_schema0', allow_truncated=True)
        self.assertEqual(str(caught.exception), str(own.exception))

    def test_other_reasons_keep_the_limited_read(self):
        # jwwkit stops for a reason other than the end of the file: returned with the diagnostic as before.
        with patch.object(archive, '_read_records_bytes', side_effect=RecordError('Unsupported trailer/layout')):
            result = archive.read_document(SAVED, allow_truncated=True)
        self.assertEqual(result['diagnostics'][-1], 'Exact text/embedded attributes unverified: Unsupported trailer/layout')
        self.assertIsNone(result['truncated'])        # not checked: unknown whether it is cut (False only when whole)
        self.assertIsNone(result['truncated_at'])

    def test_open_still_refuses(self):
        for name, path in self.cut.items():
            with self.subTest(name=name):
                with self.assertRaises(RecordError) as caught:
                    CadDocument.open(path)
                self.assertIn('Truncated record', str(caught.exception))

    def test_originals_and_cut_files_are_not_changed(self):
        paths = list(self.cut.values()) + [SAVED, IMAGES]
        before = {path: path.read_bytes() for path in paths}
        for path in paths:
            try:
                archive.read_document(path, allow_truncated=True)
            except ValueError:                       # RecordError, or ezjww that cannot read the header
                pass
        self.assertEqual({path: path.read_bytes() for path in paths}, before)

    def test_a_broken_length_that_overruns_the_file_is_read_as_cut(self):
        # Like #127: the mark is a read past the end, so a length field that is too large counts as an early end,
        # though the file is whole (here the first embedded image's compressed size).
        raw = archive.read_records(IMAGES)
        data = bytearray(IMAGES.read_bytes())
        struct.pack_into('<I', data, raw['images'][0]['size_offset'], len(data))
        broken = self.folder / 'broken_length.jww'
        broken.write_bytes(bytes(data))
        with self.assertRaises(RecordError):
            archive.read_document(broken)
        result = archive.read_document(broken, allow_truncated=True)
        self.assertIs(result['truncated'], True)
        self.assertEqual(result['truncated_at']['file_bytes'], IMAGES.stat().st_size)
        self.assertEqual((result['truncated_at']['stopped_in'], result['truncated_at']['images']), ('images', 0))
        self.assert_prefix(result, self.whole_images)
        self.assertEqual(len(result['entities']), len(self.whole_images['entities']))

    def test_recounted_values_match_ezjww_on_whole_samples(self):
        # The values read_document re-derives for a cut drawing, derived the same way from whole samples, are
        # ezjww's (166 samples in VERIFICATION 33; a few here, so that a new ezjww version that counts differently
        # is noticed).
        compared = 0
        for path in [SAVED, IMAGES] + sorted((FIXTURES / 'jwcad_dimensions').glob('*.jww'))[:3]:
            with self.subTest(path=path.name):
                result = archive.read_document(path)
                cut = path.read_bytes()[:-1]
                trimmed = self.folder / f'recount_{path.name}'
                trimmed.write_bytes(cut)
                try:
                    again = archive.read_document(trimmed, allow_truncated=True)
                except ValueError:
                    continue
                if (len(again['entities']), len(again['block_defs'])) != (len(result['entities']), len(result['block_defs'])):
                    continue
                for key in ('entity_counts', 'validation', 'block_def_names', 'metadata_settings'):
                    self.assertEqual(again[key], result[key], key)
                compared += 1
        self.assertGreaterEqual(compared, 3)


class SyntheticDefinitionsTests(unittest.TestCase):
    """合成の図面で、定義の一覧の中で切れたもの：読み切った定義だけを返す。"""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='jwwkit-allow-truncated-defs-'))
        doc = JwwDocument()
        for number in range(40):
            doc.add_block_definition(f'B{number}', [Line((0, 0), (1, number))], number=number)
        cls.source = cls.folder / 'forty.jww'
        doc.save(cls.source)
        raw = archive.read_records(cls.source)
        start = min(s['base_offset'] for s in raw['spans'] if s['class_name'] == 'CDataList')
        cls.cut = cls.folder / 'cut.jww'
        cls.cut.write_bytes(cls.source.read_bytes()[:(start + raw['tail_offset']) // 2])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_only_definitions_read_completely(self):
        native = read_native_document(self.cut)
        self.assertIn(BLOCK_LIST_TRUNCATED, codes(native))
        whole = archive.read_document(self.source)
        result = archive.read_document(self.cut, allow_truncated=True)
        d = len(result['block_defs'])
        self.assertTrue(0 < d < 40)
        self.assertLessEqual(d, len(native['block_defs']))
        self.assertEqual(result['block_defs'], whole['block_defs'][:d])
        self.assertEqual(result['entities'], whole['entities'])
        self.assertEqual(sorted(result['block_def_names']), list(range(d)))
        self.assertEqual(result['truncated_at']['stopped_in'], 'block_defs')
        self.assertEqual(result['truncated_at']['block_defs'], d)


if __name__ == '__main__':
    unittest.main()
