"""線色ごとの画面とプリンタ出力の設定（CadDocument.pen_settings、Issue #120）。同梱の見本だけを使う。

- v700 の見本で、jwwkit が自分で読んだ値が ezjww の値（ezjww.read_header を直接呼ぶ、独立した比べ相手）と同じこと。
- 返す形と名前、確かめていない値を返さないこと、色の数の分け方（赤 + 緑×256 + 青×65536）。
- v600 と古い版、照合が合わないとき、開いた後にファイルが変わったとき、確かめていない色の値は拒否すること。
- 線幅の単位：線描画の最大幅が -300 なら 1/100 mm、0 か正ならドット、ほかの負の値は照合の前に拒否すること（Issue #137）。
- 開いた時点の値で、編集では変わらないこと。
値の意味は、Jw_cad で 1 か所ずつ変えた見本（手元の見本、VERIFICATION.md の 35）で確かめた。
"""
import shutil
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ezjww

from jwwkit import CadDocument
from jwwkit import _ezjww_adapter
from jwwkit.reader import pen_settings as module

FIXTURES = Path(__file__).resolve().parent / 'fixtures'
SAVED = FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v700.jww'
V600 = FIXTURES / 'jwcad_saved' / 'jwcad10036_save_v600.jww'
COLOR_KEYS = {'red', 'green', 'blue', 'value'}


def v700_samples():
    paths = []
    for path in sorted(FIXTURES.rglob('*.jww')):
        if path.read_bytes()[8:12] == struct.pack('<I', 700):
            paths.append(path)
    return paths


class PenSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix='jwwkit-pen-settings-'))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def test_shape_and_values_of_a_jwcad_drawing(self):
        result = CadDocument.open(SAVED).pen_settings()
        self.assertEqual(set(result), {'line_colors', 'printer_gray_color', 'screen_background_color',
                                       'screen_gray_color', 'width_unit'})
        self.assertEqual(sorted(result['line_colors']), list(range(1, 9)))
        for pen in result['line_colors'].values():
            self.assertEqual(set(pen), {'screen_width', 'printer_color', 'printer_width', 'printer_point_radius'})
            self.assertEqual(set(pen['printer_color']), COLOR_KEYS)
        self.assertEqual(result['width_unit'], 'hundredth_mm')
        self.assertEqual([result['line_colors'][n]['printer_width'] for n in range(1, 9)],
                         [10, 15, 25, 50, 55, 60, 60, 60])
        self.assertEqual(result['printer_gray_color'], dict(red=123, green=123, blue=123, value=8092539))
        self.assertEqual(result['screen_background_color'], dict(red=0, green=0, blue=0, value=0))

    def test_every_v700_sample_matches_ezjww(self):
        samples = v700_samples()
        compared = 0
        for path in samples:
            with self.subTest(path=path.name):
                try:
                    document = CadDocument.open(path)
                except ValueError:
                    continue                                # samples that are refused on opening
                result = document.pen_settings()
                header = ezjww.read_header(str(path))
                pens, colors = header['pens'], header['palette']['pen_colors']
                self.assertEqual(result['width_unit'], pens['width_unit'])
                for n in range(1, 9):
                    pen = result['line_colors'][n]
                    self.assertEqual(pen['screen_width'], pens['screen_widths'][n])
                    self.assertEqual(pen['printer_color']['value'], pens['printer'][n]['color'])
                    self.assertEqual(pen['printer_width'], pens['printer'][n]['width'])
                    self.assertEqual(pen['printer_point_radius'], pens['printer'][n]['point_radius'])
                self.assertEqual(result['printer_gray_color']['value'], pens['printer'][9]['color'])
                self.assertEqual(result['screen_background_color']['value'], colors[0])
                self.assertEqual(result['screen_gray_color']['value'], colors[9])
                compared += 1
        self.assertGreater(compared, 10)

    def test_color_is_split_red_green_blue(self):
        value = 201 * 65536 + 101 * 256 + 1                 # the w02 sample's line color 1
        self.assertEqual(module._color(value, 'test'), dict(red=1, green=101, blue=201, value=value))
        with self.assertRaises(ValueError):
            module._color(0x01000000, 'test')                # the high byte is unobserved

    def test_unverified_values_are_not_returned(self):
        result = CadDocument.open(SAVED).pen_settings()
        flat = repr(result)
        for word in ('max_draw_width', 'printer_dpi', 'extended', 'point_radius_9', 'line_colors_0'):
            self.assertNotIn(word, flat)
        self.assertNotIn(0, result['line_colors'])
        self.assertNotIn(9, result['line_colors'])

    def test_other_versions_are_refused(self):
        document = CadDocument.open(V600)
        with self.assertRaises(ValueError) as caught:
            document.pen_settings()
        self.assertIn('only for v700', str(caught.exception))
        old = next(p for p in sorted(FIXTURES.rglob('*.jww')) if p.read_bytes()[8:12] == struct.pack('<I', 300))
        document = CadDocument.open(old)
        with self.assertRaises(ValueError) as caught:
            document.pen_settings()
        self.assertIn('only for v700', str(caught.exception))

    def test_a_mismatch_with_ezjww_is_refused(self):
        original = _ezjww_adapter.read_native_pens

        def changed(path):
            native = original(path)
            native['pens'] = dict(native['pens'], screen_widths=[w + 1 for w in native['pens']['screen_widths']])
            return native

        document = CadDocument.open(SAVED)
        with patch.object(_ezjww_adapter, 'read_native_pens', changed):
            with self.assertRaises(ValueError) as caught:
                document.pen_settings()
        self.assertIn('do not match ezjww (screen widths)', str(caught.exception))

    def test_values_not_returned_are_not_compared(self):
        # 14 v700 drawings write 0x02000000 as printer color 0, which ezjww reads as 0; color 0 is not returned,
        # so it is not compared (#120, owner's choice A). A returned value that differs is still refused.
        original = _ezjww_adapter.read_native_pens

        def printer_0_differs(path):
            native = original(path)
            printer = [dict(p) for p in native['pens']['printer']]
            printer[0]['color'] ^= 0x00FFFFFF
            printer[0]['width'] += 1
            native['pens'] = dict(native['pens'], printer=printer, max_draw_width=12345)
            return native

        def printer_9_differs(path):
            native = original(path)
            printer = [dict(p) for p in native['pens']['printer']]
            printer[9]['color'] ^= 1
            native['pens'] = dict(native['pens'], printer=printer)
            return native

        document = CadDocument.open(SAVED)
        expected = document.pen_settings()
        with patch.object(_ezjww_adapter, 'read_native_pens', printer_0_differs):
            self.assertEqual(document.pen_settings(), expected)
        with patch.object(_ezjww_adapter, 'read_native_pens', printer_9_differs):
            with self.assertRaises(ValueError) as caught:
                document.pen_settings()
        self.assertIn('printer gray color', str(caught.exception))

    def test_values_are_those_of_the_opened_file(self):
        copy = self.folder / 'copy.jww'
        copy.write_bytes(SAVED.read_bytes())
        document = CadDocument.open(copy)
        before = document.pen_settings()
        document.add_line((0, 0), (10, 0))                  # editing does not change them
        self.assertEqual(document.pen_settings(), before)
        copy.write_bytes(SAVED.read_bytes() + b'\x00')      # the file changes after opening
        with self.assertRaises(ValueError) as caught:
            document.pen_settings()
        self.assertIn('Source changed since opening', str(caught.exception))

    def test_an_unverified_color_value_is_refused(self):
        raw = bytearray(SAVED.read_bytes())
        _, _, block = module._positions(bytes(raw))
        at = block + module.PRINTER_PENS_IN_BLOCK + 16 * 1      # printer pen 1's color
        struct.pack_into('<I', raw, at, 0x01000000 | struct.unpack_from('<I', raw, at)[0])
        path = self.folder / 'high_byte.jww'
        path.write_bytes(bytes(raw))
        document = CadDocument.open(path)
        with self.assertRaises(ValueError) as caught:
            document.pen_settings()
        # ezjww reads such a value differently, or jwwkit refuses the unobserved high byte: refused either way
        self.assertIn('refused', str(caught.exception))

    def test_an_unverified_screen_color_is_refused_by_jwwkit(self):
        # Screen colors 0 and 9 are compared with ezjww's palette as they are; a high byte there is refused by
        # jwwkit's own check (printer colors with a high byte are refused by the comparison first).
        document = CadDocument.open(SAVED)
        original = _ezjww_adapter.read_native_pens
        raw = bytearray(SAVED.read_bytes())
        _, _, block = module._positions(bytes(raw))
        at = block + module.SCREEN_PENS_IN_BLOCK + 8 * 9            # screen color 9
        struct.pack_into('<I', raw, at, 0x01000000 | struct.unpack_from('<I', raw, at)[0])
        value = struct.unpack_from('<I', raw, at)[0]

        def high(path):
            native = original(path)
            colors = list(native['pen_colors'])
            colors[9] = value
            return dict(native, pen_colors=colors)

        from jwwkit.model import document as document_module
        document._source_bytes = bytes(raw)
        with (patch.object(document_module, '_same_file', lambda path, data: True),
              patch.object(_ezjww_adapter, 'read_native_pens', high)):
            with self.assertRaises(ValueError) as caught:
                document.pen_settings()
        self.assertIn('Unverified color value', str(caught.exception))
        self.assertIn('screen color 9', str(caught.exception))

    def native(self, **changes):
        native = _ezjww_adapter.read_native_pens(SAVED)
        pens = dict(native['pens'])
        for key, value in changes.items():
            if key == 'pen_colors':
                native = dict(native, pen_colors=value)
            else:
                pens[key] = value
        return dict(native, pens=pens)

    def test_each_returned_value_is_compared(self):
        raw = SAVED.read_bytes()
        base = self.native()
        printer = [dict(p) for p in base['pens']['printer']]
        printer[3]['point_radius'] += 0.5
        colors = list(base['pen_colors'])
        colors[0] ^= 1
        for name, native in (('printer pens', self.native(printer=printer)),
                             ('screen colors', self.native(pen_colors=colors)),
                             ('width unit', self.native(width_unit='dot'))):
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as caught:
                    module.pen_settings(raw, native)
                self.assertIn(f'({name})', str(caught.exception))
        for broken in (dict(pens=None, pen_colors=base['pen_colors']), dict(base, pen_colors=None),
                       self.native(printer=[1] * 10), self.native(printer=printer[:5])):
            with self.subTest(broken=repr(broken)[:40]):
                with self.assertRaises(ValueError):
                    module.pen_settings(raw, broken)

    def test_width_unit_dot_and_zero(self):
        raw = bytearray(SAVED.read_bytes())
        _, memo_end, _ = module._positions(bytes(raw))
        at = memo_end + module.MAX_DRAW_WIDTH_FROM_MEMO_END
        struct.pack_into('<i', raw, at, 100)                     # positive: dots (the 120 sample w05)
        self.assertEqual(module.pen_settings(bytes(raw), self.native(width_unit='dot'))['width_unit'], 'dot')
        struct.pack_into('<i', raw, at, 0)                       # zero: not negative, so dots (official description)
        self.assertEqual(module.pen_settings(bytes(raw), self.native(width_unit='dot'))['width_unit'], 'dot')

    def test_only_the_checked_negative_value_is_hundredth_mm(self):
        # Issue #137: -300 is the value of every 1/100 mm sample (120-r1..r4, m1) and of the bundled v700 samples.
        # Other negative values are unverified, refused with the value named, before the ezjww cross-check: even
        # when ezjww reads them as 1/100 mm, and even when the ezjww values are missing.
        raw = bytearray(SAVED.read_bytes())
        _, memo_end, _ = module._positions(bytes(raw))
        at = memo_end + module.MAX_DRAW_WIDTH_FROM_MEMO_END
        self.assertEqual(struct.unpack_from('<i', raw, at)[0], -300)
        self.assertEqual(module.pen_settings(bytes(raw), self.native())['width_unit'], 'hundredth_mm')
        for value in (-500, -100, -13, -1, -299, -301, -2 ** 31):
            struct.pack_into('<i', raw, at, value)
            for native in (self.native(width_unit='hundredth_mm'), dict(pens=None, pen_colors=None)):
                with self.subTest(value=value, native=bool(native['pens'])):
                    with self.assertRaises(ValueError) as caught:
                        module.pen_settings(bytes(raw), native)
                    self.assertIn(f'Unverified line width unit (max draw width {value};', str(caught.exception))

    def test_a_refused_unit_leaves_the_drawing_usable(self):
        # Issue #137: the refusal is only pen_settings(). A drawing whose max draw width is -500 opens, reads and
        # saves as the same drawing with -300 does; the two saved files differ only in that value.
        raw = bytearray(SAVED.read_bytes())
        _, memo_end, _ = module._positions(bytes(raw))
        at = memo_end + module.MAX_DRAW_WIDTH_FROM_MEMO_END
        struct.pack_into('<i', raw, at, -500)
        path = self.folder / 'minus_500.jww'
        path.write_bytes(bytes(raw))
        refused, plain = CadDocument.open(path), CadDocument.open(SAVED)
        with self.assertRaises(ValueError) as caught:
            refused.pen_settings()
        self.assertIn('max draw width -500', str(caught.exception))
        self.assertIn('the drawing itself is read and written as before', str(caught.exception))
        self.assertEqual(len(refused.entities), len(plain.entities))
        refused.save(self.folder / 'minus_500_saved.jww')
        plain.save(self.folder / 'minus_300_saved.jww')
        self.assertEqual(path.read_bytes(), bytes(raw))                  # the opened file is not changed
        saved = bytearray((self.folder / 'minus_500_saved.jww').read_bytes())
        other = bytearray((self.folder / 'minus_300_saved.jww').read_bytes())
        self.assertEqual(len(saved), len(other))
        self.assertEqual([i for i in range(len(saved)) if saved[i] != other[i]],
                         [i for i in range(at, at + 4) if saved[i] != other[i]])
        self.assertEqual(struct.unpack_from('<i', saved, at)[0], -500)

    def test_bundled_v700_samples_are_all_minus_300(self):
        # The bundled v700 samples all carry the checked value, so test_every_v700_sample_matches_ezjww keeps
        # comparing 1/100 mm drawings under the #137 rule. Revisit this when a dot-unit v700 sample is bundled.
        samples = v700_samples()
        self.assertGreater(len(samples), 0)
        for path in samples:
            with self.subTest(path=path.name):
                self.assertEqual(module.read_pen_fields(path.read_bytes())['max_draw_width'], -300)

    def test_a_document_without_a_file_is_refused(self):
        document = CadDocument.open(SAVED)
        document.source = None
        with self.assertRaises(ValueError) as caught:
            document.pen_settings()
        self.assertIn('opened file', str(caught.exception))

    def test_positions_follow_the_header_layout(self):
        # The fields read are where the official description puts them, for the samples: the screen pens right
        # after the parallel line settings, the printer pens after them, and the max draw width.
        raw = SAVED.read_bytes()
        fields = module.read_pen_fields(raw)
        header = ezjww.read_header(str(SAVED))
        self.assertEqual(fields['max_draw_width'], header['pens']['max_draw_width'])
        self.assertEqual(fields['screen_colors'], header['palette']['pen_colors'])
        self.assertEqual([p['width'] for p in fields['printer']], [p['width'] for p in header['pens']['printer']])


if __name__ == '__main__':
    unittest.main()
