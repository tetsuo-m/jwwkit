"""Drawing line symbols (Issue #98 stage 3b), compared with drawings the owner made in Jw_cad.

Every sample in tests/fixtures/line_symbol was drawn by the owner in Jw_cad from the
symbol data JW_OPT4.DAT / JW_OPT4B.DAT beside it.  The *_moto drawings are the
drawings before the symbol was placed; the others are what Jw_cad saved."""
import math
from fractions import Fraction
import tempfile
import unittest
from pathlib import Path

from jwwkit import CadDocument, LineSymbolFile, draw_line_symbol

HERE = Path(__file__).parent / "fixtures" / "line_symbol"
WRITE = dict(color=2, linetype=1, layer=0, layer_group=0)

# result, base drawing, steps: (file letter, symbol, line_index, point, angle, scale
# [, writing-setting changes [, texts [, scale_point]]])
# The points are where the owner clicked, as the saved results show them.
P = (-5.35031847133758, 10.923566878980893)  # the left end of line a in sk60_moto and sk66_moto


def q(dx, dy):
    """The mouse scale point the owner right-clicked: a line end, dx, dy from P."""
    return (P[0] + dx, P[1] + dy)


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
    # Issue #104 stage 2 (JW_OPT4D.DAT): text input and change, the caller's text replaces the row's
    ("sk41_nyuryoku", "sk00_moto", [("D", "TEST21", None, (-9.8089, 10.9236), 0, 1, {}, ["ABC"])]),
    ("sk42_henkou", "sk00_moto", [("D", "TEST22", None, (-9.8089, 10.9236), 0, 1, {}, ["34"])]),
    # a left cut row alone: the right part of the line is not drawn again
    ("sk44_hidari", "sk00_moto", [("D", "TEST28", 0, (-9.8089, 11.1111), 0, 1)]),
    # 101 01 circle: the pointed line's attributes
    ("sk46_en_101", "sk17_moto", [("D", "TEST30", 0, (-9.8089, 10.9236), 0, 1)]),
    ("sk48_enko", "sk00_moto", [("D", "TEST32", None, (-9.8089, 10.9236), 0, 1)]),
    # instruction count 0: put at the clicked point, near a line end or away from the line
    ("sk49_ic0_sen", "sk00_moto", [("D", "TEST33", None, (-56.8471, 10.9236), 0, 1)]),
    ("sk50_ic0_ten", "sk00_moto", [("D", "TEST33", None, (-9.8089, 36.1146), 0, 1)]),
    # the origin shift (500) does not move the drawn symbol
    ("sk51_genten", "sk00_moto", [("D", "TEST34", None, (-9.8089, 10.9236), 0, 1)]),
    # Issue #104 stage 3.  The command row 15000 is not run; the other rows are drawn (end: sk43, start: sk54)
    ("sk43_command", "sk00_moto", [("D", "TEST23", None, (-9.8089, 10.9236), 0, 1, {}, ["ABC"])]),
    ("sk54_command_saki", "sk00_moto", [("F", "TEST37", None, (-9.8089, 10.9236), 0, 1)]),
    # 100 00 on a pointed line: not turned (sk45), the line's attributes (sk45b)
    ("sk45_100_00_30", "sk02_moto", [("D", "TEST29", 0, (-15.015569, 26.948614), 0, 1)]),
    ("sk45b_100_zokusei", "sk17_moto", [("F", "TEST36", 0, (-9.8089, 10.9236), 0, 1)]),
    # a 1xx line with its own colour and line type: those values, the line's layer (sk47b)
    ("sk47_110_iro", "sk17_moto", [("D", "TEST31", 0, (-9.8089, 10.9236), 0, 1)]),
    ("sk47b_110_iro34", "sk17_moto", [("F", "TEST35", 0, (-9.8089, 10.9236), 0, 1)]),
    # after a symbol with a decimal instruction count, "the third" is TEST27 (sk53)
    ("sk53_shosu_tsugi", "sk00_moto", [("E", "TEST26", None, (-33.2166, 10.9236), 0, 1),
                                       ("E", "TEST27", None, (15.6051, 10.9236), 0, 1)]),
    # Issue #104 stage 4.  The scale the mouse gives (JW_OPT4G.DAT, JW_OPT4H.DAT): (scale point - P) /
    # base point; 762 uses the y scale for x too; lines that become 0 long are not kept
    ("sk61_m762_x2", "sk60_moto", [("G", "TEST38", None, P, 0, 1, {}, [], q(20, 0))]),
    ("sk62_m762_minus", "sk60_moto", [("G", "TEST38", None, P, 0, 1, {}, [], q(-10, 5))]),
    ("sk63_m760_xy", "sk60_moto", [("G", "TEST39", None, P, 0, 1, {}, [], q(20, 10))]),
    ("sk64_m760_x", "sk60_moto", [("G", "TEST39", None, P, 0, 1, {}, [], q(-10, 0))]),
    ("sk65_m762_moji", "sk60_moto", [("G", "TEST40", None, P, 0, 1, {}, [], q(20, 0))]),
    ("sk67_m762_x2", "sk60_moto", [("G", "TEST38", None, P, 0, 1, {}, [], q(20, 10))]),
    ("sk68_m762_minus", "sk66_moto", [("G", "TEST38", None, P, 0, 1, {}, [], q(0, -5))]),
    ("sk69_m762_moji2", "sk60_moto", [("G", "TEST40", None, P, 0, 1, {}, [], q(20, 10))]),
    # 06: the scaled base point plus the unscaled offset from the base point
    ("sk70_m762_06", "sk60_moto", [("H", "TEST41", None, P, 0, 1, {}, [], q(20, 10))]),
    ("sk71_m762_06_1", "sk60_moto", [("H", "TEST41", None, P, 0, 1, {}, [], q(-10, 5))]),
    ("sk72_m760_06", "sk60_moto", [("H", "TEST42", None, P, 0, 1, {}, [], q(20, 10))]),
    ("sk73_m762_nyuryoku", "sk60_moto", [("H", "TEST43", None, P, 0, 1, {}, ["XY"], q(20, 10))]),
    ("sk75_m762_kumiawase", "sk60_moto", [("H", "TEST44", None, P, 0, 1, {}, ["XY"], q(20, 10))]),
    # instruction count 0: a first command row 15000 is not run; text input is drawn
    ("sk76_15000_ic0", "sk60_moto", [("H", "TEST45", None, P, 0, 1, {}, ["XY"])]),
    # Issue #104 stage 5 (JW_OPT4I.DAT).  Text input 25006 06 with the reference point 左中 (3) and
    # 右中 (5); two text input rows are asked for in row order (XY, then UV).  sk79 (760 with a base
    # point y of 0) is kept as the record of that case; it is still refused (test_mouse_scale_refusals).
    ("sk77_m762_kijun3", "sk60_moto", [("I", "TEST46", None, P, 0, 1, {}, ["XY"], q(20, 10))]),
    ("sk78_m762_moji2", "sk60_moto", [("I", "TEST47", None, P, 0, 1, {}, ["XY", "UV"], q(20, 10))]),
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
        self.data = {letter: symbols(letter) for letter in "ABCDEFGHI"}

    def draw(self, base, steps):
        doc = CadDocument.open(HERE / (base + ".jww"))
        results = [draw_line_symbol(doc, self.data[letter][name], point=point, line_index=line, angle=angle,
                                    scale=scale, write=dict(WRITE, **(extra[0] if extra else {})),
                                    texts=extra[1] if len(extra) > 1 else (),
                                    scale_point=extra[2] if len(extra) > 2 else None)
                   for letter, name, line, point, angle, scale, *extra in steps]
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
                symbol("01 01 0 0 1 0", header="0 S"),                       # instruction count 0 with 01
                symbol('21000 00 0 0 1 0 10000 2 "A', header="0 S"),         # ... with text change
                symbol("00 00 0 0 1 0", "00 01 0 0 1 0", header="0 S"),        # ... with 00 01
                symbol("00 00 0 0 1 0", header="2 S"), symbol("00 00 0 0 1 0", header="10 S"),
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
                symbol("01 01 0 0 0 180 0 0 -11 e 2"),                       # arc 01 01 (sample: 00 00)
                symbol("00 00 0 0 270 90 0 0 -11 e 2"),                      # arc passing 0 degrees
                symbol("00 00 0 0 0 400 0 0 -11 e 2"),
                symbol("00 00 0 0 90 90 0 0 -11 e 2"),                       # arc of no length
                symbol('21000 01 0 0 1 0 10000 2 "A'),                        # text change 01
                symbol('20001 00 0 0 1 0 10000 2 -11 "A'),                   # text input 20001
                symbol("00 00 0 0 0 180 1 0 -11 e 2"),                       # arc with line type 0
                symbol("01 01 0 0 0 360 0 0 -11 e -2 0.5"),                  # ellipse 01 01 (sample: 00 00)
                symbol("00 00 0 0 0 180 0 0 -11 e -2 0.5"),                  # elliptic arc
                symbol('00 00 0 0 1 0 10000 102 -11 "A'),                    # reference point other than 中中
                symbol('00 00 0 0 1 0 10000 402 5 "A'),                      # text on its own layer
                symbol('00 00 0 0 1 0 10000 1002 -11 "A'),                   # vertical text
                symbol('00 00 0 0 1 0 10000 2 -11 "A"$<ＭＳ 明朝>'),           # font
                symbol('20000 00 0 0 1 0 10000 2 -11 "A'),                   # text input without texts
                symbol('20000 01 0 0 1 0 10000 2 -11 "A'),                   # text input 01
                symbol('22000 00 0 0 1 0 10000 2 -11 "A'),                   # text skip
                symbol('25006 06 0 0 1 0 10000 2 -11 "A'),                   # text with a mouse scale
                symbol('25006 06 0 0 1 0 10000 302 -11 "A'),                 # ... 左中 without a mouse scale
                symbol('25006 06 0 0 1 0 10000 502 -11 "A', header="0 S"),   # ... 右中, instruction count 0
                symbol("01 01 0 0 0 0 30000 2 -11"),                         # point
                symbol("01 01 0 0 10 0 10 0 -1 a1 0 5 0 5 12632256"),        # solid
                symbol("700 2"), symbol("800 1"), symbol("750"), symbol("11400"), symbol("12930"),
                symbol("00 00 0 0 1 0", "15000", "00 00 0 0 2 0"),           # 15000 between rows
                symbol("00 00 0 0 1 0", "15000", header="0 S"),              # 15000 last, instruction count 0
                symbol("15000"), symbol("15000", "08 00 0 0 1 0"),           # 15000 with nothing drawn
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
                symbol("1 10 2 0 10 0"),                                     # a right cut row alone
                symbol("10 1 -10 0 -2 0", "10 1 -10 0 -2 0"),                # two left cut rows
                symbol("15000", "15000", "01 01 0 0 1 0", *cut),             # two command rows
                symbol("15000", "01 01 0 0 1 0", *cut),                      # 15000 with a pointed line
                symbol("110 10 -10 0 10 0 6 2"),                             # values on 1xx other than 110 01
                symbol("10 1 -10 0 -2 0", "101 10 2 0 10 0 3 4"),
                symbol("101 01 -2 -2 2 -2 3 4", *cut),
                symbol("100 00 -2 -2 2 -2 3 4", *cut),
                symbol("00 00 0 0 0 180 0 0 -11 e 2", *cut),                 # arc on a pointed line
                symbol("101 01 0 0 0 360 3 4 -11 e 3", *cut),                # copied circle with own values
                symbol('20000 00 0 0 1 0 10000 2 -11 "A', *cut),             # text input on a pointed line
                symbol("01 01 0 0 1 0", *cut, header="0 S"),                 # instruction count 0 on a line
                symbol("500 10 10", *cut),                                   # origin shift on a pointed line
                symbol("10 1 -100 0 -60 0"),                                 # left cut outside the line
                symbol("10 1 -10 1 -2 1", "1 10 2 0 10 0"),                  # not through the origin
                symbol("10 10 -10 0 10 0"),
                symbol("201 01 0 0 1 0", *cut),
                symbol("110 10 -10 0 10 0", *cut),                           # 110 10 together with cut rows
                symbol("110 10 -10 0 10 0", "110 10 -10 0 10 0"),
                symbol("10 1 -10 0 -2 0", "1 10 2 0 10 0 6 0"),              # line type 0
                symbol("110 1 -10 0 -2 0 0 2", "1 10 2 0 10 0"),             # copy (1xx) with colour 0
                symbol("110 10 -10 0 10 0 0 2"),
                symbol("100 01 -2 -2 2 -2", *cut),                           # 100 01 (sample: 100 00)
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

    def test_mouse_scale_results(self):
        _, (drawn,) = self.draw("sk60_moto", [("H", "TEST45", None, P, 0, 1, {}, ["XY"])])
        self.assertEqual((drawn.added, drawn.command), ((4, 5, 6), 15000))
        # the lines that the scale 0 makes 0 long are not drawn (sk61)
        _, (nothing,) = self.draw("sk60_moto", [("G", "TEST38", None, P, 0, 1, {}, [], q(20, 0))])
        self.assertEqual(nothing.added, ())

    def test_mouse_scale_refusals(self):
        doc = CadDocument.open(HERE / "sk60_moto.jww")
        before = doc.entities
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def symbol(*rows, header="0 S"):
                (folder / "JW_OPT4.DAT").write_bytes(
                    ("#G\r\n1\r\n999\r\n" + header + "\r\n" + "\r\n".join(rows) + "\r\n999\r\n").encode("cp932"))
                return LineSymbolFile.open(folder / "JW_OPT4.DAT").symbols()[0]

            line = "05 05 0 0 10 0"
            one_mouse = "only one mouse scale row"
            codes = "control codes .* in a symbol whose scale the mouse gives"
            reference = r"only the text reference points none, 左中 \(3\) and 右中 \(5\)"
            refused = [
                (symbol("765 10 5", line), one_mouse),                       # 765-768 were not checked
                (symbol("762 10 5", line, header="1 S"), one_mouse),         # instruction count 1
                (symbol("762 10 5", "762 10 5", line), one_mouse),           # two mouse scale rows
                (symbol("00 00 0 0 1 0", "762 10 5", line), one_mouse),      # the mouse row after a drawn row
                (symbol("762 10 0", line), "has a coordinate 0"),            # base y 0 (divided by it)
                (symbol("760 0 5", line), "has a coordinate 0"),             # base x 0 with 760
                (symbol("762 10 5", "00 06 0 0 10 0"), codes),               # 00 06 (no sample)
                (symbol("762 10 5", "05 00 0 0 10 0"), codes),
                (symbol("762 10 5", "06 05 0 0 10 0"), codes),
                (symbol("762 10 5", "01 01 0 0 10 0"), codes),
                (symbol("762 10 5", "05 05 0 0 10 0 3 4"), "lines with their own values"),
                (symbol("762 10 5", "05 05 0 0 0 360 0 0 -11 e 2"), codes),  # circle
                (symbol("762 10 5", "05 05 0 0 10 0 10 0 -1 a1 0 5 0 5 12632256"), "kind 'solid'"),
                (symbol("762 10 5", '05 05 0 0 10 0 10000 402 -11 "A'), reference),  # 中中 in 05 05
                (symbol("762 10 5", '05 05 0 0 10 0 10000 302 -11 "A'), reference),  # 左中 in 05 05
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 402 -11 "A'), reference),  # 中中 in 25006
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 102 -11 "A'), reference),  # 中下
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 702 -11 "A'), reference),  # 中上
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 202 -11 "A'), reference),  # 右下
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 602 -11 "A'), reference),  # 左上
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 802 -11 "A'), reference),  # 右上
                (symbol("762 10 5", '20000 00 0 0 10 0 10000 2 -11 "A'), codes),   # text input 20000 00
                (symbol("762 10 5", '25000 00 0 0 10 0 10000 2 -11 "A'), codes),   # text input 25000 00
                (symbol("760 10 10", '05 05 0 0 10 0 10000 2 -11 "A'), "checked with 762"),  # text with 760
                (symbol("760 10 10", line, '25006 06 10.5 10 20 10 10000 302 -11 "A'), "checked with 762"),
                (self.data["I"]["TEST48"], "has a coordinate 0"),             # sk79 as written: 760 10 0
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 2 -11 "A', '05 05 0 2 10 2 10000 2 -11 "B'),
                 "more than one text row"),                                  # 25006 with a 05 05 text row
                (symbol("762 10 5", '05 05 0 2 10 2 10000 2 -11 "B', '25006 06 5 0 15 0 10000 2 -11 "A'),
                 "more than one text row"),
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 2 -11 "A', '25006 06 5 0 15 0 10000 2 -11 "B'),
                 "more than one text row"),                                  # two rows without a reference
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 2 -11 "A', '25006 06 5 2 15 2 10000 302 -11 "B'),
                 "more than one text row"),                                  # none and 左中
                (symbol("762 10 5", '25006 06 5 2 15 2 10000 302 -11 "B', '25006 06 5 0 15 0 10000 2 -11 "A'),
                 "more than one text row"),                                  # 左中 and none
                (symbol("762 10 5", '25006 06 5 2 15 2 10000 302 -11 "B', '05 05 0 0 10 0 10000 2 -11 "A'),
                 "more than one text row"),                                  # 左中 and a 05 05 text row
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 302 -11 "A', '25006 06 5 2 15 2 10000 302 -11 "B',
                        '25006 06 5 4 15 4 10000 302 -11 "C'), "more than one text row"),  # three rows
                (symbol("762 10 5", '05 05 0 0 10 0 10000 2 -11 "A', '05 05 0 2 10 2 10000 2 -11 "B'),
                 "more than one text row"),                                  # two 05 05 text rows
                (symbol("760 10 0", line, '25006 06 10.5 0 20 0 10000 302 -11 "A'), "has a coordinate 0"),  # sk79
                (symbol("762 10 5", '05 05 0 0 10 10 10000 2 -11 "A'), "drawn left to right"),  # slanting text
                (symbol("762 10 5", line, "10000 2"), "next-symbol row"),
                (symbol("762 10 5", "500 5 0", line), "origin shift row after a mouse"),  # 500 after it
                (symbol("500 5 0", "500 5 0", "762 10 5", line), "more than one origin shift row"),
                (symbol("15000", "762 10 5", line), "command row in a symbol whose scale"),
                (symbol("762 10 5"), "draws nothing"),                       # nothing to draw
                (symbol("762 10 5", "08 00 0 0 0 360 0 0 -11 e 2"), "draws nothing"),
                (symbol("800 1", "760 10 10", line), "kind 'real_size'"),    # real size
            ]
            for s, why in refused:
                with self.subTest(rows=[r.raw for r in s.rows]):
                    with self.assertRaisesRegex(ValueError, why):
                        draw_line_symbol(doc, s, point=P, scale_point=q(20, 10), texts=["X"] * sum(
                            r.kind == "text" and r.code1 >= 20000 for r in s.rows))
                    self.assertIs(doc.entities, before)
            # instruction count 0 without a mouse scale: only the samples' forms (sk76)
            for s, why in ((symbol("15000"), "not readable|draws nothing"),
                           (symbol("15000", "08 00 0 0 1 0"), "draws nothing"),
                           (symbol('20000 00 0 0 1 0 10000 102 -11 "A'), "only text types 1-10, with the reference")):
                with self.subTest(rows=[r.raw for r in s.rows]):
                    with self.assertRaisesRegex(ValueError, why):
                        draw_line_symbol(doc, s, point=P, texts=["X"] * sum(r.kind == "text" for r in s.rows))
                    self.assertIs(doc.entities, before)
            # Outside the mouse scale symbols, two 500 rows are read past as before (sk51), and a text
            # input 中中 in a symbol with the instruction count 0 is drawn like 中中 text (sk21)
            for s, texts in ((symbol("500 5 0", "500 3 3", "00 00 0 0 1 0", header="1 S"), ()),
                             (symbol("500 1 1", "500 2 2", "00 00 0 0 1 0"), ()),
                             (symbol('20000 00 0 0 1 0 10000 402 -11 "A'), ("XY",))):
                with self.subTest(rows=[r.raw for r in s.rows]):
                    drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
                    drawn = draw_line_symbol(drawn_doc, s, point=P, texts=texts)
                    self.assertEqual(len(drawn.added), 1)
            # sk78's symbol with one or three texts: refused before anything is drawn
            for texts in (["XY"], ["XY", "UV", "W"]):
                with self.subTest(texts=texts), self.assertRaisesRegex(ValueError, "texts must give 2"):
                    draw_line_symbol(doc, self.data["I"]["TEST47"], point=P, texts=texts, scale_point=q(20, 10))
                self.assertIs(doc.entities, before)
            # sk79 (760 with a base point y of 0) opens; Jw_cad drew it with the y scale 1 (one sample)
            sk79 = CadDocument.open(HERE / "sk79_m760_y0.jww").entities
            moto = CadDocument.open(HERE / "sk60_moto.jww").entities
            self.assertEqual((len(sk79), [repr(e) for e in sk79[:len(moto)]]), (7, [repr(e) for e in moto]))
            added = [e.geometry for e in sk79[len(moto):] if e.entity_type == "LINE"]
            # the line 00 05 to the base point x: x scale 2 (20 long); the upright 05 05 0 0 0 2: y scale 1
            self.assertEqual([(round(g["end_x"] - g["start_x"], 4), round(g["end_y"] - g["start_y"], 4)) for g in added],
                             [(20.0, 0.0), (0.0, 2.0)])
            # two text input rows of one reference point (右中), as data B writes them: each is put by
            # the 06 rule and the 右中 of sk78, in row order
            s = symbol("762 10 5", '25006 06 7.5 5 20 5 10000 502 -11 "A', '25006 06 7.5 2 20 2 10000 502 -11 "B')
            drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
            drawn = draw_line_symbol(drawn_doc, s, point=P, texts=["XY", "UV"], scale_point=q(20, 10))
            got = [drawn_doc.entities[i] for i in drawn.added]
            self.assertEqual([e.geometry["content"] for e in got], ["XY", "UV"])
            self.assertEqual([e.attributes["pen_style"] for e in got], [6, 6])
            for e, y in zip(got, (10, 7)):  # the right end of the text at P + (17.5, y), height 2.5
                self.assertAlmostEqual(e.geometry["end_x"], q(17.5, y)[0], 4)
                self.assertAlmostEqual(e.geometry["start_y"], q(17.5, y)[1] - 1.25, 4)
            # two rows of 左中, the other pairing in data B: the left side of each at P + (22.5, y)
            s = symbol("762 10 5", '25006 06 12.5 5 20 5 10000 302 -11 "A', '25006 06 12.5 2 20 2 10000 302 -11 "B')
            drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
            drawn = draw_line_symbol(drawn_doc, s, point=P, texts=["XY", "UV"], scale_point=q(20, 10))
            got = [drawn_doc.entities[i] for i in drawn.added]
            self.assertEqual([e.attributes["pen_style"] for e in got], [4, 4])
            for e, y in zip(got, (10, 7)):
                self.assertAlmostEqual(e.geometry["start_x"], q(22.5, y)[0], 4)
                self.assertAlmostEqual(e.geometry["start_y"], q(22.5, y)[1] - 1.25, 4)
            # forms drawn as a combination of each row's checked placing, without a sample of their own
            # (compared with computed values): 右中 alone, and 右中 then 左中 (sk78's rows the other way)
            for rows, texts, sides in (
                    (('25006 06 7.5 5 20 5 10000 502 -11 "A',), ["XY"], [(6, 17.5, 10)]),
                    (('25006 06 7.5 5 20 5 10000 502 -11 "A', '25006 06 12.5 2 20 2 10000 302 -11 "B'),
                     ["XY", "UV"], [(6, 17.5, 10), (4, 22.5, 7)])):
                with self.subTest(rows=rows):
                    drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
                    drawn = draw_line_symbol(drawn_doc, symbol("762 10 5", *rows), point=P, texts=texts,
                                             scale_point=q(20, 10))
                    got = [drawn_doc.entities[i] for i in drawn.added]
                    self.assertEqual([e.geometry["content"] for e in got], texts)
                    for e, (style, x, y) in zip(got, sides):
                        self.assertEqual(e.attributes["pen_style"], style)
                        self.assertAlmostEqual(e.geometry["end_x" if style == 6 else "start_x"], q(x, y)[0], 4)
                        self.assertAlmostEqual(e.geometry["start_y"], q(x, y)[1] - 1.25, 4)
            text = symbol("762 10 5", '05 05 0 0 10 0 10000 2 -11 "A')
            # a negative scale with text was not checked; scale_point is needed, and only for these symbols
            for kwargs in (dict(scale_point=q(0, -5)), dict(scale_point=None), dict(scale_point=q(20, 10), scale=2),
                           dict(scale_point=q(20, 10), scale=(2, 2)),
                           dict(scale_point=(math.inf, 0)), dict(scale_point=(1, 2, 3))):
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                    draw_line_symbol(doc, text, point=P, **kwargs)
            with self.assertRaises(ValueError):
                draw_line_symbol(doc, symbol("00 00 0 0 1 0"), point=P, scale_point=q(20, 10))
            self.assertIs(doc.entities, before)

    def test_scale_is_horizontal_and_vertical(self):
        # scale is (horizontal, vertical) as Jw_cad's scale box "x,y"; one number is the same for both
        for scale in ((2, 2), [2.0, 2.0], 2, Fraction(2), (Fraction(2), 2.0)):
            with self.subTest(scale=scale):
                doc, _ = self.draw("sk00_moto", [("A", "TEST1", 0, (-9.762506, 11.111111), 0, scale)])
                same(self, doc.entities, CadDocument.open(HERE / "sk04_bairitsu2.jww").entities, "sk04")
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        before = doc.entities
        with self.assertRaisesRegex(ValueError, "縦横別の倍率は、見本で確かめていない"):
            draw_line_symbol(doc, self.data["A"]["TEST1"], point=(-9.586, 11.1111), line_index=0, scale=(2, 1))
        for scale in ((1, 1, 1), (1,), (0, 0), (-1, -1), (math.nan, 1), (math.inf, math.inf), True, "2",
                      range(2), ("1", "1"), (True, True), None):
            with self.subTest(scale=scale), self.assertRaises(ValueError):
                draw_line_symbol(doc, self.data["A"]["TEST1"], point=(-9.586, 11.1111), line_index=0, scale=scale)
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

    def test_more_stage2_refusals(self):
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        before = doc.entities
        d = self.data["D"]
        cases = [
            dict(symbol=d["TEST33"], point=(0, 0), angle=30),                   # instruction count 0 turned
            dict(symbol=d["TEST32"], point=(0, 0), angle=30),                   # arc placed with an angle
            dict(symbol=d["TEST32"], point=(0, 0), scale=2),                    # arc with a scale
            dict(symbol=d["TEST34"], point=(0, 0), texts=iter(["A"])),          # texts given once only
            dict(symbol=d["TEST21"], point=(0, 0)),                             # no texts
            dict(symbol=d["TEST21"], point=(0, 0), texts=["A", "B"]),           # too many texts
            dict(symbol=d["TEST21"], point=(0, 0), texts=[""]),
            dict(symbol=d["TEST21"], point=(0, 0), texts=["A\nB"]),
            dict(symbol=d["TEST21"], point=(0, 0), texts=['A"B']),
            dict(symbol=d["TEST21"], point=(0, 0), texts=["$A"]),
            dict(symbol=d["TEST34"], point=(0, 0), texts=["A"]),                # texts without input rows
        ]
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                draw_line_symbol(doc, **kwargs)
            self.assertIs(doc.entities, before)
        for texts in ("ABC", [1]):
            with self.subTest(texts=texts), self.assertRaises(TypeError):
                draw_line_symbol(doc, d["TEST21"], point=(0, 0), texts=texts)
        # the symbol with the decimal instruction count is not read (sk52 drew it like a placed symbol,
        # but only for 1.5); the symbols after it are read (sk53)
        self.assertEqual([s.readable for s in LineSymbolFile.open(HERE / "JW_OPT4D.DAT").symbols()[-3:]],
                         [False, True, True])
        with self.assertRaises(ValueError):
            draw_line_symbol(doc, self.data["E"]["TEST25"], point=(0, 0))
        self.assertIs(doc.entities, before)

    def test_stage2_results(self):
        _, (typed,) = self.draw("sk00_moto", [("D", "TEST21", None, (0, 0), 0, 1, {}, ["ABC"])])
        self.assertEqual((typed.added, typed.removed, typed.next_symbol), ((1, 2), None, None))
        _, (left,) = self.draw("sk00_moto", [("D", "TEST28", 0, (-9.8089, 11.1111), 0, 1)])
        self.assertEqual((left.added, left.removed, left.command), (tuple(range(5)), 0, None))
        _, (command,) = self.draw("sk00_moto", [("F", "TEST37", None, (0, 0), 0, 1)])
        self.assertEqual((command.added, command.next_symbol, command.command), ((1, 2), None, 15000))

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
