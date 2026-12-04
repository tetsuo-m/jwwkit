"""Drawing line symbols (Issue #98 stage 3b), compared with drawings the owner made in Jw_cad.

Every sample in tests/fixtures/line_symbol was drawn by the owner in Jw_cad from the
symbol data JW_OPT4.DAT / JW_OPT4B.DAT beside it.  The *_moto drawings are the
drawings before the symbol was placed; the others are what Jw_cad saved."""
import math
import tempfile
import unittest
from pathlib import Path

from jwwkit import CadDocument, LineSymbolFile, draw_line_symbol

HERE = Path(__file__).parent / "fixtures" / "line_symbol"
WRITE = dict(color=2, linetype=1, layer=0, layer_group=0)

# result, base drawing, steps: (file letter, symbol, line_index, point, angle, scale)
# The points are where the owner clicked, as the saved results show them.
SAMPLES = [
    ("sk01_kihon", "sk00_moto", [("A", "TEST1", 0, (-9.586, 11.1111), 0, 1)]),
    ("sk02_naname", "sk02_moto", [("A", "TEST1", 0, (-14.642912, 27.163767), 0, 1)]),
    ("sk03_nagai", "sk03_moto", [("A", "TEST1", 0, (1.061142, 11.141991), 0, 1)]),
    ("sk04_bairitsu2", "sk00_moto", [("A", "TEST1", 0, (-9.762506, 11.111111), 0, 2)]),
    ("sk06_kiranai", "sk00_moto", [("A", "TEST2", None, (-9.762506, 11.141991), 0, 1)]),
    ("sk07_s50", "sk07_moto", [("A", "TEST1", 0, (-9.762506, 11.141991), 0, 1)]),
    ("sk11_ichi", "sk00_moto", [("B", "TEST3", None, (-9.586, 10.9236), 0, 1)]),
    ("sk12_kakudo30", "sk00_moto", [("B", "TEST3", None, (-9.586, 10.9236), 30, 1)]),
    ("sk13_moji", "sk00_moto", [("B", "TEST4", None, (-9.586, 10.9236), 0, 1)]),
    ("sk14_tsugi", "sk00_moto", [("B", "TEST5", None, (-33.2166, 10.9236), 0, 1),
                                 ("B", "TEST6", None, (15.6051, 10.9236), 0, 1)]),
    ("sk15_zokusei", "sk15_moto", [("B", "TEST7", 0, (-9.586, 10.9236), 0, 2)]),
    ("sk16_bairitsu00", "sk00_moto", [("B", "TEST3", None, (-9.586, 10.9236), 0, 2)]),
    ("sk17_zokusei2", "sk17_moto", [("B", "TEST7", 0, (-9.586, 10.9236), 0, 1)]),
    ("sk18_en", "sk02_moto", [("B", "TEST8", 0, (-15.0156, 26.9486), 0, 1)]),
    # the cut line is removed and the rows are appended: the other line comes first
    ("sk19_sen2", "sk19_moto", [("A", "TEST1", 0, (-3.121, -8.4713), 0, 1)]),
    # stage 3c (JW_OPT4C.DAT); a seventh item changes the writing settings
    ("sk21_kijunten", "sk00_moto", [("C", "TEST9", None, (-9.8089, 10.9236), 0, 1)]),
    ("sk22_layernashi", "sk00_moto", [("C", "TEST10", None, (-9.8089, 10.9236), 0, 1, dict(layer=2))]),
    ("sk23_en_sen1", "sk00_moto", [("C", "TEST11", None, (-9.8089, 10.9236), 0, 1, dict(linetype=2))]),
    ("sk24_en_iro7", "sk00_moto", [("C", "TEST12", None, (-9.8089, 10.9236), 0, 1, dict(linetype=2))]),
    ("sk25_daen", "sk00_moto", [("C", "TEST13", None, (-9.8089, 10.9236), 0, 1)]),
    ("sk27_101_10", "sk17_moto", [("C", "TEST14", 0, (-9.8089, 10.9236), 0, 1)]),
    ("sk28_110_10", "sk17_moto", [("C", "TEST15", 0, (-9.8089, 10.9236), 0, 1)]),
    ("sk29_mix30", "sk00_moto", [("C", "TEST16", None, (-9.8089, 10.9236), 30, 1)]),
    ("sk30_kijunten_layernashi", "sk00_moto", [("C", "TEST17", None, (-9.8089, 10.9236), 0, 1, dict(layer=2))]),
    ("sk31_daen_sen1_30", "sk00_moto", [("C", "TEST18", None, (-9.8089, 10.9236), 30, 1, dict(linetype=2))]),
    ("sk32_sen_iro6", "sk00_moto", [("C", "TEST19", 0, (-9.8089, 11.1111), 0, 1, dict(layer=2))]),
    ("sk33_moji_sen", "sk00_moto", [("C", "TEST20", 0, (-9.8089, 11.1111), 0, 1)]),
    ("sk34_moji_sen30", "sk02_moto", [("C", "TEST20", 0, (-15.015569, 26.948614), 0, 1)]),
    # 110 10 alone: the line is removed and redrawn after the other line, as with a cut (sk19)
    ("sk35_110_10_sen2", "sk19_moto", [("C", "TEST15", 0, (-3.121, -8.4713), 0, 1)]),
]


