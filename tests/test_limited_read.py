"""read_document の限定の読取り（jwwkit 自身が読めない図面で、ezjww の結果を照合せずに返す道）（Issue #127）。

- ファイルが途中で終わっている図面（jwwkit が読む途中でファイルの終わりに来た）は、返さずに拒否する（案 B）。
  拒否の文は `File truncated: jwwkit could not read the file to the end (<jwwkit の理由>), so the drawing is refused`。
  jwwkit の例外を __cause__ に残す。ezjww が一覧の切断を知らせたときは、今までどおりそちらの文が先（#117、#124）。
- ほかの理由で返すときは、文字の有無に関係なく、いつも診断を付ける（案 A）。文字・寸法があるときの文は今までと同じ。
- CadDocument.open は、今までどおり jwwkit の理由（Truncated record）で止まる。例外の種類も RecordError のまま。
合成の図面と同梱の見本を切ったものだけを使う。
"""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jwwkit import CadDocument, JwwDocument
from jwwkit._ezjww_adapter import read_native_document
from jwwkit.reader import archive
from jwwkit.reader.archive import Cursor, RecordError

FIXTURES = Path(__file__).resolve().parent / 'fixtures'
FILE_TRUNCATED = 'File truncated: jwwkit could not read the file to the end ('
REFUSED_END = '), so the drawing is refused'
TEXT_DIAGNOSTIC = 'Exact text/embedded attributes unverified: '
NO_TEXT_DIAGNOSTIC = 'jwwkit could not verify the drawing: '
OTHER_REASON = 'Unsupported trailer/layout'


def without_text(path):
    """ezjww's result with every TEXT/DIMENSION removed (a drawing without text)."""
    native = read_native_document(path)
    keep = lambda items: [e for e in items if e['type'] not in ('TEXT', 'DIMENSION')]
    native['entities'] = keep(native['entities'])
    for definition in native['block_defs']:
        definition['entities'] = keep(definition['entities'])
    return native


def list_codes(native):
    return {d.get('code') for d in native['diagnostics'] if isinstance(d, dict)} & {
        archive.ENTITY_LIST_TRUNCATED, archive.BLOCK_LIST_TRUNCATED, archive.IMAGE_LIST_TRUNCATED}


class FileEndedFlagTests(unittest.TestCase):
    def test_cursor_marks_only_a_read_past_the_end(self):
        with self.assertRaises(RecordError) as caught:
            Cursor(b'abc').take(4)
        self.assertTrue(caught.exception.file_ended)
        self.assertIs(type(caught.exception), RecordError)
        with self.assertRaises(RecordError) as caught:
            Cursor(b'abc').take(-1)                  # a negative length is a broken count, not an early end
        self.assertFalse(caught.exception.file_ended)

    def test_the_mark_is_found_through_the_wrapping(self):
        inner = RecordError('Truncated record at 3')
        inner.file_ended = True
        try:
            try:
                raise inner
            except RecordError as exc:
                raise RecordError('Truncated record at 3; element=trailer; offset=3') from exc
        except RecordError as outer:
            self.assertTrue(archive._file_ended(outer))
        self.assertFalse(archive._file_ended(RecordError('Truncated record at 3')))   # the words alone do not count
        self.assertFalse(archive._file_ended(None))


