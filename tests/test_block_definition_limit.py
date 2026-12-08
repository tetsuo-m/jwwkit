"""ブロック定義の数と、定義の一覧の見張り（Issue #6、#117）。合成の図面だけを使う。

ezjww 0.7.13 までは、定義が 10,000 個を超えると block_defs を空で返した（診断なし）。jwwkit は、その図面を拒否していた。
ezjww 0.7.14 は全部の定義を返すので、jwwkit はそのまま照合して開く（#117）。
- ezjww がまた定義を返さなくなったら、test_ezjww_returns_every_definition_above_10000 が落ちる。
- ezjww が定義を 0 個で返し、jwwkit が数えたときは、数に関係なく専用の文言で拒否する（見張り）。
- ezjww が定義の一覧を最後まで読めなかった（BLOCK_LIST_TRUNCATED）ときは、照合の前と、限定の読取りで返す前に拒否する。
  要素の一覧（ENTITY_LIST_TRUNCATED）と同梱の画像の区間（IMAGE_LIST_TRUNCATED）も同じ（#124。同梱の見本を切った図面）。
  jwwkit 自身の読取りがクラスの版の理由で止まる図面は、jwwkit の理由のまま（test_v600_schema700 のクラスの版のまざり）。
  それ以外で jwwkit が読めないときは、切断の理由で拒否し、jwwkit の理由を文に添える。
"""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jwwkit import CadDocument, JwwDocument
from jwwkit._ezjww_adapter import read_native_document
from jwwkit.line_document import Line
from jwwkit.reader import archive
from jwwkit.reader.archive import BLOCK_LIST_TRUNCATED, ENTITY_LIST_TRUNCATED, IMAGE_LIST_TRUNCATED, RecordError

WATCH_MESSAGE = 'ezjww returned no block definitions'
TRUNCATED_MESSAGE = 'Block definition list truncated'
ENTITY_MESSAGE = 'Entity list truncated'
IMAGE_MESSAGE = 'Image list truncated'
FIXTURES = Path(__file__).resolve().parent / 'fixtures'
GENERIC_MESSAGE = 'Native/raw record count mismatch'


def build(path: Path, count: int) -> Path:
    doc = JwwDocument()
    for number in range(count):
        doc.add_block_definition(f'B{number}', [Line((0, 0), (1, 0))], number=number)
    doc.save(path)
    return path


def cut_in_definitions(source: Path, target: Path) -> Path:
    """Write source cut in the middle of its block definition list (from the first definition to the end)."""
    raw = archive.read_records(source)
    start = min(span['base_offset'] for span in raw['spans'] if span['class_name'] == 'CDataList')
    assert raw['block_defs'] and start < raw['tail_offset']
    data = source.read_bytes()
    target.write_bytes(data[:(start + raw['tail_offset']) // 2])
    return target


def codes(native):
    return [d.get('code') for d in native['diagnostics'] if isinstance(d, dict)]


class BlockDefinitionCountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='jwwkit-block-limit-'))
        cls.at_10000 = build(cls.folder / 'at_10000.jww', 10000)
        cls.over_10000 = build(cls.folder / 'over_10000.jww', 10001)
        cls.small = build(cls.folder / 'small.jww', 3)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_ezjww_returns_every_definition_above_10000(self):
        # ezjww 0.7.13 returned none above 10000 (#6). If a later ezjww does so again, this fails.
        self.assertEqual(len(read_native_document(self.at_10000)['block_defs']), 10000)
        self.assertEqual(len(read_native_document(self.over_10000)['block_defs']), 10001)

    def test_at_10000_reads_and_saves_byte_identical(self):
        self.check_reads_and_saves(self.at_10000, 10000)

    def test_over_10000_reads_and_saves_byte_identical(self):
        # 0.7.13 refused this drawing with the limit reason; 0.7.14 reads it and the cross-check passes.
        self.check_reads_and_saves(self.over_10000, 10001)

    def check_reads_and_saves(self, path, count):
        document = CadDocument.open(path)
        self.assertEqual(len(document.block_definitions), count)
        target = self.folder / ('saved_' + path.name)
        document.save(target)
        self.assertEqual(target.read_bytes(), path.read_bytes())

    def test_no_native_definitions_is_rejected_with_the_watch_reason(self):
        # Whatever jwwkit counts (3 or 10001), ezjww returning none is refused with its own reason.
        def empty(path):
            native = read_native_document(path)
            native['block_defs'] = []
            return native

        for path, count in ((self.small, 3), (self.over_10000, 10001)):
            with self.subTest(count=count), patch.object(archive, 'read_native_document', empty):
                before = path.read_bytes()
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(path)
                message = str(caught.exception)
                self.assertIn(WATCH_MESSAGE, message)
                self.assertIn(f'jwwkit read {count}', message)
                self.assertNotIn(GENERIC_MESSAGE, message)
                with self.assertRaises(RecordError) as caught:
                    CadDocument.open(path)
                self.assertIn(WATCH_MESSAGE, str(caught.exception))
                self.assertEqual(path.read_bytes(), before)

    def test_other_count_mismatch_keeps_generic_reason(self):
        def drop_one(path):
            native = read_native_document(path)
            native['block_defs'] = native['block_defs'][:-1]
            return native

        with patch.object(archive, 'read_native_document', drop_one):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.small)
        self.assertIn(GENERIC_MESSAGE, str(caught.exception))
        self.assertNotIn(WATCH_MESSAGE, str(caught.exception))

    def test_top_level_check_runs_before_definition_check(self):
        # 図面直下の要素の照合が先に行われ、そこで止まれば見張りの文言は出ない（確認役の指摘で追加）。
        def drop_entity(path):
            native = read_native_document(path)
            native['entities'] = native['entities'][:-1]
            native['block_defs'] = []
            return native

        self.assertTrue(read_native_document(self.small)['entities'])
        with patch.object(archive, 'read_native_document', drop_entity):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.small)
        self.assertIn(GENERIC_MESSAGE, str(caught.exception))
        self.assertNotIn(WATCH_MESSAGE, str(caught.exception))

    def test_partial_native_definitions_keep_generic_reason(self):
        # ezjww が定義を1つでも返したら、見張りの文言にはしない（照合は今のまま）。
        one = read_native_document(self.small)['block_defs'][:1]

        def partial(path):
            native = read_native_document(path)
            native['block_defs'] = list(one)
            return native

        with patch.object(archive, 'read_native_document', partial):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.over_10000)
        self.assertIn(GENERIC_MESSAGE, str(caught.exception))
        self.assertNotIn(WATCH_MESSAGE, str(caught.exception))


