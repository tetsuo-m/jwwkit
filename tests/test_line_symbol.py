"""Read-only line-symbol data (JW_OPT4*.DAT): the owner's sample and synthetic data only."""
from pathlib import Path
import contextlib, hashlib, io, json, re, tempfile, unittest

from jwwkit import LineSymbolFile, list_line_symbol_files
from jwwkit.line_symbol import COUNT_DIFFERS_NOTE, LINE_SYMBOL_REASONS

FIXTURE = Path(__file__).parent / "fixtures" / "line_symbol" / "JW_OPT4.DAT"
FIXTURE_SHA256 = "99780e5d8e52a68ae1cf702a31e9030f8b10d1b5c9ce7adb90d137fe10843d72"
DOC = Path(__file__).parents[1] / "docs" / "line_symbol_data.md"


class LineSymbolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def write(self, text, name="JW_OPT4.DAT"):
        path = self.folder / name
        path.write_bytes(text.replace("\n", "\r\n").encode("cp932"))
        return LineSymbolFile.open(path)

    def one(self, rows, header="1 S"):
        f = self.write("#G\n1\n999\n" + header + "\n" + rows + "\n999\n")
        (symbol,) = f.symbols()
        return symbol

    def test_owner_sample(self):
        self.assertEqual(hashlib.sha256(FIXTURE.read_bytes()).hexdigest(), FIXTURE_SHA256)
        f = LineSymbolFile.open(FIXTURE)
        self.assertEqual(f.letter, "A")
        (group,) = f.groups
        self.assertEqual((group.name, group.declared_count, group.count_differs), ("TEST", 2, False))
        s1, s2 = group.symbols
        self.assertEqual((s1.number, s1.instruction_count, s1.name, s1.separator, s1.readable), (1, 1, "TEST1", 999, True))
        self.assertEqual([(r.kind, r.code1, r.code2) for r in s1.rows],
                         [("line", 10, 1), ("line", 1, 10)] + [("line", 1, 1)] * 4)
        self.assertEqual(s1.rows[0].fields, ("-10", "0", "-2", "0"))
        self.assertEqual([r.kind for r in s2.rows], ["line", "circle"])
        self.assertEqual(s2.rows[1].fields, ("0", "0", "0", "360", "0", "0", "-11", "e", "2"))
        self.assertEqual(f.summary(), {
            "letter": "A", "bytes": 178, "groups": 1, "symbols": 2, "readable": 2, "unreadable": 0,
            "unreadable_reasons": {}, "count_differs_groups": 0, "unexplained_lines": 0,
            "rows": {"circle": 1, "line": 7}})
        json.dumps(f.as_dict())

    def test_file_names(self):
        for name in ("SENKIGOU_TEST.DAT", "JW_OPT4A.DAT", "JW_OPT4BB.DAT", "JW_OPT3.DAT", "JW_OPT4.TXT"):
            (self.folder / name).write_bytes(b"#G\r\n0\r\n999\r\n")
            with self.assertRaisesRegex(ValueError, "JW_OPT4"):
                LineSymbolFile.open(self.folder / name)
        for name in ("jw_opt4c.dat", "JW_OPT4Z.DAT", "JW_OPT4.DAT", "JW_OPT4B.DAT"):
            (self.folder / name).write_bytes(b"#G\r\n0\r\n999\r\n")
        (self.folder / "JW_OPT4D.DAT").mkdir()
        self.assertEqual([p.name for p in list_line_symbol_files(self.folder)],
                         ["JW_OPT4.DAT", "JW_OPT4B.DAT", "jw_opt4c.dat", "JW_OPT4Z.DAT"])
        self.assertEqual(LineSymbolFile.open(self.folder / "jw_opt4c.dat").letter, "C")

    def test_bytes_that_are_not_shift_jis_are_refused(self):
        (self.folder / "JW_OPT4.DAT").write_bytes(b"#G\r\n1\r\n999\r\n1 \x81\r\n999\r\n")
        with self.assertRaisesRegex(ValueError, "Shift_JIS"):
            LineSymbolFile.open(self.folder / "JW_OPT4.DAT")

    def test_every_described_row(self):
        rows = "\n".join([
            "500 10 -5",
            "700 0.5",
            "800 100 note",
            "750 note",
            "766 10 0",
            "10 1 -12 0 -1.0 0",
            "01 10 1 0 12 0 2 1",
            "101 01 0 1 0 2 2 1 B dummy",
            "202 300 0 1 0 2 0 0 -11",
            "01 11 0 0 0 90 0 0 -11 e 1.5",
            "08 00 0 0 0 360 7 1 -11 e 1.4 note",
            "01 01 0 0 0 360 0 0 -11 e -2 0.5",
            '00 00 0 0 10 0 10000 1002 -11 "縦字',
            '20000 00 40 -87.5 100 -87.5 10000 303 "形 式"$<ＭＳ 明朝>/',
            "01 01 0 0 0 0 30000 2 -11 実点データ",
            "01 01 0 0 0 0 30003 2",
            "01 01 10 10 1 0 30000 2 -1 c 1",
            "01 01 0 0 10 0 10 0 -1 a1 0 5 0 5 12632256",
            "01 01 0 0 0 90 10 0 -1 b5 4 1.0 0 -1 -1",
            "11400 寸法",
            "10000 2",
        ])
        s = self.one(rows, header="2 S")
        self.assertTrue(s.readable, s.reasons)
        self.assertEqual([r.kind for r in s.rows], [
            "origin_shift", "scale", "real_size", "mouse_scale", "mouse_scale", "line", "line", "line", "line",
            "circle", "circle", "ellipse", "text", "text", "point", "point", "point_marker", "solid", "solid",
            "command", "next_symbol"])
        by = {r.raw.split()[0]: r for r in s.rows}
        self.assertEqual(by["101"].fields, ("0", "1", "0", "2", "2", "1", "B"))
        self.assertEqual(by["101"].note, "dummy")
        self.assertEqual(by["20000"].text, '形 式"$<ＭＳ 明朝>/')
        self.assertEqual(by["20000"].fields, ("40", "-87.5", "100", "-87.5", "10000", "303"))
        self.assertEqual(s.rows[2].note, "note")
        self.assertEqual(s.rows[0].fields, ("10", "-5"))

    def test_reasons(self):
        cases = {
            "instruction_count": [("1 0 0 1 0", "1.2 S"), ("1 0 0 1 0", "3 S")],
            "missing_name": [("1 1 0 0 1 0", "1")],
            "unexplained_row": [("1 1 0 0 1 0 7", "1 S"), ("01 01 0 0 0 360 0 0 -11 e 2 0.5", "1 S"),
                                ("01 01 0 0 0 360 0 0 -11 e -2", "1 S"), ("01 01 0 0 10 0 10 0 -1 a2 0 5 0 5", "1 S"),
                                ("01 01 0 0 10 0 10 0 -1 a8 0 5 0 5 1", "1 S"), ("01 01 0 0 0 0 30000 x", "1 S"),
                                ("700 1 1", "1 S"), ("10000 1.5", "1 S"), ('00 00 0 0 1 0 10000 "A', "1 S"),
                                ("1 1 0 0 1 0 2 1 -11 5", "1 S"), ("760 1", "1 S"), ("750 1", "1 S")],
            # 15000 is read as a command row since Issue #104 (samples sk43, sk54); other numbers are not
            "unknown_control_code": [("15001", "1 S"), ("14000", "1 S"), ("111 01 0 0 1 0", "1 S"), ("07 01 0 0 1 0", "1 S"),
                                     ("01 11 0 0 1 0", "1 S"), ("400 01 0 0 1 0", "1 S"),
                                     ("20000 00 0 0 1 0", "1 S"), ("01 101 0 0 1 0", "1 S"),
                                     ("01 111 0 0 0 360 0 0 -11 e 2", "1 S"), ("01 300 0 0 0 360 0 0 -11 e 2", "1 S"),
                                     ("01 300 0 0 0 0 30000 2", "1 S"), ('20300 00 0 0 1 0 10000 1 "A', "1 S"),
                                     ('23000 00 0 0 1 0 10000 1 "A', "1 S"), ('20007 00 0 0 1 0 10000 1 "A', "1 S"),
                                     ("329 01 0 0 1 0", "1 S"), ("10 00 0 0 0 360 0 0 -11 e 2", "1 S"),
                                     ("00 20 0 0 0 360 0 0 -11 e 2", "1 S"), ("20 10 0 0 0 0 30000 2", "1 S"),
                                     ("110 00 0 0 0 360 0 0 -11 e 2", "1 S")],
        }
        for code, items in cases.items():
            for rows, header in items:
                s = self.one(rows, header=header)
                self.assertIn(code, {c for c, _ in s.reasons}, (rows, header))
                self.assertFalse(s.readable)
        for rows in ("01 01 0 0 10 0 10 0 -1 b1 0 0 0 0 -1", "01 01 0 0 0 360 10 0 -1 b6 4 1.0 0 -1 -1",
                     "01 01 0 0 10 0 10 0 -1 a1 0 5 0 5 12632256 note", "1 300 0 0 1 0", "1 318 0 0 1 0",
                     "01 01 0 0 1 0 2 1 -11 bed", '25006 06 0 0 1 0 10000 1 "A', '21001 00 0 0 1 0 10000 1 "A',
                     "01 01 0 0 1 0 bed"):
            s = self.one(rows)
            self.assertTrue(s.readable, (rows, s.reasons))
        self.assertEqual(self.one("01 01 0 0 1 0 2 1 -11 bed").rows[0].note, "bed")
        # two or three hexadecimal letters where the layer may be: a layer or a note, not guessed
        for rows in ("01 01 0 0 1 0 2 1 bed", "01 01 0 0 1 0 2 1 ABC", "01 01 0 0 0 0 30000 2 FF"):
            self.assertEqual([c for c, _ in self.one(rows).reasons], ["unexplained_row"], rows)
        # values after a full-width space are not taken for a note
        self.assertFalse(self.one("1 1 0 0 1 0　2 1 -11").readable)
        self.assertFalse(self.one("01 01 0 0 1 0 2 1 -11　　5 note").readable)
        # a full-width space may only start the note; values joined by it are not read
        self.assertFalse(self.one("1　1　0　0　1　0").readable)
        row = self.one("110 01 12 0 5 0　　note").rows[0]
        self.assertEqual((row.fields, row.note), (("12", "0", "5", "0"), "note"))
        self.assertFalse(self.one("01 01 0 0 1 0　5").readable)
        self.assertEqual(self.one("01 01 0 0 1 0 2 1 1F").rows[0].fields[-1], "1F")
        self.assertEqual(set(LINE_SYMBOL_REASONS), {
            "instruction_count", "missing_name", "unexplained_row", "unknown_control_code", "separator_value",
            "possible_missing_separator", "no_separator", "number_uncertain", "too_many_parts"})

    def test_structure_reasons_and_counts(self):
        f = self.write("\n".join([
            "memo outside", "#G1", "3", "999 ←区切り",
            "1 A", "01 01 0 0 1 0", "# comment inside", "999 note",
            "# comment between", "",
            "0 300 B", "01 01 0 0 1 0", "998",
            "#G2 second", "1", "999",
            "1 C", "01 01 0 0 1 0",
            "#G3", "1", "999",
            "1 D", *["01 01 0 0 1 0"] * 61, "999",
        ]) + "\n\x1a\n")
        g1, g2, g3 = f.groups
        self.assertEqual(f.unexplained_lines, (1, 85))
        self.assertEqual((g1.name, g1.declared_count, g1.count_differs, len(g1.symbols)), ("G1", 3, True, 2))
        a, b = g1.symbols
        self.assertEqual((a.readable, a.comment_lines, a.separator), (True, 1, 999))
        self.assertEqual((b.number, b.instruction_count, b.name, b.separator, b.readable), (2, 0, "300 B", 998, True))
        self.assertEqual(g2.name, "G2 second")
        self.assertEqual([c for c, _ in g2.symbols[0].reasons], ["no_separator"])
        self.assertEqual([c for c, _ in g3.symbols[0].reasons], ["too_many_parts"])
        self.assertEqual(g3.symbols[0].number, 1)
        summary = f.summary()
        self.assertEqual((summary["symbols"], summary["readable"], summary["count_differs_groups"],
                          summary["unexplained_lines"]), (4, 2, 1, 2))
        self.assertEqual(summary["unreadable_reasons"], {"no_separator": 1, "too_many_parts": 1})
        self.assertEqual(f.as_dict()["groups"][0]["count_differs_note"], COUNT_DIFFERS_NOTE)
        self.assertIsNone(f.as_dict()["groups"][1]["count_differs_note"])

    def test_command_15000_and_symbols_after_a_decimal_count(self):
        # Issue #104: 15000 is a command row (sk43, sk54); a symbol whose instruction count is a
        # decimal is still one symbol, so the numbers after it are certain (sk53)
        s = self.one("15000\n00 00 0 0 1 0")
        self.assertTrue(s.readable)
        self.assertEqual([(r.kind, r.code1) for r in s.rows], [("command", 15000), ("line", 0)])
        f = self.write("\n".join(["#G", "3", "999", "1.5 A", "00 00 0 0 1 0", "999", "1 B", "10000 3", "999",
                                  "1 C", "00 00 0 0 1 0", "999"]) + "\n")
        a, b, c = f.groups[0].symbols
        self.assertEqual([x for x, _ in a.reasons], ["instruction_count"])
        self.assertEqual([(s.number, s.readable) for s in (b, c)], [(2, True), (3, True)])
        # another unread count (no number) still makes the later numbers uncertain
        f = self.write("\n".join(["#G", "2", "999", "A", "00 00 0 0 1 0", "999", "1 B", "999"]) + "\n")
        self.assertEqual([x for x, _ in f.groups[0].symbols[1].reasons], ["number_uncertain"])

    def test_decimals_and_codes_jw_cad_drew(self):
        # Issue #104, 104-s8e: the instruction count 1.1 is 1 (u14), the next symbol 4.1 is the 4th (u15), and the
        # line codes 111 10, 111 11 (u12) and 101 21 (u13) are read; the rows keep what the file has
        s = self.one("10000 4.1\n00 00 0 0 1 0", "1.1 S")
        self.assertEqual((s.readable, s.instruction_count, s.rows[0].fields), (True, 1, ("4.1",)))
        s = self.one("110 01 -9 0 -3 0\n111 10 3 0 9 0\n111 11 -1 0 1 0\n101 21 0 2 0 6")
        self.assertEqual([(r.code1, r.code2) for r in s.rows], [(110, 1), (111, 10), (111, 11), (101, 21)])
        self.assertTrue(s.readable)
        # other decimals, 1.1 with a pointed line, and other rows with the codes 11 and 21 stay unread
        for rows, header in (("00 00 0 0 1 0", "1.0 S"), ("00 00 0 0 1 0", "1.10 S"), ("00 00 0 0 1 0", "1.5 S"),
                             ("00 00 0 0 1 0", "0.1 S"), ("00 00 0 0 1 0", "2.1 S"), ("110 10 -9 0 9 0", "1.1 S"),
                             ("10 01 -9 0 -3 0", "1.1 S"), ("202 20 0 1 0 9", "1.1 S")):
            with self.subTest(rows=rows, header=header):
                self.assertEqual([x for x, _ in self.one(rows, header).reasons], ["instruction_count"])
        for row in ("10000 4.2", "10000 4.10", "10000 .1", "10000 4.", "10000 0.1", "10000 04.1", "10000 -4.1"):
            with self.subTest(row=row):
                self.assertEqual([x for x, _ in self.one(row + "\n00 00 0 0 1 0").reasons], ["unexplained_row"])
        for row in ("11 10 3 0 9 0", "111 01 3 0 9 0", "110 11 3 0 9 0", "111 21 3 0 9 0", "101 11 3 0 9 0",
                    "211 10 3 0 9 0", "201 21 0 2 0 6", "101 22 0 2 0 6", "1 21 0 2 0 6",
                    "111 11 0 0 0 360 0 0 -11 e 2"):
            with self.subTest(row=row):
                self.assertEqual([x for x, _ in self.one(row).reasons], ["unknown_control_code"])

    def test_numbers_after_a_possible_shift_are_uncertain(self):
        def group(*lines):
            return self.write("\n".join(["#G", "9", "999", *lines]) + "\n").groups[0].symbols
        # a missing separator: the next header is read inside the symbol
        a, c = group("1 A", "1 1 0 0 1 0", "1 B", "1 1 0 0 1 0", "999", "1 C", "10000 2", "999")
        self.assertEqual([x for x, _ in a.reasons], ["possible_missing_separator"])
        self.assertEqual((c.number, [x for x, _ in c.reasons]), (2, ["number_uncertain"]))
        # a memo line between symbols is read as a header, and later numbers are uncertain
        m, b, c = group("memo text", "1 1 0 0 1 0", "999", "1 B", "1 1 0 0 1 0", "999", "1 C", "999")
        self.assertEqual({x for x, _ in m.reasons}, {"instruction_count"})
        self.assertEqual({x for x, _ in b.reasons}, {"number_uncertain"})
        self.assertEqual(c.number, 3)
        # the separator with a number after it (section 1-5, "99*") ends the symbol but is not read
        a, b = group("1 A", "1 1 0 0 1 0", "999 0.5", "1 B", "1 1 0 0 1 0", "999")
        self.assertEqual(([x for x, _ in a.reasons], a.separator), (["separator_value"], 999))
        self.assertTrue(b.readable)
        a, b = group("1 A", "1 1 0 0 1 0", "999 0.5倍", "1 B", "999")
        self.assertEqual([x for x, _ in a.reasons], ["separator_value"])
        # a missing separator before a header whose name starts with a number, or whose count is a decimal
        for header in ("1 300 角", "1.5 B", "1 a b c d e"):
            a, c = group("1 A", "1 1 0 0 1 0", header, "1 1 0 0 1 0", "999", "1 C", "999")
            self.assertEqual([x for x, _ in a.reasons], ["possible_missing_separator"], header)
            self.assertEqual([x for x, _ in c.reasons], ["number_uncertain"], header)
        # a short control row that is wrong is not taken for a header
        a, b = group("1 A", "760 1", "999", "1 B", "999")
        self.assertEqual(([x for x, _ in a.reasons], b.readable), (["unexplained_row"], True))
        # a comment before a symbol without rows does not make a group (the count line takes no note)
        f = self.write("\n".join(["#G", "3", "999", "1 A", "1 1 0 0 1 0", "999", "# memo", "1 B", "999",
                                  "1 C", "10000 2", "999"]) + "\n")
        self.assertEqual([(s.number, s.name, s.readable) for s in f.symbols()],
                         [(1, "A", True), (2, "B", True), (3, "C", True)])
        # a full-width space at the start of a line: not a group, and the header's count is not read
        f = self.write("\n".join(["#G", "1", "999", "　1 A", "999", "1 B", "999", "　#H", "1", "999"]) + "\n")
        a, b, h = f.groups[0].symbols
        self.assertEqual(([x for x, _ in a.reasons], a.name), (["instruction_count"], "1 A"))
        self.assertEqual(h.name, "#H")
        self.assertEqual(self.write("# G\n1\n999\n1 A\n999\n").groups[0].name, "G")
        self.assertEqual([x for x, _ in b.reasons], ["number_uncertain"])
        self.assertEqual(len(f.groups), 1)

    def test_large_files_and_many_comments(self):
        path = self.folder / "JW_OPT4.DAT"
        with open(path, "wb") as f:
            f.truncate(16 * 1024 * 1024 + 1)
        with self.assertRaisesRegex(ValueError, "too large"):
            LineSymbolFile.open(path)
        import time
        start = time.perf_counter()
        f = self.write("#G\n1\n999\n1 A\n" + "#c\n" * 40000 + "1 1 0 0 1 0\n999\n")
        self.assertLess(time.perf_counter() - start, 5)
        self.assertEqual(f.symbols()[0].comment_lines, 40000)

    def test_document_example_runs(self):
        code, draw = re.findall(r"```python\n(.*?)\n```", DOC.read_text(encoding="utf-8"), re.S)
        namespace = {"data_path": FIXTURE, "drawing_path": FIXTURE.parent / "sk00_moto.jww",
                     "out_path": self.folder / "out.jww"}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            exec(compile(draw, str(DOC), "exec"), namespace)
        self.assertEqual(out.getvalue().strip(), "(0, 1, 2, 3, 4, 5) 0 None")
        self.assertTrue((self.folder / "out.jww").is_file())
        (self.folder / "symbols").mkdir()
        (self.folder / "symbols" / "JW_OPT4.DAT").write_bytes(FIXTURE.read_bytes())
        namespace = {"folder": self.folder / "symbols"}
        with contextlib.redirect_stdout(io.StringIO()) as out:
            exec(compile(code, str(DOC), "exec"), namespace)
        self.assertIn("'readable': 2", out.getvalue())
        self.assertEqual(namespace["readable"], ["TEST1", "TEST2"])


if __name__ == "__main__":
    unittest.main()