class TruncatedFileTests(unittest.TestCase):
    """案 B：ファイルが途中で終わる図面は拒否する。"""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='jwwkit-limited-read-'))
        doc = JwwDocument()
        for i in range(5):
            doc.add_line((0, i), (10, i))
        synthetic = cls.folder / 'lines.jww'
        doc.save(synthetic)
        saved = FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww'
        cls.cuts = []
        for name, source in (('synthetic', synthetic), ('saved', saved)):
            data = source.read_bytes()
            tail = archive.read_records(source)['tail_offset']
            # one byte short, at the trailer, and inside the last record before the trailer
            for cut in (len(data) - 1, tail, tail - 2):
                path = cls.folder / f'{name}_{cut}.jww'
                path.write_bytes(data[:cut])
                cls.cuts.append(path)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_cuts_reach_the_limited_read(self):
        # The cut files are the ones read_document returned before #127: jwwkit stops at the end of the file,
        # outside the class schema reasons, and ezjww reports no cut list.
        for path in self.cuts:
            with self.subTest(path=path.name):
                with self.assertRaises(RecordError) as caught:
                    archive.read_records(path)
                self.assertTrue(str(caught.exception).startswith('Truncated record at '))
                self.assertTrue(archive._file_ended(caught.exception))
                self.assertFalse(list_codes(read_native_document(path)))

    def test_read_document_refuses_with_jwwkit_reason(self):
        for path in self.cuts:
            with self.subTest(path=path.name):
                before = path.read_bytes()
                with self.assertRaises(RecordError) as own:
                    archive.read_records(path)
                with self.assertRaises(RecordError) as caught:
                    archive.read_document(path)
                self.assertIs(type(caught.exception), RecordError)
                self.assertEqual(str(caught.exception), f'{FILE_TRUNCATED}{own.exception}{REFUSED_END}')
                self.assertIsInstance(caught.exception.__cause__, RecordError)
                self.assertEqual(str(caught.exception.__cause__), str(own.exception))
                self.assertEqual(path.read_bytes(), before)

    def test_refused_with_or_without_text(self):
        with patch.object(archive, 'read_native_document', without_text):
            for path in self.cuts:
                with self.subTest(path=path.name):
                    with self.assertRaises(RecordError) as caught:
                        archive.read_document(path)
                    self.assertTrue(str(caught.exception).startswith(FILE_TRUNCATED))

    def test_class_schema_and_other_profile_reasons_win(self):
        reason = 'Unsupported class schema: 600, class=CDataSen'
        path = self.cuts[0]
        with patch.object(archive, 'read_records', side_effect=RecordError(reason)):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(path)
        self.assertEqual(str(caught.exception), reason)
        with self.assertRaises(RecordError) as own:
            archive.read_records(path, schema_profile='rebro_schema0')
        with self.assertRaises(RecordError) as caught:
            archive.read_document(path, schema_profile='rebro_schema0')
        self.assertEqual(str(caught.exception), str(own.exception))

    def test_cut_list_diagnostics_still_come_first(self):
        # A file ezjww also reports as cut keeps the refusal of #117/#124 (with jwwkit's reason added).
        def reported(path):
            native = read_native_document(path)
            native['diagnostics'].append({'code': archive.ENTITY_LIST_TRUNCATED, 'severity': 'error',
                                          'message': 'test', 'action': 'skipped', 'details': {}})
            return native

        with patch.object(archive, 'read_native_document', reported):
            with self.assertRaises(RecordError) as caught:
                archive.read_document(self.cuts[0])
        self.assertTrue(str(caught.exception).startswith('Entity list truncated'))
        self.assertIn('jwwkit could not read it either: Truncated record', str(caught.exception))

    def test_open_keeps_its_own_reason(self):
        for path in self.cuts:
            with self.subTest(path=path.name):
                with self.assertRaises(RecordError) as caught:
                    CadDocument.open(path)
                self.assertIs(type(caught.exception), RecordError)
                self.assertIn('Truncated record', str(caught.exception))
                self.assertNotIn('File truncated', str(caught.exception))

    def test_check_folder_names_a_cut_file(self):
        from jwwkit._commands import check_folder
        with self.assertRaises(RecordError) as caught:
            archive.read_document(self.cuts[0])
        self.assertEqual(check_folder.reason_of(str(caught.exception)), 'ファイルが途中で切れている（空のファイルを含む）')


class AlwaysDiagnosedTests(unittest.TestCase):
    """案 A：ほかの理由で限定の読取りが返すときは、いつも診断を付ける。"""

    source = FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww'

    def read(self, native=read_native_document, reason=OTHER_REASON):
        with patch.object(archive, 'read_records', side_effect=RecordError(reason)), \
                patch.object(archive, 'read_native_document', native):
            return archive.read_document(self.source)

    def test_with_text_the_words_are_unchanged(self):
        result = self.read()
        self.assertEqual(result['diagnostics'][-1], f'{TEXT_DIAGNOSTIC}{OTHER_REASON}')
        self.assertNotIn(f'{NO_TEXT_DIAGNOSTIC}{OTHER_REASON}', result['diagnostics'])

    def test_without_text_a_diagnostic_is_added(self):
        # Before #127 a drawing without text came back with no diagnostic at all.
        result = self.read(without_text)
        self.assertEqual(result['diagnostics'][-1], f'{NO_TEXT_DIAGNOSTIC}{OTHER_REASON}')
        self.assertNotIn(f'{TEXT_DIAGNOSTIC}{OTHER_REASON}', result['diagnostics'])
        self.assertEqual(result['entities'], without_text(self.source)['entities'])

    def test_the_words_alone_do_not_refuse(self):
        # Only a read that reached the end of the file is refused; a reason that merely reads the same is returned.
        result = self.read(reason='Truncated record at 3')
        self.assertEqual(result['diagnostics'][-1], f'{TEXT_DIAGNOSTIC}Truncated record at 3')

    def test_a_broken_length_that_is_not_an_early_end_is_returned(self):
        # A negative length is a broken count, not an early end of the file: the cursor does not mark it, and the
        # limited read returns the result with its diagnostic as before.
        def broken(path, *, schema_profile='strict'):
            try:
                Cursor(b'abc').take(-1)
            except RecordError as exc:
                raise RecordError(f'{exc}; element=trailer; offset=0') from exc

        with patch.object(archive, 'read_records', broken):
            result = archive.read_document(self.source)
        self.assertEqual(result['diagnostics'][-1], f'{TEXT_DIAGNOSTIC}Truncated record at 0; element=trailer; offset=0')

    def test_a_whole_drawing_gets_no_diagnostic(self):
        # jwwkit reads the uncut drawing: the cross-check runs and nothing is added (unchanged by #127).
        before = read_native_document(self.source)['diagnostics']
        self.assertEqual(archive.read_document(self.source)['diagnostics'], before)


if __name__ == '__main__':
    unittest.main()