class TruncatedBlockListTests(unittest.TestCase):
    """ezjww 0.7.14 の BLOCK_LIST_TRUNCATED（定義の一覧を最後まで読めなかった、重さ error）。"""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='jwwkit-block-list-'))
        cls.whole = build(cls.folder / 'forty.jww', 40)
        cls.cut = cut_in_definitions(cls.whole, cls.folder / 'cut.jww')

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_ezjww_reports_the_cut_list(self):
        # If ezjww renames or drops the diagnostic, this fails: then review the refusal below.
        native = read_native_document(self.cut)
        self.assertIn(BLOCK_LIST_TRUNCATED, codes(native))
        self.assertLess(len(native['block_defs']), 40)

    def test_read_document_refuses_the_cut_drawing(self):
        # jwwkit cannot read the cut file, so read_document would fall back to its limited read and
        # return ezjww's partial list of definitions; the diagnostic refuses it instead.
        before = self.cut.read_bytes()
        with self.assertRaises(RecordError) as caught:
            archive.read_records(self.cut)
        self.assertNotIn('Unsupported class schema', str(caught.exception))
        with self.assertRaises(RecordError) as caught:
            archive.read_document(self.cut)
        self.assertIn(TRUNCATED_MESSAGE, str(caught.exception))
        self.assertIn(BLOCK_LIST_TRUNCATED, str(caught.exception))
        self.assertIn('jwwkit could not read it either: Truncated record', str(caught.exception))
        self.assertEqual(self.cut.read_bytes(), before)

    def test_limited_read_never_returns_a_partial_list(self):
        # Whatever jwwkit's own read stops on (other than its class schema reasons), the limited read
        # does not return ezjww's result when ezjww reported the cut list.
        with patch.object(archive, 'read_records', side_effect=RecordError('Unsupported trailer/layout')):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut)
        self.assertIn(TRUNCATED_MESSAGE, str(caught.exception))

    def test_refusal_keeps_jwwkit_reason_as_its_cause(self):
        with self.assertRaises(RecordError) as caught:
            archive.read_document(self.cut)
        self.assertIsInstance(caught.exception.__cause__, RecordError)
        self.assertIn('Truncated record', str(caught.exception.__cause__))

    def test_class_schema_reason_wins_over_the_diagnostic(self):
        # jwwkit's class schema reasons are raised as before, even when ezjww reported the cut list.
        reason = 'Unsupported class schema: 600, class=CDataSen'
        with patch.object(archive, 'read_records', side_effect=RecordError(reason)):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cut)
        self.assertEqual(str(caught.exception), reason)

    def test_other_profile_reason_wins_over_the_diagnostic(self):
        # Outside the strict profile, jwwkit's own reason is raised as before (no limited read).
        before = self.cut.read_bytes()
        with self.assertRaises(RecordError) as own:
            archive.read_records(self.cut, schema_profile='rebro_schema0')
        with self.assertRaises(RecordError) as caught:
            archive.read_document(self.cut, schema_profile='rebro_schema0')
        self.assertEqual(str(caught.exception), str(own.exception))
        self.assertNotIn(TRUNCATED_MESSAGE, str(caught.exception))
        self.assertEqual(self.cut.read_bytes(), before)

    def test_check_folder_classifies_the_refusal_with_jwwkit_reason(self):
        # The refusal ends with jwwkit's own reason; check-folder still names it a cut definition list.
        from jwwkit._commands import check_folder
        expected = check_folder.reason_of('Block definition list truncated')
        self.assertEqual(expected, 'ブロック定義の一覧が途中で切れている')
        with self.assertRaises(RecordError) as caught:
            archive.read_document(self.cut)
        messages = [str(caught.exception)]
        for reason in ('Unsupported noncanonical/64-bit sequence count (test)', 'Extended sequence count unobserved for (1, 2)',
                       'Unsupported point style 5', "'cp932' codec can't decode byte 0x81 in position 3: illegal multibyte sequence",
                       'Unsupported JWW version 250', 'Unobserved point form'):
            with patch.object(archive, 'read_records', side_effect=RecordError(reason)):
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(self.cut)
            messages.append(str(caught.exception))
        for message in messages:
            with self.subTest(message=message):
                self.assertIn(TRUNCATED_MESSAGE, message)
                self.assertEqual(check_folder.reason_of(message), expected)

    def test_open_refuses_the_cut_drawing(self):
        # CadDocument.open reads the file itself first and stops where it is cut, with its own reason.
        before = self.cut.read_bytes()
        with self.assertRaises(RecordError) as caught:
            CadDocument.open(self.cut)
        self.assertIn('Truncated record', str(caught.exception))
        self.assertNotIn(TRUNCATED_MESSAGE, str(caught.exception))
        self.assertEqual(self.cut.read_bytes(), before)

    def test_diagnostic_is_refused_even_when_jwwkit_reads_the_whole_list(self):
        # The refusal comes from ezjww's diagnostic itself, before the cross-check, on either entrance.
        def reported(path):
            native = read_native_document(path)
            native['diagnostics'].append({'code': BLOCK_LIST_TRUNCATED, 'severity': 'error', 'message': 'test',
                                          'action': 'skipped', 'details': {}})
            return native

        with patch.object(archive, 'read_native_document', reported):
            for read in (archive.read_document, CadDocument.open):
                with self.subTest(read=read.__qualname__):
                    with self.assertRaises(RecordError) as caught:
                        read(self.whole)
                    self.assertIn(TRUNCATED_MESSAGE, str(caught.exception))

    def test_other_diagnostics_are_not_refused_here(self):
        # IMAGE_LIST_TRUNCATED was the example here until #124 refused it too; another code takes its place.
        def reported(path):
            native = read_native_document(path)
            native['diagnostics'].append({'code': 'CP932_DECODE_REPLACED', 'severity': 'error', 'message': 'test',
                                          'action': 'skipped', 'details': {}})
            return native

        with patch.object(archive, 'read_native_document', reported):
            result = archive.read_document(self.whole)
        self.assertEqual(len(result['block_defs']), 40)


