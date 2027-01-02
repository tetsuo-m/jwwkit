"""Drawing line symbols (Issue #98 stage 3b), compared with drawings the owner made in Jw_cad.

Every sample in tests/fixtures/line_symbol was drawn by the owner in Jw_cad from the
symbol data JW_OPT4.DAT / JW_OPT4B.DAT beside it.  The *_moto drawings are the
drawings before the symbol was placed; the others are what Jw_cad saved.

The samples in s7b (Issue #104 stage 7) were made in Jw_cad 10.03.6 by the sample maker, from the
synthetic drawing b.jww and the synthetic symbol data s7b/JW_OPT4D.DAT beside them: b.jww is the
drawing before, q01-q11 are what Jw_cad saved.  The samples in s8a (Issue #104 stage 8) were made the same
way from s8a/b.jww and s8a/JW_OPT4D.DAT: q01-q12."""
import math
import re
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


C = (-9.8089, 10.9236)  # where the owner clicked TEST49 and TEST4 near the line of sk00_moto (sk82-sk85, sk94, sk96)
Q80 = (-15.0156, 26.9486)  # the point on the 30 degree line of sk02_moto (sk18, sk80, sk95)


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
    # 右中 (5); two text input rows are asked for in row order (XY, then UV).
    ("sk77_m762_kijun3", "sk60_moto", [("I", "TEST46", None, P, 0, 1, {}, ["XY"], q(20, 10))]),
    ("sk78_m762_moji2", "sk60_moto", [("I", "TEST47", None, P, 0, 1, {}, ["XY", "UV"], q(20, 10))]),
    # Issue #104 stage 6 (JW_OPT4I.DAT, JW_OPT4J.DAT).  760 with a base point y of 0: the y scale is 1
    # wherever the scale point is (sk79, sk87, sk88); 760 text (sk93); 右中 alone and twice (sk89,
    # sk90); three rows of 左中, asked for in row order (sk91); 左中 with the scale 1 (sk92).
    ("sk79_m760_y0", "sk60_moto", [("I", "TEST48", None, P, 0, 1, {}, ["XY"], q(20, 10))]),
    ("sk87_m760_y0_5", "sk86_moto", [("I", "TEST48", None, P, 0, 1, {}, ["XY"], q(20, 5))]),
    ("sk88_m760_y0_m5", "sk86_moto", [("I", "TEST48", None, P, 0, 1, {}, ["XY"], q(20, -5))]),
    ("sk89_m762_migi1", "sk60_moto", [("J", "TEST50", None, P, 0, 1, {}, ["XY"], q(20, 10))]),
    ("sk90_m762_migi2", "sk60_moto", [("J", "TEST51", None, P, 0, 1, {}, ["XY", "UV"], q(20, 10))]),
    ("sk91_m762_hidari3", "sk60_moto", [("J", "TEST52", None, P, 0, 1, {}, ["XY", "UV", "ST"], q(20, 10))]),
    ("sk92_m762_kijun3_x1", "sk60_moto", [("I", "TEST46", None, P, 0, 1, {}, ["XY"], q(-10, 5))]),
    ("sk93_m760_moji", "sk60_moto", [("J", "TEST53", None, P, 0, 1, {}, ["XY"], q(20, 10))]),
    # Different horizontal and vertical scales (Jw_cad's scale box "x,y"): stretched along the
    # symbol's axes, then turned; circles become ellipses; on a pointed line the cut widens by the
    # horizontal scale.  -1,1 and 1,-1 mirror the symbol.  (sk83, text with 2,1, stays refused.)
    ("sk80_bai21_naname", "sk02_moto", [("A", "TEST1", 0, Q80, 0, (2, 1))]),
    ("sk81_bai12_sen", "sk00_moto", [("A", "TEST1", 0, (-9.8089, 11.1111), 0, (1, 2))]),
    ("sk82_bai21_en", "sk00_moto", [("I", "TEST49", None, C, 0, (2, 1))]),
    ("sk84_baim11_en", "sk00_moto", [("I", "TEST49", None, C, 0, (-1, 1))]),
    ("sk85_bai21_en30", "sk00_moto", [("I", "TEST49", None, C, 30, (2, 1))]),
    ("sk94_bai1m1_en", "sk00_moto", [("I", "TEST49", None, C, 0, (1, -1))]),
    ("sk95_bai21_sen_en", "sk02_moto", [("B", "TEST8", 0, Q80, 0, (2, 1))]),
    ("sk96_bai12_en", "sk00_moto", [("I", "TEST49", None, C, 0, (1, 2))]),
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
        self.data = {letter: symbols(letter) for letter in "ABCDEFGHIJ"}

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

    def test_pointed_arcs(self):
        root = HERE / "s7b"
        symbols_by_name = {s.name: s for s in LineSymbolFile.open(root / "JW_OPT4D.DAT").symbols()}
        cases = [(60, 0), (60, 2), (60, 4), (60, 6), (60, 0), (60, 2),
                 (61, 0), (61, 2), (62, 2), (63, 2), (60, 0)]
        for n, (number, index) in enumerate(cases, 1):
            name = f"q{n:02}.jww"
            with self.subTest(name):
                doc = CadDocument.open(root / "b.jww")
                point = doc.line_points(index + 1, units="paper")[0]
                draw_line_symbol(doc, symbols_by_name[f"TEST{number}"], point=point, line_index=index,
                                 scale=(-1, 1) if n in (5, 6) else 1, from_end=n == 11)
                want = CadDocument.open(root / name).entities
                same(self, doc.entities, want, name)
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / name
                    doc.save(path)
                    same(self, CadDocument.open(path).entities, want, name)

    def test_unverified_pointed_arcs(self):
        from dataclasses import replace
        root = HERE / "s7b"
        symbol = next(iter(LineSymbolFile.open(root / "JW_OPT4D.DAT").symbols()))
        arc = symbol.rows[-1]
        doc = CadDocument.open(root / "b.jww")
        before = doc.entities
        index = len(before)
        doc.add_line((0, 0), (100, 100), units="paper")
        with self.assertRaisesRegex(ValueError, re.escape("unverified pointed arc, direction or scale")):
            draw_line_symbol(doc, symbol, line_index=index, point=(50, 50))
        doc.delete_entity(index)
        for index, options in [(0, dict(scale=(2, 1))), (0, dict(scale=(1, -1))),
                               (2, dict(from_end=True)), (4, dict(scale=(-1, 1)))]:
            with self.assertRaises(ValueError):
                draw_line_symbol(doc, symbol, point=doc.line_points(index + 1, units="paper")[0],
                                 line_index=index, **options)
            self.assertEqual(doc.entities, before)
        for row in (replace(arc, code1=101), replace(arc, fields=arc.fields[:2] + ("300", "20") + arc.fields[4:])):
            with self.assertRaises(ValueError):
                draw_line_symbol(doc, replace(symbol, rows=symbol.rows[:-1] + (row,)),
                                 point=(50, 0), line_index=0)
            self.assertEqual(doc.entities, before)

    def test_pointed_arc_lines_by_hand(self):
        # The five 01 01 lines are not limited to the sample values: a line that is not symmetric is
        # turned and mirrored by the checked calculation; here it is compared with values worked out by hand.
        from dataclasses import replace
        root = HERE / "s7b"
        test60 = next(iter(LineSymbolFile.open(root / "JW_OPT4D.DAT").symbols()))
        rows = list(test60.rows)
        rows[2] = replace(rows[2], fields=("1", "2", "3", "5"))
        symbol = replace(test60, rows=tuple(rows))
        for index, options, want in [
                (0, {}, ((51, 2), (53, 5))),                    # 0 degrees
                (0, dict(scale=(-1, 1)), ((49, 2), (47, 5))),    # mirrored left to right
                (0, dict(from_end=True), ((49, -2), (47, -5))),  # turned by 180 degrees
                (4, {}, ((-2, 1), (-5, 3))),                     # 90 degrees: (x, y) -> (-y, x)
                (6, {}, ((-1, -2), (-3, -5)))]:                  # 180 degrees
            with self.subTest(index=index, options=options):
                doc = CadDocument.open(root / "b.jww")
                ox, oy = doc.line_points(index + 1, units="paper")[0]
                result = draw_line_symbol(doc, symbol, point=(ox, oy), line_index=index, **options)
                (x1, y1), (x2, y2) = doc.line_points(result.added[2], units="paper")
                if index == 0:
                    ox = oy = 0
                (a, b), (c, d) = want
                for got, value in zip((x1, y1, x2, y2), (ox + a, oy + b, ox + c, oy + d)):
                    self.assertAlmostEqual(got, value, 9)

    def test_pointed_arc_other_refusals_and_result(self):
        root = HERE / "s7b"
        symbols = {s.name: s for s in LineSymbolFile.open(root / "JW_OPT4D.DAT").symbols()}
        doc = CadDocument.open(root / "b.jww")
        before = doc.entities
        with self.assertRaisesRegex(TypeError, "from_end must be a bool"):
            draw_line_symbol(doc, symbols["TEST60"], point=(50, 0), line_index=0, from_end=1)
        with self.assertRaisesRegex(ValueError, re.escape("from_end requires a pointed line")):
            draw_line_symbol(doc, symbols["TEST60"], point=(50, 0), from_end=True)
        with self.assertRaisesRegex(ValueError, re.escape("only the scale (-1, 1) of a verified pointed arc")):
            draw_line_symbol(doc, symbols["TEST60"], point=(50, 0), line_index=0, scale=(1, -1))
        # mirrored, the cut lies 3 mm before the point: 2 mm from the start it does not fit
        with self.assertRaisesRegex(ValueError, re.escape("the symbol does not fit on the pointed line")):
            draw_line_symbol(doc, symbols["TEST60"], point=(2, 0), line_index=0, scale=(-1, 1))
        self.assertEqual(doc.entities, before)  # the refusals above left the drawing as it was
        draw_line_symbol(doc, symbols["TEST60"], point=(4, 0), line_index=0)  # 4 mm fits unmirrored
        for options in ({}, dict(scale=(-1, 1)), dict(from_end=True)):
            with self.subTest(options=options):
                doc = CadDocument.open(root / "b.jww")
                result = draw_line_symbol(doc, symbols["TEST60"], point=(50, 0), line_index=0, **options)
                self.assertEqual((result.added, result.removed, result.next_symbol, result.command),
                                 (tuple(range(7, 15)), 0, None, None))
                self.assertEqual(len(doc.entities), 15)

    def test_pointed_arc_refusals_name_the_reason(self):
        # The new refusals of #104 stage 7 are reached for the reason they give, and leave the drawing as it was.
        from dataclasses import replace
        root = HERE / "s7b"
        symbols = {s.name: s for s in LineSymbolFile.open(root / "JW_OPT4D.DAT").symbols()}
        test60 = symbols["TEST60"]
        lines, arc = test60.rows[:-1], test60.rows[-1]
        direction = "unverified pointed arc, direction or scale"
        cut = "unverified pointed arc and cut rows"
        no_arc = "from_end or a negative scale requires a verified pointed arc"
        cases = [  # (symbol, b.jww line: 0 = 0, 2 = 30, 4 = 90, 6 = 180 degrees, options, reason)
            (symbols["TEST61"], 4, {}, direction),
            (test60, 6, dict(scale=(-1, 1)), direction),
            (test60, 0, dict(scale=(-1, 1), from_end=True), direction),
            (test60, 2, dict(from_end=True), direction),
            (symbols["TEST62"], 0, {}, direction),
            (test60, 0, dict(scale=2), "pointed arcs require 01 01 and scale"),
            (symbols["TEST63"], 0, dict(scale=(-1, 1)), no_arc),
            (symbols["TEST63"], 0, dict(from_end=True), no_arc),
            (symbols["TEST63"], 6, {}, "only pointed lines of 0 up to 90 degrees"),
            (replace(test60, rows=lines[:-1] + (arc,)), 0, {}, cut),
            (replace(test60, rows=(replace(lines[0], fields=("-10", "0", "1", "0")),) + lines[1:] + (arc,)), 0, {},
             cut),
            (replace(test60, rows=lines + (replace(arc, fields=arc.fields[:8] + ("2",)),)), 0, {},
             "inherited writing values and radius 3"),
            (replace(test60, rows=lines + (replace(arc, fields=arc.fields[:4] + ("1", "1") + arc.fields[6:]),)), 0,
             {}, "inherited writing values and radius 3"),
        ]
        for n, (symbol, index, options, reason) in enumerate(cases):
            with self.subTest(n=n, reason=reason):
                doc = CadDocument.open(root / "b.jww")
                before = doc.entities
                with self.assertRaisesRegex(ValueError, re.escape(reason)):
                    draw_line_symbol(doc, symbol, point=doc.line_points(index + 1, units="paper")[0],
                                     line_index=index, **options)
                self.assertEqual(doc.entities, before)
        text = (root / "JW_OPT4D.DAT").read_bytes().decode("ascii").replace(
            "1 1 0 0 0 270 0 0 -11 e 3\r\n999\r\n1 TEST61", "1 1 0 0 0 270 0 0 -11 e 3\r\n10000 2\r\n999\r\n1 TEST61", 1)
        self.assertIn("10000 2", text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "JW_OPT4D.DAT"
            path.write_bytes(text.encode("ascii"))
            symbol = next(iter(LineSymbolFile.open(path).symbols()))
        doc = CadDocument.open(root / "b.jww")
        before = doc.entities
        with self.assertRaisesRegex(ValueError, "a next-symbol row with a pointed arc"):
            draw_line_symbol(doc, symbol, point=doc.line_points(1, units="paper")[0], line_index=0)
        self.assertEqual(doc.entities, before)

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
                symbol("01 01 0 0 0 360 0 0 -11 e 2", header="0 S"),        # instruction count 0, circle 01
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
            # mirrored arcs: the samples mirrored 0 to 90 degrees (sk84, sk94); within 0 to 180 is taken
            # with -1, 1 (compared with computed values), within 0 to 90 only with 1, -1
            for rows, scale, ok in ((("00 00 0 0 90 270 0 0 -11 e 2",), (-1, 1), False),
                                    (("00 00 0 0 180 360 0 0 -11 e 2",), (1, -1), False),
                                    (("00 00 0 0 30 180 0 0 -11 e 2",), (1, -1), False),
                                    (("00 00 0 0 0 91 0 0 -11 e 2",), (1, -1), False),
                                    (("00 00 0 0 30 180 0 0 -11 e 2",), (-1, 1), True)):
                with self.subTest(rows=rows, scale=scale):
                    if ok:
                        drawn_doc = CadDocument.open(HERE / "sk00_moto.jww")
                        drawn = draw_line_symbol(drawn_doc, symbol(*rows), point=(0, 0), scale=scale)
                        arc = drawn_doc.entities[drawn.added[0]].geometry  # 30-180 mirrored: 0-150
                        self.assertAlmostEqual(arc["start_angle"], 0.0, 9)
                        self.assertAlmostEqual(arc["arc_angle"], math.radians(150), 9)
                    else:
                        with self.assertRaisesRegex(ValueError, "within 0 to 180 degrees with the scale -1, 1"):
                            draw_line_symbol(doc, symbol(*rows), point=(0, 0), scale=scale)
                        self.assertIs(doc.entities, before)
            on_line = [
                symbol("00 00 0 0 1 0", *cut),                               # 00 row with a pointed line
                symbol('00 00 0 0 1 0 10000 2 -11 "A', *cut),                # text 00 00 with a pointed line
                symbol("01 01 0 0 0 360 0 0 -11 e -3 0.5", *cut),            # ellipse with a pointed line
                symbol("00 00 0 0 0 360 0 0 -11 e 3", *cut, header="2 S"),   # circle 00 00, instruction count 2
                symbol("01 00 0 0 0 180 0 0 -11 e 3", *cut),                 # an arc 01 00 (circles: 104-s8b)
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
                symbol('01 01 0 0 1 0 10000 302 -11 "A', *cut),              # 左中 and 右中: text input rows
                symbol('01 01 0 0 1 0 10000 502 -11 "A', *cut),              # 25006 06 of 760 / 762 only
                symbol('25006 06 0 0 1 0 10000 302 -11 "A', *cut),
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
                (symbol("762 10 0", line, '25006 06 10.5 0 20 0 10000 302 -11 "A'), "has a coordinate 0"),  # 762 y 0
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
                        '25006 06 5 4 15 4 10000 502 -11 "C'), "more than one text row"),  # three rows, mixed
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 502 -11 "A', '25006 06 5 2 15 2 10000 302 -11 "B',
                        '25006 06 5 4 15 4 10000 302 -11 "C', '25006 06 5 6 15 6 10000 302 -11 "D'),
                 "more than one text row"),                                  # four rows, mixed
                (symbol("762 10 5", '25006 06 5 0 15 0 10000 502 -11 "A', '25006 06 5 2 15 2 10000 502 -11 "B',
                        '25006 06 5 4 15 4 10000 302 -11 "C'), "three or more of one of them"),  # 右中 twice, then 左中
                (symbol("762 10 5", '05 05 0 0 10 0 10000 2 -11 "A', '05 05 0 2 10 2 10000 2 -11 "B'),
                 "more than one text row"),                                  # two 05 05 text rows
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
                           (symbol('20000 00 0 0 1 0 10000 202 -11 "A'), "only text types 1-10, with the reference")):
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
            # sk79 (760 with a base point y of 0): the base drawing kept, then the symbol with the y scale 1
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
            # three rows or more of one reference point: in row order, each by the 06 rule (sk91); four
            # rows, as data B has five, are drawn as a combination of those checked rows
            s = symbol("762 10 5", *('25006 06 12.5 %d 20 %d 10000 302 -11 "%s' % (y, y, c)
                                     for y, c in ((5, "A"), (2, "B"), (-1, "C"), (-4, "D"))))
            drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
            drawn = draw_line_symbol(drawn_doc, s, point=P, texts=["XY", "UV", "ST", "PQ"], scale_point=q(20, 10))
            got = [drawn_doc.entities[i] for i in drawn.added]
            self.assertEqual([e.geometry["content"] for e in got], ["XY", "UV", "ST", "PQ"])
            for e, y in zip(got, (10, 7, 4, 1)):
                self.assertEqual(e.attributes["pen_style"], 4)
                self.assertAlmostEqual(e.geometry["start_x"], q(22.5, y)[0], 4)
                self.assertAlmostEqual(e.geometry["start_y"], q(22.5, y)[1] - 1.25, 4)
            # the same with 右中 (104-s8d r03: three 右中 rows); each row's right side at Q + its offset
            s = symbol("762 10 5", *('25006 06 7.5 %d 20 %d 10000 502 -11 "%s' % (y, y, c)
                                     for y, c in ((5, "A"), (2, "B"), (-1, "C"), (-4, "D"))))
            drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
            drawn = draw_line_symbol(drawn_doc, s, point=P, texts=["XY", "UV", "ST", "PQ"], scale_point=q(20, 10))
            got = [drawn_doc.entities[i] for i in drawn.added]
            self.assertEqual([e.geometry["content"] for e in got], ["XY", "UV", "ST", "PQ"])
            for e, y in zip(got, (10, 7, 4, 1)):
                self.assertEqual(e.attributes["pen_style"], 6)
                self.assertAlmostEqual(e.geometry["end_x"], q(17.5, y)[0], 4)
                self.assertAlmostEqual(e.geometry["start_y"], q(17.5, y)[1] - 1.25, 4)
            # 左中 with the scale 1 (sk92, the scale point P + (-10, 5): 762 takes the y scale for x too),
            # compared with computed values: the line to P + (10, 5), the left side of the text at P + (12.5, 5)
            drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
            drawn = draw_line_symbol(drawn_doc, self.data["I"]["TEST46"], point=P, texts=["XY"], scale_point=q(-10, 5))
            first, _, text_e = [drawn_doc.entities[i] for i in drawn.added]
            self.assertAlmostEqual(first.geometry["end_x"], q(10, 5)[0], 9)
            self.assertAlmostEqual(first.geometry["end_y"], q(10, 5)[1], 9)
            self.assertAlmostEqual(text_e.geometry["start_x"], q(12.5, 5)[0], 9)
            self.assertAlmostEqual(text_e.geometry["start_y"], q(12.5, 5)[1] - 1.25, 9)
            # 760 with a base point y of 0: the y scale is 1 wherever the scale point is (sk79, sk87, sk88)
            for dy in (10, 5, -5, -30):
                drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
                drawn = draw_line_symbol(drawn_doc, self.data["I"]["TEST48"], point=P, texts=["XY"],
                                         scale_point=q(20, dy))
                upright = drawn_doc.entities[drawn.added[1]].geometry
                self.assertAlmostEqual(upright["end_y"] - upright["start_y"], 2.0, 9)
            # 760 text with a y scale off 1 by the last digits of the coordinates (0.9999999999999997 here)
            # is drawn as with the y scale 1: the same values as the scale point P + (20, 10) gives
            want_doc = CadDocument.open(HERE / "sk60_moto.jww")
            want = draw_line_symbol(want_doc, self.data["J"]["TEST53"], point=P, texts=["XY"], scale_point=q(20, 10))
            near = (q(20, 10)[0], 20.92356687898089)
            self.assertNotEqual((near[1] - P[1]) / 10, 1.0)
            got_doc = CadDocument.open(HERE / "sk60_moto.jww")
            got = draw_line_symbol(got_doc, self.data["J"]["TEST53"], point=P, texts=["XY"], scale_point=near)
            self.assertEqual([repr(got_doc.entities[i]) for i in got.added],
                             [repr(want_doc.entities[i]) for i in want.added])
            text = symbol("762 10 5", '05 05 0 0 10 0 10000 2 -11 "A')
            # 760 text: no scale 0; a y scale other than 1 was checked with one 左中 (104-s8d r04) or 右中
            # (104-s8e u10) row on the base point's y only
            for at in (q(0, 10), q(20, 0)):
                with self.subTest(at=at), self.assertRaisesRegex(ValueError, "760 with positive scales"):
                    draw_line_symbol(doc, self.data["J"]["TEST53"], point=P, texts=["X"], scale_point=at)
                self.assertIs(doc.entities, before)
            off_base = symbol("760 10 10", line, '25006 06 10.5 12 20 12 10000 302 -11 "A')
            right = symbol("760 10 10", line, '25006 06 10.5 10 20 10 10000 502 -11 "A')
            below = symbol("760 3 6", '25006 06 5.5 3 20 3 10000 302 -11 "A')  # the commander's case, offset -3
            for s, at in ((off_base, q(20, 20)), (off_base, q(20, 5)), (off_base, q(20, -10)), (below, q(6, 12))):
                with self.subTest(rows=[r.raw for r in s.rows], at=at), \
                        self.assertRaisesRegex(ValueError, "y scale other than 1 was checked"):
                    draw_line_symbol(doc, s, point=P, texts=["X"], scale_point=at)
                self.assertIs(doc.entities, before)
            # negative scales, compared with computed values: 左中 and 右中 keep their side and the offset from
            # the base point (104-s8e u07-u10).  These have no sample of their own: 760 with 左中 and a negative
            # x scale, with 右中 and the y scale 2, and with a negative y scale
            for s, at, style, x, y in ((self.data["I"]["TEST48"], q(-20, 5), 4, -19.5, 0),
                                       (right, q(20, 20), 6, 20.5, 20), (right, q(-20, 10), 6, -19.5, 10),
                                       (self.data["J"]["TEST53"], q(20, -10), 4, 22.5, -10),
                                       (right, q(-20, -20), 6, -19.5, -20)):
                with self.subTest(rows=[r.raw for r in s.rows], at=at):
                    drawn_doc = CadDocument.open(HERE / "sk60_moto.jww")
                    drawn = draw_line_symbol(drawn_doc, s, point=P, texts=["XY"], scale_point=at)
                    e = drawn_doc.entities[drawn.added[-1]]
                    self.assertEqual((e.attributes["pen_style"], e.geometry.get("angle", 0)), (style, 0))
                    self.assertAlmostEqual(e.geometry["end_x" if style == 6 else "start_x"], q(x, y)[0], 4)
                    self.assertAlmostEqual(e.geometry["start_y"], q(x, y)[1] - 1.25, 4)
            # text rows 05 05 with a negative mouse scale were not checked, with 762 or 760
            for s, at in ((text, q(0, -5)), (symbol("760 10 10", line, '05 05 0 0 10 0 10000 2 -11 "A'), q(-20, 10))):
                with self.subTest(rows=[r.raw for r in s.rows]), self.assertRaisesRegex(ValueError, "scales of 0 or more"):
                    draw_line_symbol(doc, s, point=P, texts=["X"], scale_point=at)
                self.assertIs(doc.entities, before)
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
        # different scales and the mirrored ones are compared with Jw_cad in SAMPLES (sk80-sk82, sk84,
        # sk85, sk94-sk96); the forms the samples did not show are refused
        tsymbol, circles = self.data["A"]["TEST1"], self.data["I"]["TEST49"]
        for kwargs, why in (
                (dict(symbol=tsymbol, point=(-9.586, 11.1111), line_index=0, scale=(-1, 1)), "negative scale"),
                (dict(symbol=circles, point=C, angle=30, scale=(1, -1)), "negative scale"),
                (dict(symbol=self.data["B"]["TEST4"], point=C, scale=(2, 1)), "text with a scale"),  # sk83
                (dict(symbol=self.data["C"]["TEST13"], point=C, scale=(2, 1)), "ellipse rows"),     # sk25's
                (dict(symbol=self.data["C"]["TEST13"], point=C, scale=(-1, 1)), "ellipse rows"),
                (dict(symbol=self.data["D"]["TEST29"], point=(-15.015569, 26.948614), line_index=0,
                      scale=(2, 1)), "rows 100 00"),                                             # sk45's
                (dict(symbol=self.data["D"]["TEST32"], point=C, scale=(2, 2)), "only arcs"),       # one scale
                (dict(symbol=self.data["D"]["TEST32"], point=C, angle=30, scale=(1, 1)), "only arcs"),
                (dict(symbol=self.data["D"]["TEST32"], point=C, scale=(2, 2.000001)), "only arcs"),  # almost one
                (dict(symbol=self.data["D"]["TEST32"], point=C, angle=30, scale=(1, 1.000001)), "only arcs"),
                (dict(symbol=circles, point=C, scale=(-2, 1)), "negative scales"),
                (dict(symbol=circles, point=C, scale=(-1, -1)), "negative scales"),
                (dict(symbol=self.data["H"]["TEST45"], point=C, scale=(2, 1), texts=["XY"]),
                 "instruction count 1")):                                                      # sk76's
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, why):
                draw_line_symbol(doc, **kwargs)
            self.assertIs(doc.entities, before)
        # sk83 (TEST4 with text, 2,1), kept refused: Jw_cad moved the text's start by the scales and kept
        # the text type's size; the record of the base drawing, the line and the text
        sk83 = CadDocument.open(HERE / "sk83_bai21_moji.jww").entities
        self.assertEqual([e.entity_type for e in sk83], ["LINE", "LINE", "TEXT"])
        line, text = sk83[1].geometry, sk83[2].geometry
        self.assertEqual([round(v, 4) for v in (line["start_x"] - C[0], line["end_x"] - C[0], line["start_y"] - C[1])],
                         [-6.0, 6.0, 0.0])                                  # 00 00 -3 0 3 0, twice as wide
        self.assertEqual([round(v, 4) for v in (text["start_x"] - C[0], text["start_y"] - C[1])], [-2.0, 1.0])
        self.assertEqual((text["size_x"], text["size_y"]), (1.5, 1.5))      # text type 2, as at the scale 1
        for scale in ((1, 1, 1), (1,), (0, 0), (0, 1), (-1, -1), (-2, 1), (2, -2), (1, -2), (-1, 2),
                      (math.nan, 1), (math.inf, math.inf), True, "2", range(2), ("1", "1"), (True, True), None):
            with self.subTest(scale=scale), self.assertRaises(ValueError):
                draw_line_symbol(doc, self.data["A"]["TEST1"], point=(-9.586, 11.1111), line_index=0, scale=scale)
        self.assertIs(doc.entities, before)

    def test_one_scale_keeps_the_earlier_values(self):
        # one scale for both: the sums of the versions before stage 6, the same to the last digit,
        # on a slanting pointed line and for a symbol placed with an angle
        for scale in (1, 3, 1.5):
            with self.subTest(scale=scale):
                doc = CadDocument.open(HERE / "sk02_moto.jww")
                (sx, sy), (ex, ey) = doc.line_points(0, units="paper")
                dx, dy = ex - sx, ey - sy
                length = math.hypot(dx, dy)
                theta, ux, uy = math.atan2(dy, dx), dx / length, dy / length
                point = (-14.642912, 27.163767)
                t = (point[0] - sx) * ux + (point[1] - sy) * uy
                origin = (sx + t * ux, sy + t * uy)
                drawn = draw_line_symbol(doc, self.data["A"]["TEST1"], point=point, line_index=0, scale=scale)
                cos, sin = math.cos(theta), math.sin(theta)
                old = lambda x, y: (origin[0] + scale * (x * cos - y * sin), origin[1] + scale * (x * sin + y * cos))
                squares = [doc.entities[i].geometry for i in drawn.added][-4:]  # the 01 01 rows
                for g, (a, b) in zip(squares, (((-2, -2), (2, -2)), ((2, -2), (2, 2)), ((2, 2), (-2, 2)),
                                               ((-2, 2), (-2, -2)))):
                    self.assertEqual(((g["start_x"], g["start_y"]), (g["end_x"], g["end_y"])), (old(*a), old(*b)))
        with tempfile.TemporaryDirectory() as tmp:
            dat = Path(tmp) / "JW_OPT4.DAT"
            dat.write_bytes(b"#G\r\n1\r\n999\r\n1 S\r\n00 00 1.3 2.7 3.1 -4.9\r\n"
                            b"00 00 0.7 0.3 0 360 0 0 -11 e 1.9\r\n999\r\n")
            symbol = LineSymbolFile.open(dat).symbols()[0]
            for scale, angle in ((1, 30), (3, 17), (1.5, 30)):
                with self.subTest(scale=scale, angle=angle):
                    doc = CadDocument.open(HERE / "sk00_moto.jww")
                    drawn = draw_line_symbol(doc, symbol, point=C, angle=angle, scale=scale)
                    line, circle = (doc.entities[i].geometry for i in drawn.added)
                    r = math.radians(angle)
                    cos, sin = math.cos(r), math.sin(r)
                    old = lambda x, y: (C[0] + scale * (x * cos - y * sin), C[1] + scale * (x * sin + y * cos))
                    self.assertEqual(((line["start_x"], line["start_y"]), (line["end_x"], line["end_y"])),
                                     (old(1.3, 2.7), old(3.1, -4.9)))
                    self.assertEqual((circle["center_x"], circle["center_y"]), old(0.7, 0.3))

    def test_add_curve_is_built_as_add_circle_and_add_arc(self):
        from jwwkit.line_symbol import _add_curve
        for full, start, span in ((True, 0.0, 2 * math.pi), (False, 0.5, 1.2)):
            with self.subTest(full=full):
                mine, theirs = CadDocument.open(HERE / "sk00_moto.jww"), CadDocument.open(HERE / "sk00_moto.jww")
                _add_curve(mine, (1.5, -2.25), 3.0, start, span, full, 1.0, 0.0, dict(WRITE))
                attrs = dict(WRITE)
                layer_group = attrs.pop("layer_group")
                if full:
                    theirs.add_circle((1.5, -2.25), 3.0, layer_group=layer_group, **attrs)
                else:
                    theirs.add_arc((1.5, -2.25), 3.0, start, span, layer_group=layer_group, **attrs)
                self.assertEqual(repr(mine.entities[-1]), repr(theirs.entities[-1]))
                self.assertEqual(mine.entities[-1].entity_type, "CIRCLE" if full else "ARC")
        # the flatness is checked as add_circle checks it: a finite positive number
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        before = doc.entities
        for flatness in (0.0, -1.0, math.inf, math.nan, "1"):
            with self.subTest(flatness=flatness), self.assertRaisesRegex(ValueError, "扁平率"):
                _add_curve(doc, (0, 0), 1.0, 0.0, 1.0, False, flatness, 0.0, dict(WRITE))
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

    S8A = [  # (sample, symbol, line_index, point, writing colour, from_end); points from b.jww's marks
        ("q01", "TEST80", 0, (50, 0), 2, False),   # 00 00 circle and text on a 0 degree line
        ("q02", "TEST80", 5, "mid5", 2, False),    # ... on a 30 degree line: not turned
        ("q03", "TEST81", 5, "mid5", 2, False),    # offset 00 00 circle and text, a turned 01 01 line
        ("q04", "TEST82", 0, (50, 0), 2, False),   # triangle solid a1 without a colour value
        ("q05", "TEST82", 5, "mid5", 6, False),    # ... turned, writing colour 6
        ("q06", "TEST83", None, (200, -60), 2, False),  # quadrilateral, instruction count 0
        ("q07", "TEST83", None, (200, -60), 6, False),
        ("q08", "TEST84", 0, "end2", 6, False),    # instruction count 2: position above the line
        ("q09", "TEST84", 0, "end3", 6, False),    # ... below: the same
        ("q10", "TEST84", 0, "end4", 6, False),    # ... at 30 degrees: its foot on the line
        ("q11", "TEST84", 5, "end7", 6, False),    # ... on the 30 degree line
        ("q12", "TEST84", 0, "end2", 6, True),     # ... pointed near the end: turned round
    ]

    def test_stage8_samples(self):
        root = HERE / "s8a"
        symbols_by_name = {s.name: s for s in LineSymbolFile.open(root / "JW_OPT4D.DAT").symbols()}
        for name, number, index, point, color, from_end in self.S8A:
            with self.subTest(name):
                doc = CadDocument.open(root / "b.jww")
                if point == "mid5":
                    a, b = doc.line_points(5, units="paper")
                    point = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                elif isinstance(point, str):  # the left end of a mark (the end Jw_cad was given)
                    point = min(doc.line_points(int(point[3:]), units="paper"))
                result = draw_line_symbol(doc, symbols_by_name[number], point=point, line_index=index,
                                          write=dict(WRITE, color=color), from_end=from_end)
                self.assertEqual(result.removed, index)
                want = CadDocument.open(root / (name + ".jww")).entities
                same(self, doc.entities, want, name)
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / (name + ".jww")
                    doc.save(path)
                    same(self, CadDocument.open(path).entities, want, name)

    def test_stage8_refusals(self):
        root = HERE / "s8a"
        doc = CadDocument.open(root / "b.jww")
        before = doc.entities
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def symbol(*rows, header="1 S"):
                (folder / "JW_OPT4.DAT").write_bytes(
                    ("#G\r\n1\r\n999\r\n" + header + "\r\n" + "\r\n".join(rows) + "\r\n999\r\n").encode("cp932"))
                return LineSymbolFile.open(folder / "JW_OPT4.DAT").symbols()[0]

            cut = ("110 01 -10 0 -3 0", "101 10 3 0 10 0")
            whole = "110 10 -10 0 10 0"
            cases = [  # (symbol, keyword arguments, part of the reason)
                (symbol(*cut, "00 00 0 0 0 360 0 0 -11 e 3"), dict(scale=2), "at the scale 1 only"),
                (symbol(*cut, '00 00 0 0 10 0 10000 2 "K'), dict(point=(50, 0)), "中中 only"),       # no reference
                (symbol(*cut, '00 00 0 0 10 0 10000 404 "K'), dict(scale=2), "scale 1 only"),
                (symbol(*cut, "1 1 -2 -1 1 0 0 0 -1 a1 0.5 1.2 0 0"), dict(scale=2), "solids a1"),
                (symbol(*cut, "1 1 -2 -1 1 0 3 0 -1 a1 0.5 1.2 0 0"), {}, "solids a1"),     # colour 3
                (symbol(*cut, "1 1 -2 -1 1 0 0 0 5 a1 0.5 1.2 0 0"), {}, "solids a1"),      # layer 5
                (symbol(*cut, "0 0 -2 -1 1 0 0 0 -1 a1 0.5 1.2 0 0"), {}, "solids a1"),     # 00 00
                (symbol(*cut, "1 1 -2 -1 1 0 0 0 -1 a1 0 0 1 1"), {}, "A' off side 1"),     # A' 0 0
                (symbol(*cut, "1 1 -2 -1 1 0 0 0 -1 a1 0 0 0 0"), {}, "A' off side 1"),     # line solid
                (symbol(*cut, "1 1 -2 -1 1 0 0 0 -1 a1 2 0 0 0"), {}, "A' off side 1"),     # A' on side 1, no area
                (symbol(*cut, "1 1 -2 -1 2 0 0 0 -1 a1 0 2 0 2"), {}, "side 1 horizontal"),  # quad, slanted side 1
                (symbol(*cut, "1 1 2 -1 -2 -1 0 0 -1 a1 0 2 0 2"), {}, "side 1 horizontal"),  # right to left
                (symbol(*cut, "1 1 -2 -1 2 -1 0 0 -1 a1 0 2 0.5 2"), {}, "side 1 horizontal"),  # B' along side 1
                (symbol(*cut, "00 00 0 0 0 90 0 0 -11 e 3"), {}, "pointed arcs"),             # 00 00 arc
                (symbol(*cut, "00 00 0 0 0 360 0 0 -11 e -3 0.5"), {}, "control codes"),      # 00 00 ellipse
                (symbol(*cut, "1 1 -2 -1 1 0 10 0 -1 a1 0.5 1.2 0 0 255"), {}, "solids a1"),  # colour value
                (symbol(whole, "1 1 -2 2 2 2", header="2 S"), dict(line_index=None), "needs the pointed line"),
                (symbol(whole, "1 1 -2 2 2 2", header="2 S"), dict(scale=2), "scale 1 only"),
                (symbol(whole, "1 1 -2 2 2 2", header="2 S"), dict(scale=(1, 2)), "scale 1 only"),
                (symbol(whole, "1 1 -2 2 2 2", header="2 S"), dict(scale=(1, 0.5)), "scale 1 only"),
                (symbol(whole, "1 1 0 2 0 90 0 0 -11 e 2", header="2 S"), {}, "count 2"),      # arc
                (symbol(whole, "1 1 -2 2 2 2", header="2 S"), dict(line_index=5, from_end=True), "horizontal"),
                (symbol("101 10 3 0 10 0", "1 1 -2 2 2 2", header="2 S"), {}, "110 10 alone"),  # 101 10 alone
                (symbol(whole, '1 1 0 0 10 0 10000 4 "K', header="2 S"), {}, "count 2"),        # no reference
                (symbol(whole, "1 1 -2 -1 1 0 0 0 -1 a1 0.5 1.2 0 0", header="2 S"), {}, "count 2"),
                (symbol(whole, "0 0 0 0 0 360 0 0 -11 e 2", header="2 S"), {}, "count 2"),
                (symbol(whole, "10000 2", header="2 S"), {}, "next-symbol"),
                (symbol("1 1 0 0 0 360 0 0 -11 e 2", header="0 S"), dict(line_index=None), "instruction count 0"),
                (symbol("1 1 -2 -1 1 0 0 0 -1 a1 0.5 1.2 0 0"), dict(line_index=None), "solids a1"),  # placed, count 1
                (symbol(whole, "100 00 -2 -2 2 -2", header="2 S"), {}, "count 2"),
            ]
            for s, options, reason in cases:
                with self.subTest(rows=[r.raw for r in s.rows], options=options):
                    args = dict(point=(50, 20), line_index=0)
                    args.update(options)
                    with self.assertRaisesRegex(ValueError, re.escape(reason)):
                        draw_line_symbol(doc, s, **args)
                    self.assertIs(doc.entities, before)
            # full circles 01 01 with the instruction count 2: placed as on a symbol of the count 1
            two = symbol(whole, "1 1 0 2 0 360 0 0 -11 e 2", header="2 S")
            (ax, ay), (bx, by) = doc.line_points(0, units="paper")
            self.assertEqual(ay, by)
            for from_end, side in ((False, 1), (True, -1)):
                with self.subTest(circle_from_end=from_end):
                    d = CadDocument.open(root / "b.jww")
                    drawn = draw_line_symbol(d, two, point=(50, 20), line_index=0, from_end=from_end)
                    circles = [d.entities[i] for i in drawn.added if d.entities[i].entity_type == "CIRCLE"]
                    self.assertEqual(len(circles), 1)
                    cx, cy = circles[0].geometry["center_x"], circles[0].geometry["center_y"]
                    self.assertAlmostEqual(cx, 50, places=6)
                    self.assertAlmostEqual(cy, ay + side * 2, places=6)
            # a1 without the colour value is read only when the row ends there; a2 and a3 stay unread
            for row in ("1 1 -2 -1 1 0 0 0 -1 a1 0.5 1.2 0 0 note", "1 1 0 0 0 360 0 0 -1 a2 1 1 0 0"):
                self.assertEqual([c for c, _ in symbol(*cut, row).reasons], ["unexplained_row"])
            solid = symbol(*cut, "1 1 -2 -1 1 -0 0 0 -11 a1 0.5 1.2 0 0").rows[-1]
            self.assertEqual((solid.kind, len(solid.fields)), ("solid", 12))

    # the right end of the colour 4 mark of s8e/b.jww: 20 mm off the middle of the 30 degree line
    Q8E = (50 * math.cos(math.pi / 6) - 10, -75 + 20 * math.cos(math.pi / 6))
    # 104-s8b to 104-s8e: (folder, sample, symbol, line_index, point, keyword arguments); points on
    # the lines, "mid<i>" the middle of line i; second_line: (index, point on that line)
    S8BC = [
        ("s8b", "q01", "TEST90", 0, (50, 0), {}),                     # F2: circle 01 00, 0 degrees
        ("s8b", "q02", "TEST90", 2, "mid2", {}),                      # ... 30 degrees: turned
        ("s8b", "q03", "TEST91", 4, (225, 0), dict(second_line=(5, (250, 25)))),        # F7: two lines at 90
        ("s8b", "q04", "TEST91", 6, (225, -150), dict(second_line=(7, (262.5, -128.34936)))),  # ... at 60
        ("s8b", "q05", "TEST91", 5, (250, 25), dict(second_line=(4, (225, 0)))),        # ... line C first
        ("s8b", "q06", "TEST92", 4, (225, 0), dict(second_line=(5, (250, 25)))),        # ... no 101 10, 220 02
        ("s8b", "q07", "TEST93", 0, (50, 0), dict(texts=["AB"])),     # F8: text input on a pointed line
        ("s8b", "q08", "TEST94", 0, (50, 0), dict(texts=["XY"])),     # F8, F9: text change, 300 302
        ("s8b", "q10", "TEST96", 0, (50, 0), {}),                     # F13: 110 09 and 101 01
        ("s8b", "q11", "TEST97", 0, (50, 0), {}),                     # F14: 101 01 with '0 1'
        ("s8b", "q12", "TEST98", 2, "mid2", {}),                      # F15: text 中下 at 30 degrees
        ("s8b", "q13", "TEST99", 0, (50, 0), {}),                     # F18: arc -60 to 60
        ("s8c", "q01", "TESTA0", 0, (50, 0), {}),                     # F17: half arcs, 0 degrees
        ("s8c", "q02", "TESTA0", 5, "mid5", {}),                      # ... 30 degrees
        ("s8c", "q03", "TESTA1", 5, "mid5", {}),                      # ... 180-360 with 101 10
        ("s8c", "q04", "TESTA2", 5, "mid5", {}),                      # F4: solid a2, turned
        ("s8c", "q05", "TESTA3", None, (200, -60), {}),               # F5: solid a3, instruction count 0
        ("s8c", "q06", "TESTA4", 0, (50, 0), {}),                     # F16: point 30000
        ("s8d", "r01", "TESTB0", None, (200, -60), {}),               # F12: scale row 700 0.5
        ("s8d", "r02", "TESTB1", None, (200, -60), {}),               # ... 700 2
        ("s8d", "r03", "TESTB2", None, (200, -60),                    # F10: 762, three 右中 rows typed
         dict(scale_point=(192, -48), texts=["A", "B", "C"])),
        ("s8d", "r04", "TESTB3", None, (200, -60),                    # F11: 760, y scale 2, typed
         dict(scale_point=(206, -48), texts=["A"])),
        ("s8d", "r05", "TESTB4", 3, (225, 0), dict(second_line=(4, (250, 25)))),  # F7: 101 10 without 220 02
        ("s8d", "r06", "TESTB5", 0, (50, 20), {}),                    # count 2: 110 01 and 101 10, 101 01, circle
        ("s8d", "r07", "TESTB6", 0, (50, 20), {}),                    # count 2: 110 01 alone, 100 00
        ("s8e", "u01", "TESTC0", 2, "mid2", {}),                      # arcs 01 00 and solids, 30 degrees
        ("s8e", "u02", "TESTC1", 2, "mid2", {}),                      # three arcs 01 01 and solids
        ("s8e", "u03", "TESTC2", 2, "mid2", {}),                      # arcs with their own values, 110 10
        ("s8e", "u04", "TESTC3", 2, "mid2", {}),                      # ... cut on the left only
        ("s8e", "u05", "TESTC6", 2, "mid2", {}),                      # text 00 00 ending in ^1
        ("s8e", "u06", "TESTC7", None, (200, -60), dict(texts=["A", "BC"])),  # text input 中下 and 中上
        ("s8e", "u07", "TESTD0", None, (200, -60),                    # 762, the scale -1.5, three 左中 rows
         dict(scale_point=(192, -48), texts=["A", "B", "C"])),
        ("s8e", "u08", "TESTD1", None, (200, -60),                    # 762, -2, three 右中 rows, a line 00 00
         dict(scale_point=(192, -48), texts=["AB", "C", "D"])),
        ("s8e", "u09", "TESTD2", None, (200, -60),                    # 760, x -1.2, y 1, two 右中 rows
         dict(scale_point=(206, -48), texts=["AB", "C"])),
        ("s8e", "u10", "TESTD3", None, (200, -60),                    # 760, x -1.5, y 2, one 右中 row
         dict(scale_point=(206, -48), texts=["AB"])),
        ("s8e", "u11", "TESTD4", 2, "mid2", dict(texts=["AB"])),      # points, text input, 300 302, 30 degrees
        ("s8e", "u12", "TESTC4", 2, "mid2", {}),                      # codes 111 10 and 111 11
        ("s8e", "u13", "TESTC5", 2, Q8E, {}),                         # count 2: code 101 21, text ending in ^1
        ("s8e", "u14", "TESTC8", None, (200, -60), {}),               # the instruction count 1.1
        ("s8e", "u15", "TESTC9", None, (200, -60), {}),               # the next symbol 4.1
    ]

    def test_stage8_more_samples(self):
        for folder, name, number, index, point, options in self.S8BC:
            with self.subTest(folder=folder, sample=name):
                root = HERE / folder
                symbols_by_name = {s.name: s for s in LineSymbolFile.open(root / "JW_OPT4D.DAT").symbols()}
                doc = CadDocument.open(root / "b.jww")
                if isinstance(point, str):
                    a, b = doc.line_points(int(point[3:]), units="paper")
                    point = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                result = draw_line_symbol(doc, symbols_by_name[number], point=point, line_index=index,
                                          write=dict(WRITE), **options)
                self.assertEqual(result.removed, index)
                if "second_line" in options:
                    self.assertEqual(result.removed_second, options["second_line"][0])
                want = CadDocument.open(root / (name + ".jww")).entities
                same(self, doc.entities, want, name)
                with tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / (name + ".jww")
                    doc.save(path)
                    same(self, CadDocument.open(path).entities, want, name)

    def test_stage8_more_refusals(self):
        root = HERE / "s8b"
        doc = CadDocument.open(root / "b.jww")
        before = doc.entities
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def symbol(*rows, header="1 S"):
                (folder / "JW_OPT4.DAT").write_bytes(
                    ("#G\r\n1\r\n999\r\n" + header + "\r\n" + "\r\n".join(rows) + "\r\n999\r\n").encode("cp932"))
                return LineSymbolFile.open(folder / "JW_OPT4.DAT").symbols()[0]

            cut = ("110 01 -10 0 -3 0", "101 10 3 0 10 0")
            whole = "110 10 -10 0 10 0"
            two = ("110 01 -10 0 -2 0", "202 20 0 2 0 10")
            on_c = dict(line_index=4, point=(225, 0), second_line=(5, (250, 25)))
            on_b = dict(line_index=2, point=(43.30125, -75))
            on_60 = dict(line_index=7, point=(250, -150))
            cases = [  # (symbol, keyword arguments, part of the reason)
                # F7: two pointed lines
                (symbol(*two, "1 1 -2 -2 2 2", header="2 S"), dict(line_index=4, point=(225, 0)), "second_line"),
                (symbol(*cut, header="1 S"), dict(on_c, line_index=0, point=(50, 0)), "second_line"),
                (symbol(two[0], two[1], "220 2 0 -10 0 -2", header="2 S"), on_c, "with 101 10 alone"),
                (symbol(*two, "1 1 0 0 0 360 0 0 -11 e 1", header="2 S"), on_c, "only lines 110 01"),
                (symbol(*two, "101 1 0 0 1 0", header="2 S"), on_c, "only lines 110 01"),
                (symbol("110 01 -10 0 -2 0 1 1", two[1], header="2 S"), on_c, "only lines 110 01"),
                (symbol("110 01 -10 0 2 0", two[1], header="2 S"), on_c, "away from the crossing"),
                (symbol(two[0], "202 20 0 -2 0 10", header="2 S"), on_c, "away from the crossing"),
                (symbol(*two, two[1], header="2 S"), on_c, "more than one row"),
                (symbol(*two, header="2 S"), dict(on_c, scale=2), "scale 1"),
                (symbol(*two, header="2 S"), dict(on_c, from_end=True), "without from_end"),
                (symbol(*two, header="2 S"), dict(on_c, point=(225, 1)), "on its pointed line"),
                (symbol(*two, header="2 S"), dict(on_c, point=(150, 0)), "between its ends"),
                (symbol(*two, header="2 S"), dict(on_c, second_line=(4, (230, 0))), "different lines"),
                (symbol(*two, header="2 S"), dict(on_c, second_line=(6, (230, -150))), "must cross"),
                (symbol(*two, header="2 S"), dict(on_c, point=(250, 0)), "away from the crossing"),
                (symbol("110 01 -60 0 -55 0", two[1], header="2 S"), on_c, "does not fit"),
                (symbol(two[0], "202 20 0 55 0 60", header="2 S"), on_c, "does not fit"),
                # points near the crossing: the side is taken along the line, not toward the point (commander, #165)
                (symbol(*two, header="2 S"), dict(on_c, point=(249.9995, 0.001)), "away from the crossing"),
                # F2: 01 00 arcs other than -90-90 and 90-270 (104-s8e u01) stay refused
                (symbol(*cut, "1 0 0 -4 0 180 0 0 -11 e 1.5"), dict(line_index=0, point=(50, 0)), "pointed arc"),
                # F8, F9: text input on a pointed line: 中中, a 0 degree line; 300 302 after it
                (symbol(whole, '20000 0 0 -3 10 -3 10000 1 "AB'), dict(line_index=0, point=(50, 0), texts=["A"]), "中中"),
                (symbol(whole, '20000 0 0 -3 10 -3 10000 401 "AB'), dict(on_60, texts=["A"]), "0 degree line"),
                (symbol(whole, '20000 0 0 -3 10 -3 10000 401 "AB'),
                 dict(line_index=0, point=(50, 0), texts=["A"], from_end=True), "0 degree line"),
                (symbol(whole, '20000 0 0 -3 10 -3 10000 401 "AB', header="2 S"),
                 dict(line_index=0, point=(50, 10), texts=["A"]), "instruction count 2"),
                (symbol(whole, "300 302 0 -0.5 0 -0.5 1 1"), dict(line_index=0, point=(50, 0)), "rows 300 302"),
                (symbol(whole, '20000 0 0 -3 10 -3 10000 401 "AB', "300 302 0 -0.5 0 -0.5"),
                 dict(line_index=0, point=(50, 0), texts=["A"]), "rows 300 302"),
                (symbol('20000 0 0 -3 10 -3 10000 401 "AB', "300 302 0 -0.5 0 -0.5 1 1"), dict(line_index=None, texts=["A"]),
                 "rows 300 302"),
                # 300 302 after a text row that is not horizontal, left to right (commander, #165)
                (symbol(whole, '21000 0 0 -3 0 5 10000 401 "AB', "300 302 0 -0.5 0 -0.5 1 1"),
                 dict(line_index=0, point=(50, 0), texts=["A"]), "horizontal, left to right"),
                (symbol(whole, '20000 0 10 -3 0 -3 10000 401 "AB', "300 302 0 -0.5 0 -0.5 1 1"),
                 dict(line_index=0, point=(50, 0), texts=["A"]), "horizontal, left to right"),
                # F13: 110 09
                (symbol("110 9 -10 0 0 0", "110 9 -10 0 0 0"), dict(line_index=0, point=(50, 0)), "one row 110 09"),
                (symbol("110 9 -10 0 0 0 1 1"), dict(line_index=0, point=(50, 0)), "one row 110 09"),
                (symbol("110 9 -10 0 0 0", whole), dict(line_index=0, point=(50, 0)), "110 09 with rows"),
                (symbol("110 9 -10 0 0 0", "1 1 0 0 1 1"), dict(line_index=0, point=(50, 0), scale=2), "scale 1"),
                (symbol("110 9 -10 0 0 0"), dict(line_index=0, point=(50, 0)), "only removes the pointed line"),
                # F14: 101 01 with own values: '0 1' only, on a solid line
                (symbol("110 01 -10 0 -4 0", "101 1 -4 0 0 0 0 2"), dict(line_index=0, point=(50, 0)), "own values"),
                (symbol("110 01 -10 0 -4 0", "101 1 -4 0 0 0 3 1"), dict(line_index=0, point=(50, 0)), "own values"),
                # F15: 中下 as 01 01 on a pointed line, or as text input with the instruction count 0, only
                (symbol('0 0 0 0 1 0 10000 102 "K', header="1 S"), dict(line_index=None), "中下"),
                (symbol(*cut, '0 0 0.5 0 0.5 4 10000 102 "K'), dict(on_b), "中下"),
                # F17, F18: the arcs of the samples only
                (symbol(whole, "1 1 0 1.5 0 90 0 0 -11 e 1.5"), dict(line_index=0, point=(50, 0)), "pointed arc"),
                (symbol(whole, "1 1 0 1.5 0 180 2 1 -11 e 1.5"), on_60, "pointed arc"),
                (symbol(whole, "1 1 0 1.5 0 180 0 0 -11 e 1.5"), dict(line_index=0, point=(50, 0), from_end=True),
                 "pointed arc"),
                (symbol(*cut, "1 1 -1 0 -60 60 2 1 -11 e 1.5"), on_60, "pointed arc"),
                (symbol("0 0 -1 0 -60 60 2 1 -11 e 1.5", header="1 S"), dict(line_index=None), "across 0 degrees"),
                # F4, F5: solids a2 and a3
                (symbol(*cut, "1 1 0 2 0 180 0 0 -1 a2 1.2"), dict(line_index=0, point=(50, 0)), "full circles"),
                (symbol("1 1 0 2 0 360 0 0 -1 a2 1.2", header="0 S"), dict(line_index=None), "full circles"),
                (symbol(*cut, "1 1 0 2 0 360 3 0 -1 a2 1.2"), dict(line_index=0, point=(50, 0)), "solids a2 and a3"),
                (symbol(*cut, "1 1 0 2 0 360 0 0 -1 a2 1.2"), dict(line_index=0, point=(50, 0), scale=2), "scale 1"),
                (symbol("1 1 0 0 200 340 0 0 -11 a3 3 1 0 0"), dict(line_index=0, point=(50, 0)), "solids a3"),
                (symbol("1 1 0 0 200 340 0 0 -11 a3 3 0.5 0 0", header="0 S"), dict(line_index=None), "solids a3"),
                # a3 with a colour value: the sample had none (commander, #165)
                (symbol("1 1 0 0 200 340 0 0 -11 a3 3 1 0 0 255", header="0 S"), dict(line_index=None),
                 "solids a2 and a3"),
                # F12: the scale row 700, first in a symbol with the instruction count 0 with lines 00 00 (104-s8d)
                (symbol("700 2", "0 0 0 0 4 2", header="1 S"), dict(line_index=None), "scale row 700"),
                (symbol("0 0 0 0 4 2", "700 2", header="0 S"), dict(line_index=None), "scale row 700"),
                (symbol("700 2", "700 2", "0 0 0 0 4 2", header="0 S"), dict(line_index=None), "scale row 700"),
                (symbol("700 2", "0 0 0 0 0 360 0 0 -11 e 1", header="0 S"), dict(line_index=None), "scale row 700"),
                (symbol("700 2", "1 1 0 0 4 2", header="0 S"), dict(line_index=None), "scale row 700"),
                (symbol("700 2", "0 0 0 0 4 2 1 1", header="0 S"), dict(line_index=None), "scale row 700"),
                (symbol("700 -1", "0 0 0 0 4 2", header="0 S"), dict(line_index=None), "scale row 700"),
                (symbol("700 2", "0 0 0 0 4 2", header="0 S"), dict(line_index=None, scale=2), "scale row 700"),
                (symbol("700 2", header="0 S"), dict(line_index=None), "scale row 700"),
                # the instruction count 2 without 2xx rows: cuts of the samples, 100 00 with 110 01 alone (104-s8d)
                (symbol("110 01 -10 0 -3 0", "101 10 3 0 10 0", "100 00 0.5 0.5 4 4", header="2 S"),
                 dict(line_index=0, point=(50, 20)), "rows 100 00 in a symbol with the instruction count 2"),
                (symbol("110 10 -10 0 10 0", "100 00 0.5 0.5 4 4", header="2 S"),
                 dict(line_index=0, point=(50, 20)), "rows 100 00 in a symbol with the instruction count 2"),
                (symbol("110 01 -10 0 -2 0", "100 00 0.5 0.5 4 4", header="2 S"),
                 dict(line_index=0, point=(50, 20), from_end=True), "were not checked with from_end"),
                (symbol("101 10 3 0 10 0", "1 1 0 0 1 1", header="2 S"), dict(line_index=0, point=(50, 20)),
                 "checked with one row 110 10 alone, 110 01 and"),
                # F16: points
                (symbol(*cut, "1 1 0 3 1 0 30000"), on_60, "0 degree line"),
                (symbol(*cut, "1 1 0 3 2 0 30000"), dict(line_index=0, point=(50, 0)), "only points"),
                (symbol("1 1 0 3 1 0 30000", header="0 S"), dict(line_index=None), "instruction count 0"),
                (symbol("1 1 0 3 1 0 30000", header="1 S"), dict(line_index=None), "only points"),
            ]
            for s, options, reason in cases:
                with self.subTest(rows=[r.raw for r in s.rows], options=options):
                    args = dict(point=(200, -60))
                    args.update(options)
                    with self.assertRaisesRegex(ValueError, re.escape(reason)):
                        draw_line_symbol(doc, s, **args)
                    self.assertIs(doc.entities, before)
            # a2 / a3 without the colour value and points without the kind value are read only when the row ends there
            for row in ("1 1 0 2 0 360 0 0 -1 a2 1.2 note", "1 1 0 0 200 340 0 0 -11 a3 3 1 0", "1 1 0 3 1 0 30000 x"):
                self.assertEqual([c for c, _ in symbol(*cut, row).reasons], ["unexplained_row"])
            # a scale row takes exactly one value
            for row in ("700 2 3", "700"):
                self.assertEqual([c for c, _ in symbol(row, "0 0 0 0 4 2", header="0 S").reasons], ["unexplained_row"])

    def s8e(self):
        return {s.name: s for s in LineSymbolFile.open(HERE / "s8e" / "JW_OPT4D.DAT").symbols()}

    def test_s8e_next_symbols(self):
        # Jw_cad went on to the 10th and the 4th symbol (the screens of u14 and u15)
        for name, number in (("TESTC8", 10), ("TESTC9", 4)):
            doc = CadDocument.open(HERE / "s8e" / "b.jww")
            self.assertEqual(draw_line_symbol(doc, self.s8e()[name], point=(200, -60)).next_symbol, number)

    def test_s8e_forms_at_0_degrees(self):
        # u01-u05 were placed on the 30 degree line only.  At 0 degrees: the same elements turned back
        # (text 00 00 is not turned at either angle)
        cos, sin = math.cos(math.pi / 6), math.sin(math.pi / 6)
        mid = (50 * cos, -100 + 50 * sin)
        for name in ("TESTC0", "TESTC1", "TESTC2", "TESTC3", "TESTC6"):
            with self.subTest(name):
                docs = []
                for index, point in ((0, (50, 0)), (2, mid)):
                    doc = CadDocument.open(HERE / "s8e" / "b.jww")
                    drawn = draw_line_symbol(doc, self.s8e()[name], point=point, line_index=index)
                    docs.append([doc.entities[i] for i in drawn.added])
                self.assertEqual(len(docs[0]), len(docs[1]))
                for flat, turned in zip(*docs):
                    self.assertEqual((flat.entity_type, flat.attributes), (turned.entity_type, turned.attributes))
                    g, h = flat.geometry, turned.geometry
                    for key in ("radius", "start_angle", "arc_angle"):
                        if key in h:
                            self.assertAlmostEqual(g[key], h[key], 9)
                    if "tilt_angle" in h and name != "TESTC6":
                        self.assertAlmostEqual(h["tilt_angle"] - g["tilt_angle"], math.pi / 6, 9)
                    for kx in [k for k in h if k.endswith("_x") and k != "size_x"]:
                        dx, dy = h[kx] - mid[0], h[kx[:-1] + "y"] - mid[1]
                        if name != "TESTC6" or flat.entity_type == "LINE":
                            dx, dy = dx * cos + dy * sin, dy * cos - dx * sin
                        self.assertAlmostEqual(g[kx], 50 + dx, 9)
                        self.assertAlmostEqual(g[kx[:-1] + "y"], dy, 9)

    def test_s8e_text_change_is_placed_as_text_input(self):
        # u11 had a text input row 20000; a change row 21000 at 30 degrees has no sample of its own (the two
        # were alike at 0 degrees, 104-s8b q07, q08)
        from dataclasses import replace
        symbol = self.s8e()["TESTD4"]
        changed = replace(symbol, rows=tuple(replace(r, code1=21000) if r.code1 == 20000 else r for r in symbol.rows))
        doc = CadDocument.open(HERE / "s8e" / "b.jww")
        a, b = doc.line_points(2, units="paper")
        draw_line_symbol(doc, changed, point=((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), line_index=2,
                         write=dict(WRITE), texts=["AB"])
        same(self, doc.entities, CadDocument.open(HERE / "s8e" / "u11.jww").entities, "21000")

    def test_s8e_code_11_with_text(self):
        # Jw_cad's own data has 111 10 with text 01 01; drawn as with 101 10
        drawn = []
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "JW_OPT4.DAT"
            for code in ("111", "101"):
                path.write_bytes(("#G\r\n1\r\n999\r\n1 S\r\n110 01 -10 0 -2 0\r\n%s 10 2 0 10 0\r\n"
                                  '01 01 0 0 9 0 10000 402 "K\r\n999\r\n' % code).encode("cp932"))
                doc = CadDocument.open(HERE / "s8e" / "b.jww")
                draw_line_symbol(doc, LineSymbolFile.open(path).symbols()[0], point=(50, 0), line_index=0)
                drawn.append([repr(e) for e in doc.entities])
        self.assertEqual(*drawn)

    def test_s8e_shrunk_text_width(self):
        # ^1 takes one byte, half a full-width character, off the whole text (Jw_cad's help), whatever the
        # last character is
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "JW_OPT4.DAT"
            for content, bytes_left in (("AB^1", 1), ("ABφ^1", 3), ("Ｔ8^1", 2), ("φ^1", 1)):
                with self.subTest(content):
                    path.write_bytes(('#G\r\n1\r\n999\r\n1 S\r\n110 10 -10 0 10 0\r\n00 00 0 0 9 0 10000 402 "%s\r\n999\r\n'
                                      % content).encode("cp932"))
                    doc = CadDocument.open(HERE / "s8e" / "b.jww")
                    drawn = draw_line_symbol(doc, LineSymbolFile.open(path).symbols()[0], point=(50, 0), line_index=0)
                    g = doc.entities[drawn.added[-1]].geometry
                    self.assertEqual(g["content"], content)
                    self.assertAlmostEqual(g["end_x"] - g["start_x"], g["size_x"] * bytes_left / 2, 9)
                    self.assertAlmostEqual((g["end_x"] + g["start_x"]) / 2, 50, 9)

    def test_s8e_refusals(self):
        doc = CadDocument.open(HERE / "s8e" / "b.jww")
        before = doc.entities
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def symbol(*rows, header="1 S"):
                (folder / "JW_OPT4.DAT").write_bytes(
                    ("#G\r\n1\r\n999\r\n" + header + "\r\n" + "\r\n".join(rows) + "\r\n999\r\n").encode("cp932"))
                return LineSymbolFile.open(folder / "JW_OPT4.DAT").symbols()[0]

            left, whole = "110 01 -10 0 -3 0", "110 10 -10 0 10 0"
            codes = "rows 111 10 and 111 11 in a symbol with the instruction count 1"
            shrunk = "text ending in ^1"
            cases = [  # (symbol, keyword arguments, part of the reason); by default on the 0 degree line
                (symbol(left, "111 10 3 0 10 0", header="2 S"), {}, codes),
                # the codes 11 and 21 with the samples' other rows only
                (symbol(left, "111 10 3 0 10 0", "1 1 0 0 -90 90 0 0 -11 e 2"), {}, "rows 111 10 and 111 11 were"),
                (symbol(left, "111 10 3 0 10 0", "100 0 0 0 1 1"), {}, "rows 111 10 and 111 11 were"),
                (symbol(left, "111 10 3 0 10 0", "1 1 0 0 1 1"), {}, "rows 111 10 and 111 11 were"),
                (symbol(left, "111 10 3 0 10 0", '20000 0 0 -3 9 -3 10000 402 "A'), dict(texts=["A"]),
                 "rows 111 10 and 111 11 were"),
                (symbol(whole, "111 11 -1 0 1 0"), {}, "rows 111 10 and 111 11 were"),
                (symbol(left, "111 11 -1 0 1 0"), {}, "rows 111 10 and 111 11 were"),              # cut on the left only
                (symbol("110 9 -10 0 0 0", "111 11 -1 0 1 0"), {}, "rows 111 10 and 111 11 were"),  # the line removed
                (symbol(left, "111 10 3 0 10 0", "101 1 -1 0 1 0"), {}, "rows 111 10 and 111 11 were"),
                (symbol(left + " 3 1", "111 10 3 0 10 0"), {}, "rows 111 10 and 111 11 were"),
                (symbol(left, "111 10 3 0 10 0", '1 1 0 0 9 0 10000 102 "A'), {}, "rows 111 10 and 111 11 were"),
                (symbol(left, "111 10 3 0 10 0", '1 1 0 0 9 0 10000 402 "AB^1'), {}, "rows 111 10 and 111 11 were"),
                (symbol(whole, "101 21 0 2 1 6", header="2 S"), {}, "upright to the pointed line"),
                (symbol(left, "101 21 0 2 0 6", header="2 S"), {}, "one row 110 10 alone (104-s8e u13)"),
                (symbol(left, "101 10 3 0 10 0", '1 1 0 0 9 0 10000 402 "A', header="2 S"), {},
                 "one row 110 10 alone (104-s8e u13)"),
                (symbol(whole, "1 0 0 0 -90 90 3 1 -11 e 2"), {}, "pointed arc"),      # 01 00 with its own values
                # a negative scale with 左中 and 右中 mixed
                (symbol("762 10 5", '25006 6 5 5 15 5 10000 302 -11 "A', '25006 6 5 2 15 2 10000 502 -11 "B', header="0 S"),
                 dict(line_index=None, scale_point=(70, -10), texts=["A", "B"]), "左中 alone or 右中 alone"),
                (symbol(left, "111 11 -1 0 1 0 3 1"), {}, codes),                  # own values
                (symbol(left, "111 10 3 0 10 0"), dict(scale=2), codes),
                (symbol("111 11 -1 0 1 0"), dict(line_index=None), codes),         # placed
                (symbol(whole, "101 21 0 2 0 6"), {}, codes),                      # the instruction count 1
                (symbol(whole, "101 21 0 2 0 6 3 1", header="2 S"), {}, codes),
                (symbol(whole, "101 21 0 2 0 6", header="2 S"), dict(from_end=True), "not checked with from_end"),
                (symbol(left, "111 10 3 0 10 0"), dict(from_end=True), "not checked with from_end"),
                (symbol(whole, '1 1 0 0 9 0 10000 402 "A', header="2 S"), dict(from_end=True), "not checked with from_end"),
                (symbol(whole, '0 0 0 0 9 0 10000 402 "A', header="2 S"), {}, "text 01 01 of 中中"),
                (symbol(whole, '0 0 0 0 9 0 10000 402 "AB^1'), dict(line_index=3, point=(50 * math.cos(math.pi / 6), -75)),
                 "0 degree line and a 30 degree line only"),                         # the marker, -60 degrees
                (symbol('0 0 0 0 9 0 10000 402 "AB^1'), dict(line_index=None), shrunk),
                (symbol(whole, '1 1 0 0 9 0 10000 2 "AB^1'), {}, shrunk),          # no reference point
                (symbol(whole, '0 0 0 0 9 0 10000 402 "A^1'), {}, "two bytes or more"),
                (symbol("762 10 5", '05 05 0 0 10 0 10000 2 -11 "AB^1', header="0 S"),
                 dict(line_index=None, scale_point=(70, 10)), shrunk),
                (symbol(whole, '0 0 0 0 9 0 10000 402 "AB^2'), {}, "text controls"),
                (symbol(whole, '0 0 0 0 9 0 10000 402 "^uA^1'), {}, "text controls"),
                (symbol(whole, '0 0 0 0 9 0 10000 402 "%d1^1'), {}, "text controls"),
                (symbol(whole, '0 0 0 0 9 0 10000 402 "&JA^1'), {}, "text controls"),
                (symbol(whole, '0 0 0 0 9 0 10000 402 "=FA^1'), {}, "text controls"),
                (symbol(whole, '20000 0 0 -3 9 -3 10000 402 "A'), dict(texts=["AB^1"]), "text controls"),  # typed
                (symbol(whole, '1 1 0 0 9 0 10000 702 "A'), {}, "中上"),
                (symbol('0 0 0 0 9 0 10000 702 "A', header="0 S"), dict(line_index=None), "only text types"),
                (symbol('20000 0 0 0 9 0 10000 702 "A'), dict(line_index=None, texts=["A"]), "中上"),     # count 1
                (symbol(whole, "1 0 0 0 0 90 0 0 -11 e 2"), {}, "pointed arc"),
                (symbol(whole, "1 1 0 0 90 180 0 0 -11 e 2"), {}, "pointed arc"),
                (symbol(whole, "1 1 0 0 -90 90 0 0 -11 e 2", "1 1 0 0 0 360 0 0 -11 e 2"), {}, "pointed arc"),
                (symbol(whole, "1 0 0 0 -90 90 0 0 -11 e 2"), dict(scale=(-1, 1)), "pointed arcs require"),
                (symbol("1 1 0 0 -90 90 0 0 -11 e 2", whole), dict(from_end=True), "pointed arc"),
                (symbol("101 10 3 0 10 0", "1 1 0 0 -90 90 0 0 -11 e 2"), {}, "a symbol on a pointed line needs"),
            ]
            for s, options, reason in cases:
                with self.subTest(rows=[r.raw for r in s.rows], options=options):
                    args = dict(point=(50, 0), line_index=0)
                    args.update(options)
                    with self.assertRaisesRegex(ValueError, re.escape(reason)):
                        draw_line_symbol(doc, s, **args)
                    self.assertIs(doc.entities, before)

    def test_two_lines_keep_the_line_direction(self):
        # a point up to 0.001 mm off line 1 must not tilt the cut pieces or the turned rows (commander, #165)
        root = HERE / "s8b"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "JW_OPT4.DAT"
            path.write_bytes("#G\r\n1\r\n999\r\n2 S\r\n110 01 -10 0 -2 0\r\n101 10 2 0 10 0\r\n202 20 0 2 0 10\r\n"
                             "220 02 0 -10 0 -2\r\n1 1 -2 0 2 0\r\n999\r\n".encode("cp932"))
            s = LineSymbolFile.open(path).symbols()[0]
        for point in ((249, 0.0009), (249.9985, -0.0009), (225, 0)):
            with self.subTest(point=point):
                doc = CadDocument.open(root / "b.jww")
                result = draw_line_symbol(doc, s, point=point, line_index=4, second_line=(5, (250, 25)))
                ends = [doc.line_points(i, units="paper") for i in result.added]
                for (a, b), horizontal in zip(ends, (True, True, False, False, True)):
                    for p in (a, b):
                        self.assertAlmostEqual(p[1] if horizontal else p[0] - 250, 0, places=9, msg=(point, a, b))

    def test_count2_cut_left_only_from_end(self):
        # 110 01 alone in a symbol with the instruction count 2, put from the end: the symbol turns with
        # the reversed line, so the piece on the end's side is kept (as 110 10 from the end, 104-s8a q12)
        root = HERE / "s8d"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "JW_OPT4.DAT"
            path.write_bytes("#G\r\n1\r\n999\r\n2 S\r\n110 01 -10 0 -2 0\r\n1 1 0 1 0 3\r\n999\r\n".encode("cp932"))
            s = LineSymbolFile.open(path).symbols()[0]
        for from_end, want in ((False, [((0, 0), (48, 0)), ((50, 1), (50, 3))]),
                               (True, [((100, 0), (52, 0)), ((50, -1), (50, -3))])):
            with self.subTest(from_end=from_end):
                doc = CadDocument.open(root / "b.jww")
                result = draw_line_symbol(doc, s, point=(50, 20), line_index=0, from_end=from_end)
                got = [doc.line_points(i, units="paper") for i in result.added]
                self.assertEqual(len(got), len(want))
                for (a, b), (c, d) in zip(got, want):
                    for u, v in zip((*a, *b), (*c, *d)):
                        self.assertAlmostEqual(u, v, places=9)

    def test_failure_after_the_line_was_removed_restores_the_drawing(self):
        doc = CadDocument.open(HERE / "sk00_moto.jww")
        before = doc.entities
        with self.assertRaises(ValueError):  # layer group 99 fails in add_line, after the cut line was removed
            draw_line_symbol(doc, self.data["A"]["TEST1"], point=(-9.586, 11.1111), line_index=0,
                             write=dict(layer_group=99))
        self.assertIs(doc.entities, before)


if __name__ == "__main__":
    unittest.main()