def symbols(letter):
    name = "JW_OPT4.DAT" if letter == "A" else "JW_OPT4%s.DAT" % letter
    return {s.name: s for s in LineSymbolFile.open(HERE / name).symbols()}


def same(test, got, want, label):
    test.assertEqual(len(got), len(want), label)
    for i, (e, f) in enumerate(zip(got, want)):
        test.assertEqual((e.entity_type, dict(e.attributes)), (f.entity_type, dict(f.attributes)), (label, i))
        for key, value in f.geometry.items():
            if isinstance(value, float):
                test.assertAlmostEqual(e.geometry[key], value, 4, (label, i, key))
            else:
                test.assertEqual(e.geometry[key], value, (label, i, key))


class DrawLineSymbolTests(unittest.TestCase):
    def setUp(self):
        self.data = {"A": symbols("A"), "B": symbols("B"), "C": symbols("C")}

    def draw(self, base, steps):
        doc = CadDocument.open(HERE / (base + ".jww"))
        results = [draw_line_symbol(doc, self.data[letter][name], point=point, line_index=line, angle=angle,
                                    scale=scale, write=dict(WRITE, **(change[0] if change else {})))
                   for letter, name, line, point, angle, scale, *change in steps]
        return doc, results

    def test_same_as_jw_cad(self):
        for result, base, steps in SAMPLES:
            with self.subTest(result):
                doc, _ = self.draw(base, steps)
                same(self, doc.entities, CadDocument.open(HERE / (result + ".jww")).entities, result)

    def test_saved_drawing_reads_back_the_same(self):
        doc, _ = self.draw("sk15_moto", [("B", "TEST7", 0, (-9.586, 10.9236), 0, 2)])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.jww"
            doc.save(path)
            same(self, CadDocument.open(path).entities, CadDocument.open(HERE / "sk15_zokusei.jww").entities,
                 "saved")

    def test_result(self):
        _, (cut,) = self.draw("sk00_moto", [("A", "TEST1", 0, (-9.586, 11.1111), 0, 1)])
        self.assertEqual((cut.added, cut.removed, cut.next_symbol), (tuple(range(6)), 0, None))
        _, (placed,) = self.draw("sk00_moto", [("B", "TEST5", None, (0, 0), 0, 1)])
        # the next symbol (TEST6, the fourth in the group) is only named, not drawn
        self.assertEqual((placed.added, placed.removed, placed.next_symbol), ((1, 2), None, 4))

    def test_refused(self):
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        before = doc.entities
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def symbol(*rows, header="1 S"):
                (folder / "JW_OPT4.DAT").write_bytes(
                    ("#G\r\n1\r\n999\r\n" + header + "\r\n" + "\r\n".join(rows) + "\r\n999\r\n").encode("cp932"))
                return LineSymbolFile.open(folder / "JW_OPT4.DAT").symbols()[0]

            cut = ("10 1 -10 0 -2 0", "1 10 2 0 10 0")
            placed = [
                symbol("00 00 0 0 1 0", header="0 S"),                       # instruction count 0
                symbol("00 00 0 0 1 0", header="2 S"),
                symbol("02 02 0 0 1 0"),                                     # pointed line 2
                symbol("20 1 -10 0 -2 0"),
                symbol("09 09 0 0 1 0"),                                     # dummy
                symbol("101 01 0 0 1 0"),                                    # attribute copy without a line
                symbol("300 00 0 0 1 0"),                                    # text-relative position
                symbol("00 00 0 0 1 0 5 1 -11"),                             # own colour and layer
                symbol("00 00 0 0 1 0 2 0"), symbol("00 00 0 0 1 0 2 12"),  # line type 0 or 10 and over
                symbol("00 00 0 0 1 0 12 1"),                                # colour 10 and over
                symbol("00 00 0 0 0 360 1 0 -11 e 2"),                       # own colour with line type 0
                symbol("00 00 0 0 0 360 0 12 -11 e 2"),                      # line type 12
                symbol("01 00 0 0 0 360 0 0 -11 e 2"),                       # circle 00 and 01 mixed
                symbol("00 00 0 0 0 360 0 0 -11 e -2 2.0"),                  # flatness outside 0.1-1.0
                symbol("00 00 0 0 0 360 0 0 -11 e -2 0.05"),
                symbol("00 00 0 0 0 360 0 1 5 e 2"),                         # own layer
                symbol("00 00 0 0 0 180 0 0 -11 e 2"),                       # arc
                symbol("01 01 0 0 0 360 0 0 -11 e -2 0.5"),                  # ellipse 01 01 (sample: 00 00)
                symbol("00 00 0 0 0 180 0 0 -11 e -2 0.5"),                  # elliptic arc
                symbol('00 00 0 0 1 0 10000 102 -11 "A'),                    # reference point other than 中中
                symbol('00 00 0 0 1 0 10000 402 5 "A'),                      # text on its own layer
                symbol('00 00 0 0 1 0 10000 1002 -11 "A'),                   # vertical text
                symbol('00 00 0 0 1 0 10000 2 -11 "A"$<ＭＳ 明朝>'),           # font
                symbol('20000 00 0 0 1 0 10000 2 -11 "A'),                   # text input
                symbol("01 01 0 0 0 0 30000 2 -11"),                         # point
                symbol("01 01 0 0 10 0 10 0 -1 a1 0 5 0 5 12632256"),        # solid
                symbol("500 10 10"), symbol("700 2"), symbol("800 1"), symbol("750"), symbol("11400"),
                symbol("10000 1", "10000 2"),                                # two next-symbol rows
                symbol(*cut),                                                # code 10 without a line
                symbol("1 1 0 0 1 0", "999 0.5", header="1 S"),              # unreadable
                symbol('01 01 0 0 1 0 10000 2 -11 "A'),                      # text 01 (sample: 00 00 only)
                symbol("00 00 0 0 0 360 0 0 -11 E 2"),                       # capital E
            ]
            for s in placed:
                with self.subTest(rows=[r.raw for r in s.rows], reasons=s.reasons):
                    with self.assertRaises(ValueError):
                        draw_line_symbol(doc, s, point=(0, 0))
                    self.assertIs(doc.entities, before)
            on_line = [
                symbol("00 00 0 0 1 0", *cut),                               # 00 row with a pointed line
                symbol('00 00 0 0 1 0 10000 2 -11 "A', *cut),                # text 00 00 with a pointed line
                symbol("01 01 0 0 0 360 0 0 -11 e -3 0.5", *cut),            # ellipse with a pointed line
                symbol("00 00 0 0 0 360 0 0 -11 e 3", *cut),                 # circle 00 (sample sk18: 01 01)
                symbol("01 00 0 0 0 360 0 0 -11 e 3", *cut),
                symbol("10 1 -10 0 -2 0"),                                   # only one cut row
                symbol("10 1 -10 1 -2 1", "1 10 2 0 10 0"),                  # not through the origin
                symbol("10 10 -10 0 10 0"),
                symbol("201 01 0 0 1 0", *cut),
                symbol("110 10 -10 0 10 0", *cut),                           # 110 10 together with cut rows
                symbol("110 10 -10 0 10 0", "110 10 -10 0 10 0"),
                symbol("10 1 -10 0 -2 0", "1 10 2 0 10 0 6 0"),              # line type 0
                symbol("110 1 -10 0 -2 0 6 2", "1 10 2 0 10 0"),             # copy (1xx) with own values
                symbol("110 10 -10 0 10 0 6 2"),
                symbol("10 1 -10 0 -60 0", "1 10 60 0 70 0"),                # longer than the line
            ]
            for s in on_line:
                with self.subTest(rows=[r.raw for r in s.rows]):
                    with self.assertRaises(ValueError):
                        draw_line_symbol(doc, s, point=(-9.586, 11.1111), line_index=0)
                    self.assertIs(doc.entities, before)
        tsymbol = self.data["A"]["TEST1"]
        for kwargs in (dict(line_index=0, angle=30), dict(line_index=0, scale=0), dict(write=dict(colour=2)),
                       dict(point=(math.nan, 0))):
            args = dict(point=(-9.586, 11.1111), line_index=0)
            args.update(kwargs)
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                draw_line_symbol(doc, tsymbol, **args)
        self.assertIs(doc.entities, before)

    def test_pointed_line_conditions(self):
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        doc.add_line((40, 0), (-60, 0))                                       # drawn right to left
        doc.add_circle((0, 0), 5)
        tsymbol = self.data["A"]["TEST1"]
        before = doc.entities
        for index in (1, 2):
            with self.subTest(index=index), self.assertRaises(ValueError):
                draw_line_symbol(doc, tsymbol, point=(0, 0), line_index=index)
        self.assertIs(doc.entities, before)
        # a pointed line with a width: the attribute copy (1xx) was not checked for widths
        wide = CadDocument.open(HERE / "sk17_moto.jww")
        wide.set_entity_attributes(0, width=2)
        with self.assertRaises(ValueError):
            draw_line_symbol(wide, self.data["B"]["TEST7"], point=(-9.586, 10.9236), line_index=0)
        draw_line_symbol(wide, tsymbol, point=(-9.586, 10.9236), line_index=0)  # no copy: drawn

    def test_more_refusals(self):
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        before = doc.entities
        tsymbol = self.data["A"]["TEST1"]
        cases = [
            dict(symbol=tsymbol, point=(-9.586, 11.2), line_index=0),          # point off the line
            dict(symbol=tsymbol, point=(-9.586, 11.1111), line_index=-1),
            dict(symbol=tsymbol, point=(-9.586, 11.1111), line_index=True),
            dict(symbol=tsymbol, point=(-9.586, 11.1111), line_index=1),
            dict(symbol=self.data["B"]["TEST4"], point=(0, 0), scale=2),         # text with a scale
        ]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                draw_line_symbol(doc, **kwargs)
            self.assertIs(doc.entities, before)
        # a line drawn downwards to the right (a negative angle) was not checked
        down = CadDocument.open(HERE / "sk00_moto.jww")
        down.add_line((-50, 20), (50, 0))
        with self.assertRaises(ValueError):
            draw_line_symbol(down, tsymbol, point=(0, 10), line_index=1)

    def test_unverified_font_is_refused(self):
        # the text width comes from the same rule as text_endpoint, which accepts verified fonts only
        for name in ("TEST17", "TEST4"):
            doc = CadDocument.open(HERE / "sk00_moto.jww")
            before = doc.entities
            letter = "C" if name == "TEST17" else "B"
            with self.subTest(name), self.assertRaises(ValueError):
                draw_line_symbol(doc, self.data[letter][name], point=(0, 0), font_name="Unverified Font")
            self.assertIs(doc.entities, before)

    def test_failure_after_the_line_was_removed_restores_the_drawing(self):
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        before = doc.entities
        with self.assertRaises(ValueError):  # layer group 99 fails in add_line, after the cut line was removed
            draw_line_symbol(doc, self.data["A"]["TEST1"], point=(-9.586, 11.1111), line_index=0,
                             write=dict(layer_group=99))
        self.assertIs(doc.entities, before)


if __name__ == "__main__":
    unittest.main()