class TruncatedEntityAndImageListTests(unittest.TestCase):
    """ezjww 0.7.14 の ENTITY_LIST_TRUNCATED（要素の一覧）と IMAGE_LIST_TRUNCATED（同梱の画像の区間）（#124）。"""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='jwwkit-lists-'))
        source = FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww'
        # spans give each entity's record as file offsets (base_offset to end): cut in the middle of the 11th
        span = archive.read_records(source)['spans'][10]
        data = source.read_bytes()
        cls.source = source
        cls.cut_entities = cls.folder / 'entities.jww'
        cls.cut_entities.write_bytes(data[:(span['base_offset'] + span['end']) // 2])
        cls.images_source = FIXTURES / 'jwcad_images' / 'a1.jww'
        tail = archive.read_records(cls.images_source)['tail_offset']   # the image archive starts here
        data = cls.images_source.read_bytes()
        cls.cut_images = cls.folder / 'images.jww'
        cls.cut_images.write_bytes(data[:(tail + len(data)) // 2])
        cls.cases = ((cls.cut_entities, ENTITY_LIST_TRUNCATED, ENTITY_MESSAGE),
                     (cls.cut_images, IMAGE_LIST_TRUNCATED, IMAGE_MESSAGE))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_ezjww_reports_the_cut_lists(self):
        # If ezjww renames or drops a diagnostic, or changes what it returns with it, this fails: then review the
        # refusals below and docs/ezjww_adapter_contract.md.
        for path, code, _ in self.cases:
            with self.subTest(code=code):
                self.assertIn(code, codes(read_native_document(path)))
        whole = read_native_document(self.source)
        cut = read_native_document(self.cut_entities)
        self.assertEqual(len(cut['entities']), 10)                   # the entities before the cut one
        self.assertEqual((len(whole['block_defs']), len(cut['block_defs'])), (1, 0))   # definitions not read
        whole = read_native_document(self.images_source)
        cut = read_native_document(self.cut_images)
        self.assertEqual((len(cut['entities']), len(cut['block_defs'])),
                         (len(whole['entities']), len(whole['block_defs'])))  # the drawing itself is complete

    def test_read_document_refuses_the_cut_drawing_with_jwwkit_reason(self):
        # Before #124 the limited read returned ezjww's partial result with the diagnostic.
        for path, code, message in self.cases:
            with self.subTest(code=code):
                before = path.read_bytes()
                with self.assertRaises(RecordError) as own:
                    archive.read_records(path)
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(path)
                self.assertTrue(str(caught.exception).startswith(message))
                self.assertIn(code, str(caught.exception))
                self.assertIn(f'jwwkit could not read it either: {own.exception}', str(caught.exception))
                self.assertIsInstance(caught.exception.__cause__, RecordError)
                self.assertEqual(path.read_bytes(), before)

    def test_class_schema_and_other_profile_reasons_win(self):
        reason = 'Unsupported class schema: 600, class=CDataSen'
        for path, code, message in self.cases:
            with self.subTest(code=code):
                with patch.object(archive, 'read_records', side_effect=RecordError(reason)):
                    with self.assertRaises(RecordError) as caught:
                        archive.read_document(path)
                self.assertEqual(str(caught.exception), reason)
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(path, schema_profile='rebro_schema0')
                self.assertNotIn(message, str(caught.exception))

    def test_open_refuses_with_its_own_reason(self):
        for path, code, message in self.cases:
            with self.subTest(code=code):
                with self.assertRaises(RecordError) as caught:
                    CadDocument.open(path)
                self.assertNotIn(message, str(caught.exception))

    def test_diagnostics_are_refused_even_when_jwwkit_reads_the_whole_drawing(self):
        # The refusal comes from ezjww's diagnostic itself, before the cross-check, on either entrance; with more
        # than one, the first in reading order (entities, definitions, images) is named.
        for added, message in (((ENTITY_LIST_TRUNCATED,), ENTITY_MESSAGE), ((IMAGE_LIST_TRUNCATED,), IMAGE_MESSAGE),
                               ((IMAGE_LIST_TRUNCATED, BLOCK_LIST_TRUNCATED), TRUNCATED_MESSAGE),
                               ((IMAGE_LIST_TRUNCATED, BLOCK_LIST_TRUNCATED, ENTITY_LIST_TRUNCATED), ENTITY_MESSAGE)):
            def reported(path, added=added):
                native = read_native_document(path)
                for code in added:
                    native['diagnostics'].append({'code': code, 'severity': 'error', 'message': 'test',
                                                  'action': 'skipped', 'details': {}})
                return native

            with patch.object(archive, 'read_native_document', reported):
                for read in (archive.read_document, CadDocument.open):
                    with self.subTest(added=added, read=read.__qualname__):
                        with self.assertRaises(RecordError) as caught:
                            read(self.images_source)
                        self.assertTrue(str(caught.exception).startswith(message))
                        self.assertNotIn('jwwkit could not read it either', str(caught.exception))

    def test_check_folder_names_the_cut_list(self):
        from jwwkit._commands import check_folder
        for path, code, message in self.cases:
            with self.subTest(code=code):
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(path)
                self.assertEqual(check_folder.reason_of(str(caught.exception)), check_folder.reason_of(message))
                self.assertNotEqual(check_folder.reason_of(message), 'その他の拒否')


if __name__ == '__main__':
    unittest.main()
