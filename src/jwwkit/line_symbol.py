"""Read-only line-symbol data (JW_OPT4*.DAT) used by Jw_cad's 線記号変形.

The rules follow the explanation that Jw_cad ships inside its own JW_OPT4.DAT
("データの説明" sections 1-10).  Rows written in a way the explanation does not
describe are not guessed: the symbol is returned as unreadable, with reasons.
Reading never writes anything.  draw_line_symbol draws one symbol into an
open drawing, only in the forms the owner's samples drawn in Jw_cad confirmed
(Issue #98 stage 3b); it never changes the data file.
"""
from dataclasses import dataclass, replace
from pathlib import Path
import math
import numbers
import re

from .model.text_metrics import text_advance, text_endpoint

__all__ = [
    "LINE_SYMBOL_REASONS", "LineSymbol", "LineSymbolDrawing", "LineSymbolFile", "LineSymbolGroup", "LineSymbolRow",
    "draw_line_symbol", "list_line_symbol_files",
]

MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_PARTS = 60  # section 1-4: parts beyond 60 in one symbol are ignored by Jw_cad

#: Reason codes for unreadable symbols, with a short Japanese description.
LINE_SYMBOL_REASONS = {
    "instruction_count": "指示回数が 0・1・2・10 の整数ではない（0・1・10 は説明、2 は付いてくるデータにある値）",
    "missing_name": "見出しの行に、データ名がない",
    "unexplained_row": "説明にない書き方の行がある",
    "unknown_control_code": "説明にない制御コードがある",
    "separator_value": "区切りの行の後ろに数がある（説明の「99* の後に数値」の書き方がはっきりしないため読まない）",
    "possible_missing_separator": "見出しのような行が記号の中にある（区切りの行が抜けているかもしれない）",
    "no_separator": "区切りの行（990〜999）がないまま、グループかファイルが終わった",
    "number_uncertain": "同じグループの前の記号で、記号の数え方がずれたかもしれない（番号が確かでない）",
    "too_many_parts": "線・円・文字などの部材が 60 を超える（Jw_cad は 60 を超える部材を無視する）",
}

#: Note attached to groups whose declared count differs from the symbols found.
COUNT_DIFFERS_NOTE = "データ数と記号の数が違う。Jw_cad に付いてくるデータにもあり、Jw_cad はそのデータを使えている。"

_FILE_NAME = re.compile(r"JW_OPT4([B-Z]?)\.DAT", re.IGNORECASE)
_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)")
_INTEGER = re.compile(r"\d+")
_SEPARATOR = re.compile(r"99\d")
# Layer: one hexadecimal digit, or up to three characters with at least one digit
# (JW_OPT1 explanation: 0-F, two or three hexadecimal digits, -1 / -11 for the writing layer).
_LAYER = re.compile(r"-?[0-9A-Fa-f]|-?(?=[0-9A-Fa-f]{0,2}\d)[0-9A-Fa-f]{2,3}")
# Two or three hexadecimal letters could be a layer (JW_OPT1) or a note.
_HEX_WORD = re.compile(r"-?[0-9A-Fa-f]{2,3}")
_SOLID = re.compile(r"[ab]\d+")
_WORDS = re.compile(r"[ \t\u3000]+")
_SPACES = re.compile(r"[ \t]+")
_BASES = {0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 20}
_NO_POINTED = _BASES - {10, 20}  # sections 3 and 6 do not describe 10 and 20
_CIRCLE_CODE2 = _NO_POINTED | {11, 12, 13, 14}  # section 3-9: 1* in code (2) reverses arcs
# Line codes the explanation does not have: Jw_cad drew 111 10 and 111 11 as 101 10 and 101 01 (104-s8e u12),
# and 101 21 as 101 01 (u13).  Other rows with the codes 11 and 21 stay unread.
_UNEXPLAINED_LINES = {(111, 10): (101, 10), (111, 11): (101, 1), (101, 21): (101, 1)}
# Section 10 lists 11400 and 12930.  15000 is not listed there, but the owner's samples
# (Issue #104: sk43 at the end of a symbol, sk54 at the start) drew the other rows as usual.
_COMMANDS = {"11400", "12930", "15000"}
_CONTROL_HEAD = re.compile(r"500|700|800|75[01]|76[0-8]|10000|11400|12930|15000")
_DECIMAL = re.compile(r"\d+\.\d+")
# Two values Jw_cad read as the whole number before the point, as the samples wrote them (104-s8e):
# the instruction count 1.1 (u14) and the next symbol 4.1 (u15; any number from 1 with .1, as the number only
# names a symbol and the data has others).  Other decimals stay unread.
_COUNT_AS_ONE = "1.1"
_NEXT_TENTH = re.compile(r"[1-9]\d*\.1")
_SHIFTING = {"possible_missing_separator", "no_separator"}


@dataclass(frozen=True)
class LineSymbolRow:
    """One row of a symbol, as written.  Coordinates stay text (paper mm)."""

    line: int
    kind: str
    code1: int
    code2: int | None
    fields: tuple[str, ...]
    text: str | None
    note: str | None
    raw: str


@dataclass(frozen=True)
class LineSymbol:
    """One symbol.  ``number`` counts from 1 inside its group (section 9)."""

    number: int
    line: int
    instruction_count: int | None
    name: str
    separator: int | None
    rows: tuple[LineSymbolRow, ...]
    comment_lines: int
    reasons: tuple[tuple[str, int], ...]

    @property
    def readable(self) -> bool:
        return not self.reasons


@dataclass(frozen=True)
class LineSymbolGroup:
    name: str
    line: int
    declared_count: int
    symbols: tuple[LineSymbol, ...]

    @property
    def count_differs(self) -> bool:
        return self.declared_count != len(self.symbols)


class LineSymbolFile:
    """A JW_OPT4.DAT or JW_OPT4B.DAT ... JW_OPT4Z.DAT file, read only."""

    def __init__(self, path, groups, unexplained_lines, size):
        self.path = path
        self.groups = groups
        self.unexplained_lines = unexplained_lines
        self.size = size

    @classmethod
    def open(cls, path):
        """Read one file.  Names that Jw_cad does not read, files over 16 MiB
        and bytes that are not Shift_JIS (cp932) are refused."""
        path = Path(path)
        if not _FILE_NAME.fullmatch(path.name):
            raise ValueError("Jw_cad reads line-symbol data only from JW_OPT4.DAT and JW_OPT4B.DAT to JW_OPT4Z.DAT")
        if path.stat().st_size > MAX_FILE_BYTES:
            raise ValueError("Line-symbol file is too large")
        raw = path.read_bytes()
        try:
            text = raw.decode("cp932")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Line-symbol file is not valid Shift_JIS (cp932) at byte {exc.start}") from None
        groups, outside = _Parser(text.splitlines()).parse()
        return cls(path, groups, outside, len(raw))

    @property
    def letter(self) -> str:
        """A for JW_OPT4.DAT, otherwise the letter after JW_OPT4."""
        return (_FILE_NAME.fullmatch(self.path.name).group(1) or "A").upper()

    def symbols(self):
        return [s for g in self.groups for s in g.symbols]

    def summary(self) -> dict:
        """Counts only: no names, text or coordinates."""
        reasons, rows = {}, {}
        symbols = self.symbols()
        for s in symbols:
            for code in sorted({r for r, _ in s.reasons}):
                reasons[code] = reasons.get(code, 0) + 1
            for r in s.rows:
                rows[r.kind] = rows.get(r.kind, 0) + 1
        return {
            "letter": self.letter, "bytes": self.size, "groups": len(self.groups), "symbols": len(symbols),
            "readable": sum(s.readable for s in symbols), "unreadable": sum(not s.readable for s in symbols),
            "unreadable_reasons": dict(sorted(reasons.items())),
            "count_differs_groups": sum(g.count_differs for g in self.groups),
            "unexplained_lines": len(self.unexplained_lines),
            "rows": dict(sorted(rows.items())),
        }

    def as_dict(self) -> dict:
        """Everything as plain values (contains the data's names and text)."""
        def row(r):
            return {"line": r.line, "kind": r.kind, "code1": r.code1, "code2": r.code2,
                    "fields": list(r.fields), "text": r.text, "note": r.note, "raw": r.raw}
        return {"file": self.path.name, "letter": self.letter, "unexplained_lines": list(self.unexplained_lines),
                "groups": [{"name": g.name, "line": g.line, "declared_count": g.declared_count,
                            "count_differs": g.count_differs,
                            "count_differs_note": COUNT_DIFFERS_NOTE if g.count_differs else None,
                            "symbols": [{"number": s.number, "line": s.line, "instruction_count": s.instruction_count,
                                         "name": s.name, "separator": s.separator, "readable": s.readable,
                                         "reasons": [{"code": c, "line": n} for c, n in s.reasons],
                                         "comment_lines": s.comment_lines, "rows": [row(r) for r in s.rows]}
                                        for s in g.symbols]}
                           for g in self.groups]}


def list_line_symbol_files(folder):
    """Files Jw_cad would read as line-symbol data in one folder, in order
    JW_OPT4.DAT, JW_OPT4B.DAT ... JW_OPT4Z.DAT.  Subfolders are not searched."""
    found = {}
    for p in Path(folder).iterdir():
        m = _FILE_NAME.fullmatch(p.name)
        if m and p.is_file():
            letter = (m.group(1) or "A").upper()
            if letter in found:
                raise ValueError("Two files in the folder differ only in letter case: " + letter)
            found[letter] = p
    return [found[k] for k in sorted(found)]


def _tokens(line):
    """Values are separated by half-width spaces and tabs only.  A full-width
    space (U+3000) may only start the note after the values, as in bundled
    data: everything from the first one is kept as a single last token."""
    head, sep, tail = line.partition("\u3000")
    tokens = [t for t in _SPACES.split(head.strip(" \t")) if t]
    tail = tail.strip(" \t\u3000")
    if sep and tail:
        tokens.append(tail)
    return tokens


def _note(tokens):
    """Text written after a row's values.  The explanation writes notes that
    way itself (section 6 example, section 10 list); the first word of a note
    must not be a number, so that a value is never taken for a note.  A group's
    count line takes no note (see _Parser.is_group_header)."""
    if tokens and _NUMBER.fullmatch(_WORDS.split(tokens[0].strip(" \t\u3000"), 1)[0]):
        return False
    return " ".join(tokens) or None


def _separator(tokens):
    """None if not a separator line, else (value, has_number_after)."""
    if not tokens or not _SEPARATOR.fullmatch(tokens[0]):
        return None
    if len(tokens) > 1 and _NUMBER.match(tokens[1]):
        return int(tokens[0]), True
    return (int(tokens[0]), False) if _note(tokens[1:]) is not False else None


class _Parser:
    def __init__(self, lines):
        self.lines = lines
        self.tok = [_tokens(l) for l in lines]
        self.nonblank = [i for i, t in enumerate(self.tok) if t]
        # An end-of-file mark (0x1A) alone on the last line is not data; it is
        # reported with the other lines outside groups.
        self.eof_mark = None
        if self.nonblank and self.tok[self.nonblank[-1]] == ["\x1a"]:
            self.eof_mark = self.nonblank.pop() + 1
            self.tok[self.eof_mark - 1] = []
        self.next = {a: b for a, b in zip(self.nonblank, self.nonblank[1:])}

    def is_hash(self, i):
        """A line starting with '#' (half-width spaces and tabs before it allowed)."""
        return bool(self.tok[i]) and self.lines[i].lstrip(" \t").startswith("#")

    def is_group_header(self, i):
        """A '#' line, then a count line (one integer, nothing after it), then a
        separator line (section 1)."""
        if not self.is_hash(i):
            return False
        j = self.next.get(i)
        k = self.next.get(j) if j is not None else None
        if k is None:
            return False
        count, sep = self.tok[j], self.tok[k]
        return (len(count) == 1 and _INTEGER.fullmatch(count[0]) is not None
                and _separator(sep) is not None and not _separator(sep)[1])

    def parse(self):
        groups, outside = [], []
        i, n = 0, len(self.lines)
        while i < n:
            if not self.tok[i]:
                i += 1
            elif self.is_group_header(i):
                group, i = self.group(i)
                groups.append(group)
            else:
                if not self.is_hash(i):
                    outside.append(i + 1)
                i += 1
        if self.eof_mark is not None:
            outside.append(self.eof_mark)
        return tuple(groups), tuple(outside)

    def group(self, i):
        name_line = i
        name = self.lines[i].strip(" \t")[1:].strip(" \t\u3000")
        j = self.next[i]
        declared = int(self.tok[j][0])
        i = self.next[j] + 1  # past the separator after the count
        symbols, uncertain_from = [], None
        while i < len(self.lines):
            if not self.tok[i]:
                i += 1
                continue
            if self.is_group_header(i):
                break
            if self.is_hash(i):
                i += 1
                continue
            # The first other line after a separator is the symbol's header (section 1).
            i_start = i
            symbol, i = self.symbol(i, len(symbols) + 1, uncertain_from)
            symbols.append(symbol)
            # A symbol whose instruction count is a decimal still counts as one symbol
            # (Issue #104, sample sk53); other unread counts may be a shifted header.
            if uncertain_from is None and ({c for c, _ in symbol.reasons} & _SHIFTING
                                           or (symbol.instruction_count is None
                                               and not _DECIMAL.fullmatch(self.tok[i_start][0]))):
                uncertain_from = symbol.line
        return LineSymbolGroup(name, name_line + 1, declared, tuple(symbols)), i

    def symbol(self, i, number, uncertain_from):
        start = i + 1
        first = self.tok[i][0]
        stripped = self.lines[i].strip(" \t")
        if stripped.startswith(first):
            name = stripped[len(first):].strip(" \t\u3000")
        else:  # the line starts with a full-width space: the count is not read
            first, name = "", stripped.strip(" \t\u3000")
        reasons = []
        if uncertain_from is not None:
            reasons.append(("number_uncertain", uncertain_from))
        count = int(first) if _INTEGER.fullmatch(first) else 1 if first == _COUNT_AS_ONE else None
        if count not in (0, 1, 2, 10):
            reasons.append(("instruction_count", start))
        if not name:
            reasons.append(("missing_name", start))
        rows, comments, separator = [], 0, None
        i += 1
        while i < len(self.lines):
            t = self.tok[i]
            if not t:
                i += 1
                continue
            if self.is_group_header(i):
                break
            if self.is_hash(i):
                comments += 1
                i += 1
                continue
            sep = _separator(t)
            if sep is not None:
                separator = sep[0]
                if sep[1]:
                    reasons.append(("separator_value", i + 1))
                i += 1
                break
            parsed = _parse_row(t, self.lines[i].rstrip(), i + 1)
            if isinstance(parsed, str):
                # Drawn rows have at least six values; a shorter row that is no
                # control row may be the next symbol's header.
                # A row starting with an integer and then a word that is no number
                # (a name with many words) may be a header too.
                looks_like_header = parsed == "unexplained_row" and not _CONTROL_HEAD.fullmatch(t[0]) and (
                    len(t) < 6 or (_INTEGER.fullmatch(t[0]) and not _NUMBER.fullmatch(t[1])))
                reasons.append(("possible_missing_separator" if looks_like_header else parsed, i + 1))
            else:
                rows.append(parsed)
            i += 1
        if first == _COUNT_AS_ONE and any(r.kind == "line" and {r.code1 % 100, r.code2} & {10, 20} for r in rows):
            # u14 was a placed symbol; with a pointed line, 1.1 was not checked
            count = None
            reasons.append(("instruction_count", start))
        if separator is None:
            reasons.append(("no_separator", start))
        if sum(r.kind not in _CONTROL_KINDS for r in rows) > MAX_PARTS:
            reasons.append(("too_many_parts", start))
        return LineSymbol(number, start, count, name, separator, tuple(rows), comments, tuple(reasons)), i


_CONTROL_KINDS = {"origin_shift", "scale", "real_size", "mouse_scale", "next_symbol", "command"}


def _code(token):
    return int(token) if _INTEGER.fullmatch(token) else None


def _text_relative(value):
    """300 family (sections 2-10, 3-13, 6-1): tens 0-2, ones 0-8."""
    return 300 <= value < 330 and (value // 10) % 10 in (0, 1, 2) and value % 10 <= 8


def _valid_codes(kind, code1, code2):
    """Control-code families the explanation describes, per row kind.

    Code (1): two digits (sections 2-3), 1xx / 2xx (section 4, code (1) only),
    the 300 family.  Text code (1) may also have five digits 2xxxx (section 5:
    the ten-thousands digit 2 marks text input; the thousands digit 0/1/2/5/6
    selects input, change, skip and the two NULL-stops; the last two digits
    keep the ordinary codes, as section 5-2 says text uses the line codes).
    Code (2): two digits; lines, solids and texts also the 300 family
    (section 2-10); circles also 1* (section 3-9); points the same as code (1)'s
    two-digit form (section 6)."""
    if code1 is None or code2 is None:
        return False
    bases = _NO_POINTED if kind in ("circle", "point") else _BASES
    ok1 = (code1 in bases or (100 <= code1 < 300 and code1 % 100 in bases) or _text_relative(code1)
           or (kind == "text" and 20000 <= code1 < 27000 and (code1 // 1000) % 10 in (0, 1, 2, 5, 6)
               and (code1 // 100) % 10 == 0 and code1 % 100 in _BASES))
    if kind == "circle":
        ok2 = code2 in _CIRCLE_CODE2
    elif kind == "point":
        ok2 = code2 in _NO_POINTED
    else:
        ok2 = code2 in _BASES or _text_relative(code2)
    return ok1 and ok2


def _numbers(tokens):
    return all(_NUMBER.fullmatch(t) for t in tokens)


def _row(kind, line, code1, code2, fields, note, raw, text=None):
    return LineSymbolRow(line, kind, code1, code2, tuple(fields), text, note, raw)


def _control(kind, t, raw, line, values):
    head, note = t[1:1 + values], _note(t[1 + values:])
    if len(head) != values or not _numbers(head) or note is False:
        return "unexplained_row"
    return _row(kind, line, int(t[0]), None, head, note, raw)


def _parse_row(t, raw, line):
    c = t[0]
    if c == "500":
        return _control("origin_shift", t, raw, line, 2)
    if c == "700":
        return _control("scale", t, raw, line, 1)
    if c == "800":
        return _control("real_size", t, raw, line, 1)
    if c in ("750", "751"):
        return _control("mouse_scale", t, raw, line, 0)
    if re.fullmatch(r"76[0-8]", c):
        return _control("mouse_scale", t, raw, line, 2)
    if c == "10000":
        row = _control("next_symbol", t, raw, line, 1)
        if isinstance(row, LineSymbolRow) and not (_INTEGER.fullmatch(row.fields[0]) or _NEXT_TENTH.fullmatch(row.fields[0])):
            return "unexplained_row"
        return row
    if c in _COMMANDS:
        return _control("command", t, raw, line, 0)
    if re.fullmatch(r"1[1-9]\d{3}", c):
        return "unknown_control_code"
    if len(t) < 6 or not _numbers(t[2:6]):
        return "unexplained_row"
    code1, code2 = _code(t[0]), _code(t[1])
    if code1 is None or code2 is None:
        return "unexplained_row"
    rest = t[6:]
    # section 5: text rows (everything after the first double quote is the text)
    if rest and rest[0] == "10000":
        quote = next((k for k, x in enumerate(t) if x.startswith('"')), None)
        if quote not in (8, 9) or not _INTEGER.fullmatch(t[7]) or (quote == 9 and not _LAYER.fullmatch(t[8])):
            return "unexplained_row"
        if not _valid_codes("text", code1, code2):
            return "unknown_control_code"
        return _row("text", line, code1, code2, t[2:quote], None, raw, raw[raw.index('"') + 1:])
    # section 6: points (layer may be left out) and point markers
    if rest and re.fullmatch(r"3000[0-3]", rest[0]):
        if not _valid_codes("point", code1, code2):
            return "unknown_control_code"
        if len(t) >= 11 and t[9] == "c":
            note = _note(t[11:])
            ok = _INTEGER.fullmatch(t[7]) and _LAYER.fullmatch(t[8]) and re.fullmatch(r"-?\d+", t[10])
            if ok and note is not False:
                return _row("point_marker", line, code1, code2, t[2:11], note, raw)
            return "unexplained_row"
        if len(t) == 7 and rest[0] == "30000":  # no point kind value after 30000 (104-s8c q06)
            return _row("point", line, code1, code2, t[2:7], None, raw)
        if len(t) >= 8 and _INTEGER.fullmatch(t[7]):
            n = 9 if len(t) >= 9 and _LAYER.fullmatch(t[8]) else 8
            note = _note(t[n:])
            if note is not False and not (n == 8 and len(t) > 8 and _HEX_WORD.fullmatch(t[8])):
                return _row("point", line, code1, code2, t[2:n], note, raw)
        return "unexplained_row"
    # section 3: circles and arcs; a negative radius and a flatness make an ellipse
    if len(rest) >= 4 and rest[3] in ("e", "E"):
        if not _valid_codes("circle", code1, code2):
            return "unknown_control_code"
        if len(t) < 11 or not (_numbers(rest[:2]) and _LAYER.fullmatch(rest[2]) and _NUMBER.fullmatch(t[10])):
            return "unexplained_row"
        if float(t[10]) < 0:
            note = _note(t[12:])
            if len(t) < 12 or not _NUMBER.fullmatch(t[11]) or note is False:
                return "unexplained_row"
            return _row("ellipse", line, code1, code2, t[2:12], note, raw)
        note = _note(t[11:])
        if float(t[10]) == 0 or note is False:
            return "unexplained_row"
        return _row("circle", line, code1, code2, t[2:11], note, raw)
    # section 7: solids (codes as for lines)
    if len(rest) >= 4 and _SOLID.fullmatch(rest[3]):
        if rest[3] not in ("a1", "a2", "a3", "a4", "a5", "a6", "a7", "b1", "b5", "b6"):
            return "unexplained_row"
        if not _valid_codes("solid", code1, code2):
            return "unknown_control_code"
        note = _note(t[15:])
        if len(t) >= 15 and _numbers(rest[:2]) and _LAYER.fullmatch(rest[2]) and _numbers(t[10:15]) \
                and note is not False:
            return _row("solid", line, code1, code2, t[2:15], note, raw)
        # a1 without the colour value (15): colour 0 is the writing colour (section 7-1-2).
        # Only the row ending there is read: a word after it could be a note or a colour.
        if len(t) == 14 and rest[3] == "a1" and _numbers(rest[:2]) and _LAYER.fullmatch(rest[2]) \
                and _numbers(t[10:14]):
            return _row("solid", line, code1, code2, t[2:14], None, raw)
        # a2 (circle, radius) and a3 (bow: radius, flatness, tilt, one more) without the colour value
        # (104-s8c q04, q05); likewise only rows ending there.
        size = {"a2": 11, "a3": 14}.get(rest[3])
        if size and len(t) == size and _numbers(rest[:2]) and _LAYER.fullmatch(rest[2]) and _numbers(t[10:size]):
            return _row("solid", line, code1, code2, t[2:size], None, raw)
        return "unexplained_row"
    # sections 2 and 4: lines, optionally with colour and line type, then layer
    if (code1, code2) not in _UNEXPLAINED_LINES and not _valid_codes("line", code1, code2):
        return "unknown_control_code"
    n = 6
    if len(t) >= 8 and _numbers(t[6:8]):
        n = 9 if len(t) >= 9 and _LAYER.fullmatch(t[8]) else 8
    note = _note(t[n:])
    if note is False or (n == 8 and len(t) > 8 and _HEX_WORD.fullmatch(t[8])):
        return "unexplained_row"
    return _row("line", line, code1, code2, t[2:n], note, raw)


# ---------------------------------------------------------------------------
# Drawing one symbol (Issue #98 stages 3b and 3c, Issue #104 stage 2).  Only the forms the owner's samples
# drawn in Jw_cad confirmed are drawn; every other form is refused.


@dataclass(frozen=True)
class LineSymbolDrawing:
    """What draw_line_symbol changed.  added: the indices of the new elements,
    in the order of the symbol's rows.  removed: the index the pointed line had
    before it was cut, or None.  next_symbol: the number (counted from 1 in the
    same group) of the symbol a next-symbol row (10000) names, or None; it is
    not drawn.  command: the number of a command row (15000), or None; it is not
    run, and the other rows are drawn as usual."""
    added: tuple
    removed: object
    next_symbol: object
    command: object = None
    removed_second: object = None  # the index pointed line 2 had, for a symbol on two lines (104-s8b)


_WRITE_KEYS = ("color", "linetype", "layer", "layer_group")
# Control codes of the rows the samples checked, by row kind.
# Placed symbols (no pointed line): 00 and 01 draw alike (sections 2-3 and 2-7);
# rows mixing them were checked with sample sk29.
_PLACED_CODES = {0, 1}
# Pointed-line symbols: 10 01 / 01 10 / 01 01 (sk01-sk04), 110 01 / 101 01 (sk15, sk17),
# 101 10 (sk27) and 110 10 (sk28).
_POINTED_LINES = {(10, 1), (1, 10), (1, 1), (110, 1), (101, 1), (101, 10), (110, 10),
                  (100, 0)}  # 100 00: not turned (sk45), the line's attributes (sk45b)
_POINTED_CIRCLES = {(1, 1), (101, 1), (0, 0), (1, 0)}  # sk18; 101 01 copies the line's attributes (sk46); 01 00 turns as 01 01 (104-s8b q01, q02)
_POINTED_TEXT = {(1, 1), (0, 0)}     # sk33, sk34
# 00 00 circles and text on a pointed line: moved to the point, not turned with the line
# (#104 stage 8, 104-s8a q01-q03), at the scale 1 only.
_POINTED_UNTURNED = {"circle", "text"}
# Triangle and quadrilateral solids a1 without a colour value (section 7-1): colour 0 is the writing
# colour; A' and B' are offsets along and across side 1 (104-s8a q04-q07).
_SOLID_LAYERS = {"-1", "-11"}
_MIDDLE_MIDDLE = 4           # text reference point 中中 (section 5-3); Jw_cad stores it as 5 (sk21)
# Text reference points (section 5-3: 3 左中, 4 中中, 5 右中) as the part of the text's width
# and height the point is from the lower left corner, and the value Jw_cad stores in the
# drawing (keypad order: 4 左中, 5 中中, 6 右中).  Checked: 中中 (sk21), 左中 and 右中 in
# text input rows of a symbol whose scale the mouse gives (sk77, sk78).
# 中下 (1, stored 2): text 01 01 on a pointed line (104-s8b q12).
# 中下 and 中上 (7, stored 8): also text input 20000 00 of a symbol with the instruction count 0 (104-s8e u06).
_LEFT_MIDDLE, _RIGHT_MIDDLE, _MIDDLE_BOTTOM, _MIDDLE_TOP = 3, 5, 1, 7
_REFERENCES = {_LEFT_MIDDLE: (0.0, 0.5, 4), _MIDDLE_MIDDLE: (0.5, 0.5, 5), _RIGHT_MIDDLE: (1.0, 0.5, 6),
               _MIDDLE_BOTTOM: (0.5, 0.0, 2), _MIDDLE_TOP: (0.5, 1.0, 8)}
# 左中 and 右中: only in text input rows 25006 06 of a symbol whose scale the mouse gives (sk77, sk78)
_SIDE_REFERENCES = frozenset({_LEFT_MIDDLE, _RIGHT_MIDDLE})
# References other than none of placed text (中中, sk21) and of those text input rows; every
# reference here has a row in _REFERENCES, so drawing never meets one it cannot place.
_PLACED_REFERENCES = frozenset({_MIDDLE_MIDDLE})
_MOUSE_REFERENCES = frozenset({0}) | _SIDE_REFERENCES  # none (sk73, sk75), 左中 (sk77), 右中 (sk78)
# Text input (20000) and change (21000) rows: the caller's text replaces the row's (sk41, sk42).
_TEXT_INPUT = {20000, 21000}
_UNDERLINE = (300, 302)  # a line under the text before it (104-s8b q08)
# Symbols whose scale the mouse gives (section 8-2), with the instruction count 0:
# 760 (x and y apart) and 762 (the y scale for both), sk60-sk65 and sk67-sk75.
_MOUSE_SCALES = {760, 762}
_MOUSE_LINES = {(5, 5), (0, 5), (6, 6), (0, 0)}
_MOUSE_TEXT = {(5, 5), (25006, 6)}  # a text row 05 05 (sk65, sk69); text input 25006 06 (sk73, sk75)
_MOUSE_TEXT_INPUT = 25006


def _side_input(row):
    """A text input row 25006 06 with the reference point 左中 or 右中 (sk77, sk78)."""
    return row.code1 == _MOUSE_TEXT_INPUT and int(row.fields[5]) // 100 in _SIDE_REFERENCES


_SHRINK = "^1"  # at the end of a text: evenly narrowed by one byte, half a full-width character (Jw_cad's help)


def _shrunk(row):
    """A text row whose own text ends in ^1, with no other control (104-s8e u05, u13)."""
    return (row.kind == "text" and not _is_input(row) and row.text.endswith(_SHRINK)
            and not set(row.text[:-2]) & set("^%&=$"))  # other controls and embedded texts: not checked


def _advance(content, preset, shrunk):
    """The width of a text; with ^1 at its end, one byte less than without it."""
    if not shrunk:
        return text_advance(content, size_x=preset["size_x"], spacing=preset["spacing"])
    if preset["spacing"] != 0:
        _refuse("text ending in ^1 was checked with a text type without spacing only")
    width = text_advance(content[:-2], size_x=preset["size_x"]) - preset["size_x"] / 2
    if width <= 0:
        _refuse("text ending in ^1 needs two bytes or more before it")
    return width


def _is_input(row):
    return row.code1 in _TEXT_INPUT or row.code1 == _MOUSE_TEXT_INPUT


def _refuse(why):
    raise ValueError("This line symbol is not drawn: " + why)


def _floats(values):
    return [float(v) for v in values]


def draw_line_symbol(doc, symbol, *, point, line_index=None, angle=0.0, scale=(1.0, 1.0), write=None,
                     font_name="ＭＳ ゴシック", texts=(), scale_point=None, from_end=False, second_line=None):
    """Draw one line symbol into an open CadDocument, in paper millimetres.

    Without line_index the symbol is placed at point and turned by angle
    (degrees: Jw_cad's angle box or axis angle).  With line_index the symbol's
    origin goes to point on that line, it follows the line's angle, and the line
    is cut at the inner ends of the rows with control code 10.  write gives the
    colour, line type, layer and layer group of the writing settings (rows with
    two-digit control codes, colour 0, no layer).  texts gives, in row order, the
    text for each text input or change row (20000, 21000); it must match their
    number.  A symbol with the instruction count 0 is placed at point only, with
    angle 0 and no line_index.  scale is (horizontal, vertical), as Jw_cad's scale
    box "x,y"; one number means the same for both.  Different horizontal and
    vertical scales stretch the symbol along its own axes before it is turned:
    a circle becomes an ellipse whose radius is the horizontal one, and on a
    pointed line the cut widens by the horizontal scale.  A negative scale is
    taken only as (-1, 1) or (1, -1), for a placed symbol with angle 0: it
    mirrors the symbol. Pointed 01 01 arcs also support the sampled left-right
    mirror and from_end=True for pointing from the end of a horizontal line.
    With different or negative scales, text, ellipse rows
    and rows 100 00 on a pointed line are refused, and so is a symbol with the
    instruction count 0; arcs are drawn at scale 1 and angle 0, or with
    different scales (also turned).  scale_point
    is, for a symbol whose scale the mouse gives (760, 762), the second point
    Jw_cad asks for, in paper millimetres like point; it must be given for those
    symbols and only for them, with scale (1, 1).  On a pointed line, 00 00
    circles and text are put at point plus their offset, not turned.  A symbol
    with the instruction count 2 takes line_index and, as point, the position
    Jw_cad asks for next: the origin is its foot on the line, and from_end=True
    turns it round (a horizontal line only).  Solids a1 without a colour value
    take the writing colour and line type (104-s8a).  A symbol with the instruction
    count 2 and rows for pointed line 2 (2xx) takes line_index and point (pointed line 1
    and the point given on it) and second_line=(index, point on pointed line 2): the
    origin is where they cross (104-s8b).  A row's text ending in ^1 is narrowed by one byte; text input
    and change rows on a pointed line stay horizontal; with a negative mouse scale, text input rows
    25006 06 keep their side and stay upright (104-s8e).  Nothing is saved."""
    if not isinstance(symbol, LineSymbol):
        raise TypeError("symbol must be a LineSymbol")
    write = dict(dict(color=2, linetype=1, layer=0, layer_group=0), **(write or {}))
    if set(write) != set(_WRITE_KEYS):
        raise ValueError("write takes only " + ", ".join(_WRITE_KEYS))
    point = _floats(point)
    angle = float(angle)
    if isinstance(scale, (tuple, list)):
        scales = scale
    elif isinstance(scale, numbers.Real) and not isinstance(scale, bool):
        scales = [scale, scale]
    else:
        raise ValueError("scale must be one number or two numbers (horizontal, vertical)")
    if len(scales) != 2 or not all(isinstance(v, numbers.Real) and not isinstance(v, bool) for v in scales):
        raise ValueError("scale must be one number or two numbers (horizontal, vertical)")
    scales = _floats(scales)
    if len(point) != 2 or len(scales) != 2 or not all(math.isfinite(v) for v in (*point, angle, *scales)) \
            or 0 in scales:
        raise ValueError("point and angle must be finite, and scale one number or two "
                         "(horizontal, vertical), not 0")
    sx, sy = scales
    scale_rows = [row for row in symbol.rows if row.kind == "scale"]
    if scale_rows and symbol.readable:
        # 104-s8d r01, r02: a first row 700 s in a symbol with the instruction count 0 scales the
        # lines 00 00 after it by s (0.5 and 2), as the scale s of the control bar would
        factor = float(scale_rows[0].fields[0])
        if len(scale_rows) != 1 or symbol.rows[0] is not scale_rows[0] or symbol.instruction_count != 0 \
                or (sx, sy) != (1, 1) or not (0 < factor and math.isfinite(factor)) or scale_rows[0].note or not symbol.rows[1:] \
                or any(row.kind != "line" or (row.code1, row.code2) != (0, 0) or len(row.fields) != 4
                       for row in symbol.rows[1:]):
            _refuse("a scale row 700 was checked as the first row of a symbol with the instruction count 0 with "
                    "lines 00 00 only, at the scale 1 (line %d)" % scale_rows[0].line)
        symbol = replace(symbol, rows=symbol.rows[1:])
        sx = sy = factor
        scales = (sx, sy)
    mirrored = sx < 0 or sy < 0
    if mirrored and sorted(scales) != [-1, 1]:
        _refuse("only the negative scales (-1, 1) and (1, -1) were checked with samples")
    if not isinstance(from_end, bool):
        raise TypeError("from_end must be a bool")
    if from_end and line_index is None:
        _refuse("from_end requires a pointed line")
    if mirrored and angle != 0:
        # -1,1 (sk84) and 1,-1 (sk94): placed symbols with angle 0
        _refuse("a negative scale was checked with placed symbols at angle 0 only")
    if mirrored and line_index is not None and sy < 0:
        # on a pointed line only -1,1 with the arcs of #104 stage 7 (q05, q06); -1,1 is checked
        # against the arc shape in _check_pointed_arc
        _refuse("on a pointed line, only the scale (-1, 1) of a verified pointed arc was checked")
    if (sx != sy or mirrored) and symbol.instruction_count == 0:
        # the samples of different and negative scales had the instruction count 1
        _refuse("different or negative scales were checked with symbols of the instruction count 1 only")
    if not symbol.readable:
        _refuse("it is not readable: " + ", ".join(sorted({c for c, _ in symbol.reasons})))
    if isinstance(texts, str):
        raise TypeError("texts must be a sequence of strings")
    texts = tuple(texts)
    if not all(isinstance(t, str) for t in texts):
        raise TypeError("texts must be a sequence of strings")
    if any(not t or set(t) & set('"\r\n') or t.startswith("$") for t in texts):
        raise ValueError("each text must be one line, not empty, without '\"' and not starting with '$'")
    if symbol.instruction_count not in (0, 1, 2):
        _refuse("only the instruction counts 0, 1 and 2 were checked with samples")
    if second_line is not None or (symbol.instruction_count == 2 and any(
            row.kind == "line" and row.code1 // 100 == 2 for row in symbol.rows)):
        if second_line is None or line_index is None or symbol.instruction_count != 2:
            _refuse("a symbol with rows for pointed line 2 (2xx) needs the instruction count 2, line_index, point "
                    "(on line 1) and second_line=(index, point on line 2), and only it takes second_line")
        if (sx, sy) != (1, 1) or angle != 0 or from_end or texts or scale_point is not None:
            _refuse("a symbol on two pointed lines was checked at the scale 1, angle 0, without from_end, "
                    "texts and scale_point only")
        return _draw_two_lines(doc, symbol, point, line_index, second_line, write)
    if symbol.instruction_count == 2 and line_index is None:
        # 104-s8a q08-q12: pointed line 1, then the position (section 2-2, no 20 row)
        _refuse("a symbol with the instruction count 2 needs the pointed line (line_index) and the position (point)")
    if symbol.instruction_count == 0 and (line_index is not None or angle != 0):
        # sk49, sk50: one left click; the symbol was put at the clicked point, not turned
        _refuse("a symbol with the instruction count 0 is placed at point only, with angle 0")
    plan, next_symbol, whole, command, mouse = _plan(symbol, line_index is not None, angle, (sx, sy))
    if symbol.instruction_count == 2 and from_end and any(
            kind == "line" and (row.code1, row.code2) == (100, 0) for kind, row, _ in plan):
        # 104-s8d r07 placed 100 00 rows along a line drawn left to right only; whether they turn when
        # the symbol is put from the end was not checked
        _refuse("rows 100 00 in a symbol with the instruction count 2 were not checked with from_end")
    if from_end and (any((row.code1, row.code2) in _UNEXPLAINED_LINES for row in symbol.rows if row.kind == "line")
                     or (symbol.instruction_count == 2 and any(kind == "text" for kind, _, _ in plan))):
        _refuse("rows 111 10, 111 11 and 101 21, and text in a symbol with the instruction count 2, were not "
                "checked with from_end")
    if symbol.instruction_count == 2 and next_symbol is not None:
        _refuse("a next-symbol row in a symbol with the instruction count 2 was not checked")
    if line_index is not None and next_symbol is not None and any(kind == "arc" for kind, _, _ in plan):
        _refuse("a next-symbol row with a pointed arc was not checked")
    if (mouse is None) != (scale_point is None):
        raise ValueError("scale_point must be given for a symbol whose scale the mouse gives (760, 762), "
                         "and only for it")
    if mouse is not None:
        scale_point = _floats(scale_point)
        if len(scale_point) != 2 or not all(math.isfinite(v) for v in scale_point):
            raise ValueError("scale_point must be two finite numbers")
        if (sx, sy) != (1, 1):
            _refuse("a symbol whose scale the mouse gives was checked with the scale 1 only")
        mouse = _mouse_scales(mouse, point, scale_point, plan)
    inputs = sum(kind == "text" and _is_input(row) for kind, row, _ in plan)
    if len(texts) != inputs:
        raise ValueError("texts must give %d text(s), one for each text input or change row" % inputs)
    texts = iter(texts)
    if (sx, sy) != (1, 1) and any(kind == "text" for kind, _, _ in plan):
        _refuse("text with a scale other than 1 was not checked with samples")
    if line_index is not None and (type(line_index) is not int or not 0 <= line_index < len(doc.entities)):
        raise ValueError("line_index must be the index of an element in the drawing")
    if line_index is None:
        origin, theta, ends, source = point, math.radians(angle), None, None
    else:
        if angle != 0:
            raise ValueError("a symbol on a pointed line follows the line; angle must be 0")
        origin, theta, ends, source = _pointed(doc, line_index, point, plan, sx, whole, from_end,
                                               symbol.instruction_count == 2)
    cos, sin = math.cos(theta), math.sin(theta)

    def at(x, y):  # stretched along the symbol's own axes, then turned (sk80-sk82, sk84, sk85, sk94-sk96)
        if sx == sy:  # one scale: the sums of the earlier versions, so the values stay the same to the last digit
            return (origin[0] + sx * (x * cos - y * sin), origin[1] + sx * (x * sin + y * cos))
        x, y = sx * x, sy * y
        return (origin[0] + x * cos - y * sin, origin[1] + x * sin + y * cos)

    saved = doc.entities
    try:
        if line_index is not None:
            doc.delete_entity(line_index)
        start = len(doc.entities)
        for kind, row, copy in plan:
            attrs = dict(source) if copy else dict(write)
            f = row.fields
            if kind == "line" and mouse is not None:
                x1, y1, x2, y2 = _floats(f[:4])
                a, b = _mouse_at(mouse, point, row.code1, x1, y1), _mouse_at(mouse, point, row.code2, x2, y2)
                if math.hypot(b[0] - a[0], b[1] - a[1]) <= 1e-9:
                    continue  # Jw_cad does not keep lines that the scale made 0 long (sk61, sk64)
                doc.add_line(a, b, layer_group=attrs.pop("layer_group"), **attrs)
            elif kind == "line" and (row.code1, row.code2) == _UNDERLINE:
                x1, y1, x2, y2 = _floats(f[:4])
                (lx, ly), width = last_text
                _own_values(attrs, f[4], f[5])
                doc.add_line((lx + x1, ly + y1), (lx + width + x2, ly + y2),
                             layer_group=attrs.pop("layer_group"), **attrs)
            elif kind == "line":
                x1, y1, x2, y2 = _floats(f[:4])
                a, b = at(x1, y1), at(x2, y2)
                if line_index is not None and (row.code1, row.code2) == (100, 0):
                    # 100 00 on a pointed line: moved to the point, not turned with the line (sk45);
                    # _plan lets it through with one scale for both only
                    a = (origin[0] + sx * x1, origin[1] + sy * y1)
                    b = (origin[0] + sx * x2, origin[1] + sy * y2)
                if row.code1 % 100 == 10:
                    a = ends[0]
                if row.code2 == 10:
                    b = ends[1]
                if len(f) == 6:  # own colour and line type, writing layer (sk32)
                    _own_values(attrs, f[4], f[5])
                doc.add_line(a, b, layer_group=attrs.pop("layer_group"), **attrs)
            elif kind == "arc":  # as written, placed (sk48); stretched and mirrored (sk82, sk84-sk85, sk94, sk96)
                x, y = _floats(f[:2])
                _own_values(attrs, f[4], f[5])
                begin, end = _floats(f[2:4])
                first, span = math.radians(begin), math.radians(end - begin)
                if sx < 0:    # mirrored left to right (sk84)
                    first = math.pi - first - span
                elif sy < 0:  # mirrored upside down (sk94)
                    first = -first - span
                radius, flatness = abs(sx) * float(f[8]), abs(sy / sx)
                if flatness == 1 and theta == 0:
                    doc.add_arc(at(x, y), radius, first, span, layer_group=attrs.pop("layer_group"), **attrs)
                else:  # the radius along the symbol's x axis, tilted with it (sk82, sk85, sk96)
                    _add_curve(doc, at(x, y), radius, first, span, False, flatness, theta, attrs)
            elif kind == "solid" and f[7] in ("a2", "a3"):
                # pen 101, the writing colour, no colour value (104-s8c q04, q05)
                x, y = _floats(f[:2])
                begin, end = _floats(f[2:4])
                attrs.pop("linetype", None)
                options = dict(tilt_angle=theta) if f[7] == "a2" else dict(
                    solid_mode=5., start_angle=math.radians(begin) + theta, arc_angle=math.radians(end - begin))
                doc.add_circle_solid(at(x, y), float(f[8]), layer_group=attrs.pop("layer_group"), **options, **attrs)
            elif kind == "solid":
                _add_symbol_solid(doc, f, at, attrs)
            elif kind == "point":
                attrs.pop("linetype", None)
                doc.add_point(at(*_floats(f[:2])), layer_group=attrs.pop("layer_group"), **attrs)
            elif kind == "circle" and line_index is not None and (row.code1, row.code2) == (0, 0):
                # 00 00 on a pointed line: at the point plus the row's offset, not turned (q01-q03)
                x, y = _floats(f[:2])
                _own_values(attrs, f[4], f[5])
                doc.add_circle((origin[0] + x, origin[1] + y), float(f[8]),
                               layer_group=attrs.pop("layer_group"), **attrs)
            elif kind in ("circle", "ellipse"):
                x, y = _floats(f[:2])
                _own_values(attrs, f[4], f[5])
                flatness = float(f[9]) if kind == "ellipse" else 1.0  # sk25, sk31
                # different scales: the radius along the symbol's x axis, the flatness y / x
                # (sk82, sk85, sk95, sk96); mirrored left to right, the circle starts at 180 degrees (sk84)
                radius, flatness = abs(sx) * abs(float(f[8])), flatness * abs(sy / sx)
                if sx < 0:
                    _add_curve(doc, at(x, y), radius, math.pi, 2 * math.pi, True, flatness, theta, attrs)
                else:
                    doc.add_circle(at(x, y), radius, flatness=flatness, tilt_angle=theta,
                                   layer_group=attrs.pop("layer_group"), **attrs)
            else:  # text: size and colour from the drawing's text type (sk13, sk33, sk34)
                content = next(texts) if _is_input(row) else row.text
                x1, y1, x2, y2 = _floats(f[:4])
                reference, text_type = divmod(int(f[5]), 100)
                preset = doc.get_text_preset(text_type)
                shrunk = _shrunk(row)
                # 00 00 (q01-q03) and text input and change rows (104-s8e u11) are not turned with the line
                unturned = line_index is not None and row.code2 == 0 and (row.code1 == 0 or row.code1 in _TEXT_INPUT)
                direction = math.degrees((0.0 if unturned else theta) + math.atan2(y2 - y1, x2 - x1))
                direction = (direction + 180.0) % 360.0 - 180.0
                base, alignment = (origin[0] + x1, origin[1] + y1) if unturned else at(x1, y1), 1
                if mouse is not None:
                    # The start moves by its control code; the size stays the text type's (sk65, sk69).
                    base = _mouse_at(mouse, point, row.code1 % 100, x1, y1)
                if reference:  # _check_values let only references of _REFERENCES through
                    # The point is that place of the text (中中: its middle, 左中: the middle of its
                    # left side, 右中: of its right side); Jw_cad stores the lower left corner, that
                    # part of the width and height back (sk21, sk30, sk34, sk77, sk78).
                    part_x, part_y, alignment = _REFERENCES[reference]
                    back_x = part_x * _advance(content, preset, shrunk)
                    back_y = part_y * preset["size_y"]
                    r = math.radians(direction)
                    base = (base[0] - (back_x * math.cos(r) - back_y * math.sin(r)),
                            base[1] - (back_x * math.sin(r) + back_y * math.cos(r)))
                width, text_end = _advance(content, preset, shrunk), None
                last_text = (base, width)
                if shrunk:  # add_text does not work out the end of a text with a control
                    text_endpoint(base, content[:-2], size_x=preset["size_x"], size_y=preset["size_y"],
                                  angle=direction, font_name=font_name, alignment=alignment)  # its checks (font, size)
                    r = math.radians(direction)
                    text_end = (base[0] + width * math.cos(r), base[1] + width * math.sin(r))
                doc.add_text(base, text_end, content, text_type=text_type, size_x=preset["size_x"],
                             size_y=preset["size_y"], spacing=preset["spacing"], angle=direction,
                             font_name=font_name, color=preset["color"], layer=attrs["layer"],
                             layer_group=attrs["layer_group"], alignment=alignment)
    except Exception:
        doc.entities = saved
        raise
    return LineSymbolDrawing(tuple(range(start, len(doc.entities))), line_index, next_symbol, command)


_TWO_LINE_CODES = {(110, 1), (101, 10), (202, 20), (220, 2), (1, 1)}


def _draw_two_lines(doc, symbol, point, line_index, second_line, write):
    """A symbol with the instruction count 2 and rows for pointed line 2 (section 2-2; 104-s8b q03-q06).
    The origin is where the two lines cross.  The x axis runs from the point given on line 1 towards
    the crossing; 1xx rows cut line 1 as on one pointed line.  2xx rows run along line 2, y growing
    towards the point given on line 2: 202 20 from y to the end of line 2 on that side, 220 02 from
    the other end to y.  Without 101 10 and 220 02, only the pieces on the given sides are drawn.
    Both lines are removed first; the rows are added in their order."""
    if not symbol.readable:
        _refuse("it is not readable: " + ", ".join(sorted({c for c, _ in symbol.reasons})))
    rows = {}
    for row in symbol.rows:
        codes = (row.code1, row.code2)
        own = codes == (1, 1) and len(row.fields) == 6  # own colour and line type, as on one line (sk32)
        if row.kind != "line" or codes not in _TWO_LINE_CODES or not (len(row.fields) == 4 or own) or row.note:
            _refuse("only lines 110 01, 101 10, 202 20, 220 02 without own values and 01 01 were checked in a "
                    "symbol on two pointed lines (line %d)" % row.line)
        if own:
            _check_values(row, "line")
        x1, y1, x2, y2 = _floats(row.fields[:4])
        shape_ok = {(110, 1): y1 == y2 == 0 and x1 < x2 < 0, (101, 10): y1 == y2 == 0 and 0 < x1 < x2,
                    (202, 20): x1 == x2 == 0 and 0 < y1 < y2, (220, 2): x1 == x2 == 0 and y1 < y2 < 0}.get(codes, True)
        if not shape_ok:
            _refuse("rows 110 01, 101 10 (along x) and 202 20, 220 02 (along y) must run as in the samples, away "
                    "from the crossing and toward it (line %d)" % row.line)
        if codes != (1, 1):
            if codes in rows:
                _refuse("more than one row %03d %02d (line %d)" % (codes + (row.line,)))
            rows[codes] = row
    if (110, 1) not in rows or (202, 20) not in rows or ((220, 2) in rows and (101, 10) not in rows):
        # both 101 10 and 220 02 (q03-q05), neither (q06), or 101 10 alone (104-s8d r05: line 1 is
        # drawn again on both sides, line 2 on the given side only)
        _refuse("a symbol on two pointed lines was checked with 110 01 and 202 20, with both 101 10 and 220 02, "
                "with 101 10 alone, or with neither")
    if not (isinstance(second_line, (tuple, list)) and len(second_line) == 2):
        raise ValueError("second_line must be (index, point)")
    second_index, second_point = second_line
    second_point = _floats(second_point)
    lines = []
    for index, given in ((line_index, point), (second_index, second_point)):
        if type(index) is not int or not 0 <= index < len(doc.entities):
            raise ValueError("line_index and the index of second_line must be indices of elements in the drawing")
        if len(given) != 2 or not all(math.isfinite(v) for v in given):
            raise ValueError("the points on the lines must be two finite numbers")
        entity = doc.entities[index]
        if entity.entity_type != "LINE":
            _refuse("a pointed line is not a line")
        if entity.attributes["pen_width"] != 0:
            _refuse("copying a line width was not checked with samples")
        a, b = doc.line_points(index, units="paper")
        length = math.dist(a, b)
        if length == 0:
            _refuse("a pointed line has no length")
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        along_line = (given[0] - a[0]) * u[0] + (given[1] - a[1]) * u[1]
        if abs((given[0] - a[0]) * u[1] - (given[1] - a[1]) * u[0]) > 0.001 or not 0 < along_line < length:
            _refuse("each point must be on its pointed line (within 0.001 mm), between its ends, as in the samples")
        lines.append((entity, a, b, u, length))
    if line_index == second_index:
        _refuse("the two pointed lines must be different lines")
    (e1, a1, b1, v1, n1), (e2, a2, b2, v2, n2) = lines
    cross = v1[0] * v2[1] - v1[1] * v2[0]
    if abs(cross) < 1e-9:
        _refuse("the two pointed lines must cross")
    t = ((a2[0] - a1[0]) * v2[1] - (a2[1] - a1[1]) * v2[0]) / cross
    origin = (a1[0] + t * v1[0], a1[1] + t * v1[1])
    s2 = (origin[0] - a2[0]) * v2[0] + (origin[1] - a2[1]) * v2[1]
    if not (0 < t < n1 and 0 < s2 < n2):
        _refuse("the two pointed lines must cross between their ends")

    def side(given, a, b, v):
        # the unit vector along the line (not toward the point itself, which may be up to 0.001 mm off
        # the line) on the side of the given point, and the end on that side
        d = (given[0] - origin[0]) * v[0] + (given[1] - origin[1]) * v[1]
        if abs(d) <= 0.001:
            _refuse("the points must be away from the crossing")
        u = v if d > 0 else (-v[0], -v[1])
        near, far = (a, b) if (a[0] - origin[0]) * u[0] + (a[1] - origin[1]) * u[1] > 0 else (b, a)
        return u, near, far

    back1, near1, far1 = side(point, a1, b1, v1)
    u1 = (-back1[0], -back1[1])  # the x axis: from the point on line 1 toward the crossing
    u2, near2, far2 = side(second_point, a2, b2, v2)
    theta = math.atan2(u1[1], u1[0])
    cos, sin = math.cos(theta), math.sin(theta)

    def along(u, d):
        return (origin[0] + d * u[0], origin[1] + d * u[1])

    reach = dict(near1=math.dist(origin, near1), far1=math.dist(origin, far1),
                 near2=math.dist(origin, near2), far2=math.dist(origin, far2))
    f = {c: _floats(r.fields[:4]) for c, r in rows.items()}
    if -f[(110, 1)][2] >= reach["near1"] or ((101, 10) in f and f[(101, 10)][0] >= reach["far1"]) \
            or f[(202, 20)][1] >= reach["near2"] or ((220, 2) in f and -f[(220, 2)][3] >= reach["far2"]):
        _refuse("the symbol does not fit on the pointed lines")
    source = [dict(color=e.attributes["pen_color"], linetype=e.attributes["pen_style"], layer=e.attributes["layer"],
                   layer_group=e.attributes["layer_group"]) for e in (e1, e2)]
    # 2xx rows copy line 2's attributes: in q05, line 2 had colour 1 and the writing colour was 2
    saved = doc.entities
    try:
        for index in sorted((line_index, second_index), reverse=True):
            doc.delete_entity(index)
        start = len(doc.entities)
        for row in symbol.rows:
            x1, y1, x2, y2 = _floats(row.fields[:4])
            codes = (row.code1, row.code2)
            if codes == (110, 1):
                ends, attrs = (near1, along(u1, x2)), dict(source[0])
            elif codes == (101, 10):
                ends, attrs = (along(u1, x1), far1), dict(source[0])
            elif codes == (202, 20):
                ends, attrs = (along(u2, y1), near2), dict(source[1])
            elif codes == (220, 2):
                ends, attrs = (far2, along(u2, y2)), dict(source[1])
            else:
                ends = tuple((origin[0] + x * cos - y * sin, origin[1] + x * sin + y * cos) for x, y in ((x1, y1), (x2, y2)))
                attrs = dict(write)
                if len(row.fields) == 6:
                    _own_values(attrs, row.fields[4], row.fields[5])
            doc.add_line(*ends, layer_group=attrs.pop("layer_group"), **attrs)
    except Exception:
        doc.entities = saved
        raise
    return LineSymbolDrawing(tuple(range(start, len(doc.entities))), line_index, None, None, second_index)


def _add_symbol_solid(doc, f, at, attrs):
    """An a1 solid without a colour value: side 1 from A to B as a line row; A' and B' are
    written along and across side 1, from A and from B.  Jw_cad stored A, B', A', B (q06), and
    for a triangle (B' written 0 0) A, A', A', B (q04, q05)."""
    ax, ay, bx, by = _floats(f[:4])
    a1x, a1y, b1x, b1y = _floats(f[8:12])
    length = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / length, (by - ay) / length
    a_dash = (ax + a1x * ux - a1y * uy, ay + a1x * uy + a1y * ux)
    b_dash = (bx + b1x * ux - b1y * uy, by + b1x * uy + b1y * ux)
    second = a_dash if (b1x, b1y) == (0, 0) else b_dash
    points = (at(ax, ay), at(*second), at(*a_dash), at(bx, by))
    doc.add_solid(points, layer_group=attrs.pop("layer_group"), **attrs)


def _own_values(attrs, color, linetype):
    """A row's own colour and line type: 1-9 as written (samples sk23, sk24, sk31,
    sk32), colour 0 is the writing colour.  '0 0' keeps the writing settings."""
    if color != "0":
        attrs["color"] = int(color)
    if linetype != "0":
        attrs["linetype"] = int(linetype)


def _add_curve(doc, center, radius, start, span, full, flatness, tilt, attrs):
    """A circle or arc with a start, flatness and tilt that add_circle and add_arc do not
    all take (a mirrored circle, a stretched or turned arc); built as they build theirs."""
    from .model.circle import Circle
    from .model.common_entities import model_entity
    from .model.preflight import attributes as resolve
    doc._require_editable()
    if type(flatness) not in (int, float) or not math.isfinite(flatness) or flatness <= 0:
        raise ValueError("扁平率は有限の正の数を指定してください")  # as add_circle checks it
    layer_group = attrs.pop("layer_group")
    record = Circle(tuple(center), radius, start_angle=start, arc_angle=span, tilt_angle=tilt, flatness=flatness,
                    is_full_circle=full, layer_group=layer_group,
                    **resolve(doc, attrs, "CIRCLE" if full else "ARC")).record()
    doc._validate_addition(record)
    doc.entities += (model_entity(record),)


def _mouse_scales(mouse, point, scale_point, plan):
    """The x and y scales from the mouse: (scale point - point) / base point (sk60-sk65,
    sk67-sk75).  762 uses the y scale for x too, not the mouse's x (sk62, sk71).  760 with
    a base point y of 0 has the y scale 1, wherever the scale point is (sk79, sk87, sk88)."""
    code, bx, by = mouse
    dx, dy = scale_point[0] - point[0], scale_point[1] - point[1]
    if (code == 762 and by == 0) or (code == 760 and bx == 0):
        _refuse("the base point of the mouse scale %d has a coordinate 0 that the scale is divided by" % code)
    if code == 762:
        sx = sy = dy / by
    else:
        sx, sy = dx / bx, (dy / by if by else 1.0)
    text = any(kind == "text" for kind, _, _ in plan)
    if code == 760 and text and math.isclose(sy, 1.0, rel_tol=1e-9):
        sy = 1.0  # 760 text: a y scale off 1 by the last digits of the coordinates is 1
    if code == 760 and text and sy != 1.0:
        # 104-s8d r04 (左中, x 2, y 2) and 104-s8e u10 (右中, x -1.5, y 2): one text input row 25006 06 on
        # the base point's y; a row off that y would show whether its y offset is scaled, which was not checked
        rows = [r for kind, r, _ in plan if kind == "text"]
        if len(rows) != 1 or not _side_input(rows[0]) or float(rows[0].fields[1]) != by:
            _refuse("text of 760 with a y scale other than 1 was checked with one text input row 25006 06 of 左中 "
                    "or 右中 on the base point's y only")
    texts = [r for kind, r, _ in plan if kind == "text"]
    sides = all(_side_input(r) for r in texts) and len({int(r.fields[5]) // 100 for r in texts}) == 1
    if text and (((sx < 0 or sy < 0) and not sides) or (code == 760 and 0 in (sx, sy))):
        # Scales of 0 or more with 762 (sk65, sk69, sk73, sk75, sk77, sk78, sk89-sk92), positive ones with 760
        # (sk79, sk87, sk88, sk93, 104-s8d r04).  Negative: text input rows 25006 06 of 左中 and 右中, which stay
        # upright and keep their side: both scales of 762 (104-s8e u07, u08), the x scale of 760 (u09, u10).
        # A negative y scale of 760 is a combination of them: 760 puts the base point by the same formula.
        _refuse("text in a symbol whose scale the mouse gives was checked with 762 and scales of 0 or more, "
                "or 760 with positive scales, only; negative scales with text input rows 25006 06 of 左中 alone "
                "or 右中 alone only, and 760 not with a scale 0")
    return code, bx, by, sx, sy


def _mouse_at(mouse, point, code, x, y):
    """Where a point of a row goes, by its control code: 00 as written, 05 scaled, and 06
    the scaled base point plus the unscaled offset from the base point (sk70-sk73, sk75)."""
    _, bx, by, sx, sy = mouse
    if code == 0:
        return (point[0] + x, point[1] + y)
    if code == 5:
        return (point[0] + sx * x, point[1] + sy * y)
    return (point[0] + sx * bx + (x - bx), point[1] + sy * by + (y - by))


def _plan(symbol, pointed, angle, scales):
    """Check every row before anything is drawn; return (kind, row, copy) items,
    the next symbol's number, whether one 110 10 row redraws the whole line, the
    command row's number, and the mouse scale row (code, base x, base y) or None."""
    plan, next_symbol, cuts, command, mouse, shifts = [], None, [0, 0, 0], None, None, 0
    erase = False  # one row 110 09: the pointed line is only removed (104-s8b q10)
    zero = symbol.instruction_count == 0
    sx, sy = scales
    mirrored = sx < 0 or sy < 0
    for row in symbol.rows:
        if row.kind == "line" and (row.code1, row.code2) in _UNEXPLAINED_LINES:
            # 104-s8e u12: 111 10 and 111 11 on one pointed line; u13: 101 21 in a symbol with the count 2
            if not pointed or len(row.fields) != 4 or row.note or (sx, sy) != (1, 1) \
                    or symbol.instruction_count != (2 if row.code2 == 21 else 1):
                _refuse("rows 111 10 and 111 11 in a symbol with the instruction count 1, and 101 21 with 2, were "
                        "checked on a pointed line, without own values, at the scale 1 only (line %d)" % row.line)
            if row.code2 == 21 and float(row.fields[0]) != float(row.fields[2]):
                _refuse("rows 101 21 were checked upright to the pointed line only (line %d)" % row.line)
            code1, code2 = _UNEXPLAINED_LINES[row.code1, row.code2]
            row = replace(row, code1=code1, code2=code2)
        if row.kind == "command" and row.code1 == 15000:
            # Not run; the other rows are drawn.  The samples: a placed symbol with the
            # instruction count 1, the row last (sk43) or first (sk54); with the
            # instruction count 0, the row first (sk76).
            if command is not None:
                _refuse("more than one command row")
            places = (symbol.rows[0],) if zero else (symbol.rows[0], symbol.rows[-1])
            if pointed or symbol.instruction_count not in (0, 1) or row not in places:
                _refuse("only a command row 15000 first or last in a placed symbol with the instruction "
                        "count 1, or first with the instruction count 0, was checked with samples (line %d)"
                        % row.line)
            command = row.code1
            continue
        if row.kind == "mouse_scale":
            if row.code1 not in _MOUSE_SCALES or not zero or mouse is not None or plan:
                _refuse("only one mouse scale row 760 or 762, before the drawn rows of a symbol with the "
                        "instruction count 0, was checked with samples (line %d)" % row.line)
            if shifts > 1:  # sk75: one 500 row
                _refuse("more than one origin shift row in a symbol whose scale the mouse gives was not "
                        "checked with samples (line %d)" % row.line)
            mouse = (row.code1, float(row.fields[0]), float(row.fields[1]))
            continue
        if row.kind == "next_symbol":
            if mouse is not None:
                _refuse("a next-symbol row in a symbol whose scale the mouse gives was not checked with samples "
                        "(line %d)" % row.line)
            if next_symbol is not None:
                _refuse("more than one next-symbol row")
            next_symbol = int(row.fields[0].partition(".")[0])  # 4.1 goes to the 4th (104-s8e u15)
            continue
        if row.kind == "origin_shift" and not pointed:  # the drawn position did not move (sk51)
            if mouse is not None:  # sk75: the 500 row is before the mouse scale row
                _refuse("an origin shift row after a mouse scale row was not checked with samples "
                        "(line %d)" % row.line)
            shifts += 1
            continue
        if row.kind not in ("line", "circle", "ellipse", "text", "solid", "point") \
                or (row.kind in ("solid", "point") and mouse):
            _refuse("rows of the kind %r were not checked with samples (line %d)" % (row.kind, row.line))
        if row.code1 == 8:  # shown in the list only (section 2-8, 3-12; samples sk11, sk16)
            continue
        codes = (row.code1, row.code2)
        if mouse is not None:
            allowed = {"line": _MOUSE_LINES, "text": _MOUSE_TEXT}.get(row.kind, ())
            if codes not in allowed:
                _refuse("the control codes %d %d of a %s row were not checked with samples in a symbol whose "
                        "scale the mouse gives (line %d)" % (row.code1, row.code2, row.kind, row.line))
            if row.kind == "text" and int(row.fields[5]) // 100 not in (
                    _MOUSE_REFERENCES if row.code1 == _MOUSE_TEXT_INPUT else (0,)):
                _refuse("only the text reference points none, 左中 (3) and 右中 (5) of text input rows 25006 06 "
                        "were checked in a symbol whose scale the mouse gives (line %d)" % row.line)
            if _shrunk(row):
                _refuse("text ending in ^1 was not checked in a symbol whose scale the mouse gives (line %d)" % row.line)
            earlier = [r for kind, r, _ in plan if kind == "text"]
            if row.kind == "text" and earlier and not (
                    all(_side_input(r) for r in (*earlier, row))
                    and (not earlier[1:]
                         or len({int(r.fields[5]) // 100 for r in (*earlier, row)}) == 1)):
                # Text input rows 25006 06 of 左中 or 右中, asked for in row order: two in any pairing
                # (sk78 左中 then 右中, sk90 右中 twice), three or more of one of them (sk91, three 左中;
                # 104-s8d r03, three 右中).  Four rows or more are drawn as a combination of those checked
                # rows.  Rows without a reference point and three rows or more that mix 左中 and 右中 were
                # not checked.
                _refuse("more than one text row was checked in a symbol whose scale the mouse gives with "
                        "text input rows 25006 06 of 左中 or 右中 only, three or more of one of them only "
                        "(line %d)" % row.line)
            if row.kind == "text" and not (float(row.fields[1]) == float(row.fields[3])
                                           and float(row.fields[0]) < float(row.fields[2])):
                _refuse("only text rows drawn left to right were checked in a symbol whose scale the mouse "
                        "gives (line %d)" % row.line)
            _check_values(row, row.kind)
            if row.kind == "line" and len(row.fields) != 4:
                _refuse("lines with their own values were not checked in a symbol whose scale the mouse gives "
                        "(line %d)" % row.line)
            plan.append((row.kind, row, False))
            continue
        if zero and codes != (0, 0) and codes != (20000, 0) and not (
                codes == (1, 1) and row.kind in ("line", "solid")):
            # 00 00 rows (sk49, sk50), text input 20000 00 (sk76), and 01 01 lines and solids (104-s8a q06, q07)
            _refuse("only rows 00 00, text input 20000 00, and lines and solids 01 01 were checked in a symbol "
                    "with the instruction count 0 (line %d)" % row.line)
        kind = row.kind
        if symbol.instruction_count == 2 and (sx, sy) != (1, 1):
            _refuse("a symbol with the instruction count 2 was checked at the scale 1 only (line %d)" % row.line)
        if symbol.instruction_count == 2 and not (
                kind == "line" or (kind == "circle" and codes in ((1, 1), (101, 1))
                                                          and float(row.fields[2]) == 0
                                                          and float(row.fields[3]) == 360)
                or (kind == "text" and codes == (1, 1) and int(row.fields[5]) // 100 == _MIDDLE_MIDDLE)):
            # 104-s8a q08-q12 drew lines; circles 01 01 and text 01 01 of 中中 (104-s8e u13) turn with the line
            # as in a symbol of the count 1
            _refuse("only lines, full circles 01 01 / 101 01 and text 01 01 of 中中 were checked in a symbol with "
                    "the instruction count 2 (line %d)" % row.line)
        if kind == "point":
            # 104-s8c q06: '01 01 x y 1 0 30000' on a 0 degree pointed line, drawn in the writing colour
            if not (pointed and symbol.instruction_count == 1 and codes == (1, 1) and row.fields[2:] == ("1", "0", "30000")
                    and not row.note and (sx, sy) == (1, 1)):
                _refuse("only points '01 01 x y 1 0 30000' on a pointed line, at the scale 1, were checked (line %d)"
                        % row.line)
            plan.append((kind, row, False))
            continue
        if kind == "solid" and row.fields[7] in ("a2", "a3"):
            f = row.fields
            begin, end, radius = _floats(f[2:4] + f[8:9])
            if len(f) != {"a2": 9, "a3": 12}[f[7]] or f[4:6] != ("0", "0") or f[6] not in _SOLID_LAYERS or codes != (1, 1) or (sx, sy) != (1, 1) \
                    or row.note or radius <= 0 or symbol.instruction_count == 2:
                _refuse("only solids a2 and a3 '01 01 ... 0 0 -1 a2 r' without a colour value, at the scale 1, "
                        "were checked (line %d)" % row.line)
            if f[7] == "a2" and not (pointed and (begin, end) == (0, 360)):
                # 104-s8c q04: a full circle on a pointed line, turned with it
                _refuse("solids a2 were checked as full circles on a pointed line only (line %d)" % row.line)
            if f[7] == "a3" and not (zero and 0 <= begin < end <= 360 and f[9:12] == ("1", "0", "0")):
                # 104-s8c q05: a bow of 200 to 340 degrees in a symbol with the instruction count 0
                _refuse("solids a3 were checked as bows 'start end ... a3 r 1 0 0' within 0 to 360 degrees in a "
                        "symbol with the instruction count 0 only (line %d)" % row.line)
            plan.append((kind, row, False))
            continue
        if kind == "solid":
            f = row.fields
            if len(f) != 12 or f[7] != "a1" or f[4:6] != ("0", "0") or f[6] not in _SOLID_LAYERS \
                    or codes != (1, 1) or (sx, sy) != (1, 1) or row.note or not (pointed or zero):
                # 104-s8a q04-q07: 01 01, colour 0 (writing colour), dummy 0, layer -1 or -11, scale 1
                _refuse("only solids a1 '01 01 ... 0 0 -1 a1 x y x y' without a colour value, at the scale 1, "
                        "were checked (line %d)" % row.line)
            x1, y1, x2, y2, a1x, a1y, b1x, b1y = _floats(f[:4] + f[8:12])
            if (x1, y1) == (x2, y2) or a1y == 0:
                # B' written 0 0 makes a triangle (q04, q05); A' on side 1 (no area) was not checked
                _refuse("only quadrilateral and triangle solids with A' off side 1 were checked (line %d)" % row.line)
            if (b1x, b1y) != (0, 0) and not (y1 == y2 and x1 < x2 and b1x == 0):
                # q06, q07: side 1 horizontal, left to right, B' straight across it
                _refuse("only quadrilateral solids with side 1 horizontal, left to right, and B' written 0 y "
                        "were checked (line %d)" % row.line)
            plan.append((kind, row, False))
            continue
        if pointed and codes == (0, 0) and kind in _POINTED_UNTURNED and (sx, sy) != (1, 1):
            _refuse("circles and text 00 00 on a pointed line were checked at the scale 1 only (line %d)" % row.line)
        if kind == "text" and int(row.fields[5]) // 100 in (_MIDDLE_BOTTOM, _MIDDLE_TOP) and not (
                (pointed and codes == (1, 1) and int(row.fields[5]) // 100 == _MIDDLE_BOTTOM)
                or (zero and not pointed and codes == (20000, 0))):
            _refuse("only text types 1-10, with the reference point 中下 as a row 01 01 on a pointed line, and 中下 "
                    "and 中上 as text input 20000 00 in a symbol with the instruction count 0, were checked (line %d)"
                    % row.line)
        if kind == "text" and _shrunk(row) and not (pointed and int(row.fields[5]) // 100 == _MIDDLE_MIDDLE):
            _refuse("text ending in ^1 was checked with the reference point 中中 on a pointed line only (line %d)"
                    % row.line)
        if pointed and codes == (0, 0) and kind == "text" and int(row.fields[5]) // 100 != _MIDDLE_MIDDLE:
            _refuse("text 00 00 on a pointed line was checked with the reference point 中中 only (line %d)" % row.line)
        if kind == "circle" and not (float(row.fields[2]) == 0 and float(row.fields[3]) == 360):
            kind = "arc"
            # placed as written (sk48), or with different horizontal and vertical scales, at angle 0
            # (sk82, sk84, sk94, sk96) or turned (sk85); one scale other than 1 was not checked
            # scales that differ by almost nothing count as one scale
            if pointed:
                # 01 00 turns as 01 01 (104-s8e u01), with the ranges _stage8_arcs lets through
                if not (codes == (1, 1) and (sx, sy) in ((1, 1), (-1, 1)) or codes == (1, 0) and (sx, sy) == (1, 1)):
                    _refuse("pointed arcs require 01 01 and scale (1, 1) or (-1, 1), or 01 00 and scale (1, 1)")
            elif codes != (0, 0) or (sx == sy and (angle != 0 or sx != 1)) \
                    or (sx != sy and math.isclose(sx, sy, rel_tol=1e-6)):
                _refuse("only arcs with control codes 00 00, placed with angle 0 and scale 1 or with different "
                        "horizontal and vertical scales, were checked with samples (line %d)" % row.line)
            # the samples mirrored an arc of 0 to 90 degrees (sk84, sk94); left to right, the
            # mirrored arcs within 0 to 180 degrees are checked against computed values in the tests
            limit = 180 if sx < 0 else 90
            if not pointed and float(row.fields[2]) < 0:
                _refuse("arcs across 0 degrees were checked on a pointed line only (line %d)" % row.line)
            if mirrored and not pointed and not 0 <= float(row.fields[2]) < float(row.fields[3]) <= limit:
                _refuse("only arcs within 0 to 180 degrees with the scale -1, 1, and within 0 to 90 degrees with "
                        "the scale 1, -1, were checked (line %d)" % row.line)
        if kind == "ellipse" and (sx != sy or mirrored):
            _refuse("ellipse rows were not checked with different or negative scales (line %d)" % row.line)
        if pointed and codes == (100, 0) and sx != sy:
            _refuse("rows 100 00 on a pointed line were not checked with different scales (line %d)" % row.line)
        if kind == "text" and row.code1 in _TEXT_INPUT:
            # on a pointed line: placed at 中中 as written, checked on a 0 degree line (104-s8b q07, q08)
            if row.code2 != 0 or (pointed and (symbol.instruction_count != 1
                                               or int(row.fields[5]) // 100 != _MIDDLE_MIDDLE)):
                _refuse("only text input and change rows 20000 00 / 21000 00 of a placed symbol, or with the "
                        "reference point 中中 on a pointed line, were checked with samples (line %d)" % row.line)
            codes = (0, 0)
        if row.kind == "line" and codes == _UNDERLINE:
            # a line from the lower left to the lower right of the text row just before, each moved by
            # the row's offsets, with its own values (104-s8b q08; section 4-4)
            before = _floats(plan[-1][1].fields[:4]) if plan and plan[-1][0] == "text" else None
            if not (pointed and before and plan[-1][1].code1 in _TEXT_INPUT
                    and before[1] == before[3] and before[0] < before[2]
                    and len(row.fields) == 6 and row.fields[4:6] != ("0", "0")):
                _refuse("rows 300 302 were checked with own values, after a horizontal, left to right text "
                        "input or change row of a symbol on a pointed line only (line %d)" % row.line)
            _check_values(row, kind)
            plan.append((kind, row, False))
            continue
        if pointed and row.kind == "line" and codes == (110, 9):
            if erase or symbol.instruction_count != 1 or len(row.fields) != 4 or (sx, sy) != (1, 1):
                _refuse("one row 110 09 without own values, in a symbol with the instruction count 1, at the "
                        "scale 1, was checked (line %d)" % row.line)
            erase = True
            continue
        if pointed:
            ok = codes in {"line": _POINTED_LINES, "circle": _POINTED_CIRCLES,
                           "text": _POINTED_TEXT}.get(row.kind, ())
        elif row.kind == "line":  # 00 01 and 01 00 too (sk29)
            ok = row.code1 in _PLACED_CODES and row.code2 in _PLACED_CODES
        elif row.kind == "circle":  # 00 00 and 01 01 (sk11, sk06); mixed circles were not checked
            ok = row.code1 in _PLACED_CODES and row.code2 == row.code1
        else:  # text and ellipses: 00 00 (sk13, sk21, sk25)
            ok = codes == (0, 0)
        if not ok:
            _refuse("the control codes %d %d of a%s %s row were not checked with samples (line %d)"
                    % (row.code1, row.code2, "n" if row.kind == "ellipse" else "", row.kind, row.line))
        _check_values(row, kind)
        # A 110 01 line with its own colour and line type: those values, and the pointed line's
        # layer and layer group (sk47b).  Other 1xx rows with values, and colour 0, were not checked.
        if row.code1 // 100 == 1 and (row.fields[4:6] != ("0", "0") if kind != "line"
                                      else len(row.fields) == 6 and not _copied_values_ok(codes, row.fields[4:6])):
            _refuse("rows copying the pointed line's attributes (1xx) with these own values were not checked "
                    "(line %d)" % row.line)
        if row.kind == "line" and (row.code1 % 100 == 10 or row.code2 == 10):
            x1, y1, x2, y2 = _floats(row.fields[:4])
            if y1 != 0 or y2 != 0 or not x1 < x2:
                _refuse("a row with control code 10 must be a horizontal line through the origin, "
                        "drawn left to right (section 2-1; line %d)" % row.line)
            if row.code1 % 100 == 10 and row.code2 == 10:
                cuts[2] += 1
            else:
                cuts[0 if row.code1 % 100 == 10 else 1] += 1
        plan.append((kind, row, row.code1 // 100 == 1))
    if symbol.instruction_count == 2 and cuts not in ([0, 0, 1], [1, 1, 0], [1, 0, 0]):
        # 104-s8a q08-q12: 110 10 alone; 104-s8d r06: 110 01 and 101 10; r07: 110 01 alone
        _refuse("a symbol with the instruction count 2 was checked with one row 110 10 alone, 110 01 and "
                "101 10, or 110 01 alone")
    if symbol.instruction_count == 2 and cuts != [1, 0, 0] and any(
            kind == "line" and (row.code1, row.code2) == (100, 0) for kind, row, _ in plan):
        # no sample had them with 110 10 (104-s8a q08-q12); 104-s8d r07: drawn with 110 01 alone, not turned
        _refuse("rows 100 00 in a symbol with the instruction count 2 were checked with one row 110 01 alone")
    if symbol.instruction_count == 2 and cuts != [0, 0, 1] and (
            any(kind == "text" for kind, _, _ in plan) or any((r.code1, r.code2) == (101, 21) for r in symbol.rows)):
        _refuse("text and rows 101 21 in a symbol with the instruction count 2 were checked with one row 110 10 "
                "alone (104-s8e u13)")
    if any(r.kind == "line" and r.code1 == 111 for r in symbol.rows) and (erase or cuts != [1, 1, 0] or any(
            not (r.kind == "line" and len(r.fields) == 4 and (r.code1, r.code2) in (
                 (110, 1), (101, 10), (111, 10), (111, 11))
                 # Jw_cad's own data has text 01 01 of 中中 in such a symbol
                 or r.kind == "text" and (r.code1, r.code2) == (1, 1) and int(r.fields[5]) // 100 == _MIDDLE_MIDDLE
                 and not _shrunk(r)
                 or r.code1 == 8) for r in symbol.rows)):
        _refuse("rows 111 10 and 111 11 were checked with the cut rows 110 01 and 101 10 or 111 10 only "
                "(104-s8e u12), and are drawn with text 01 01 of 中中 besides")
    if erase and cuts != [0, 0, 0]:
        _refuse("a row 110 09 with rows with control code 10 was not checked with samples")
    if erase and not plan:
        _refuse("a symbol with a row 110 09 must draw other rows, as in the sample; this one only removes the pointed line")
    if pointed and not erase and cuts not in ([1, 1, 0], [1, 0, 0], [0, 0, 1]):
        # left only: the right part of the line is not drawn again (sk44)
        _refuse("a symbol on a pointed line needs, as in the samples, one row with control code (1) 10 "
                "and one with control code (2) 10, one row with control code (1) 10 alone, "
                "or one row 110 10 alone")
    if command is not None and not plan:
        _refuse("the samples with a command row 15000 drew other rows; this symbol draws nothing")
    if command is not None and mouse is not None:
        _refuse("a command row in a symbol whose scale the mouse gives was not checked with samples")
    if mouse is not None and not plan:
        _refuse("this symbol whose scale the mouse gives draws nothing")
    if not pointed and cuts != [0, 0, 0]:
        _refuse("rows with control code 10 need a pointed line (line_index)")
    return plan, next_symbol, cuts == [0, 0, 1] or erase, command, mouse


def _digit(value, low):
    return value in [str(v) for v in range(low, 10)]


def _copied_values_ok(codes, values):
    """Own values of a line copying the pointed line's attributes: 110 01 with a colour 1-9 (sk47b),
    101 01 with '0 1' (104-s8b q11: colour 0 keeps the pointed line's colour, line type 1)."""
    return (codes == (110, 1) and values[0] != "0") or (codes == (101, 1) and tuple(values) == ("0", "1"))


def _check_values(row, kind):
    """Only the attribute values of the samples' forms."""
    f = row.fields
    if kind == "arc":  # start before end, within one turn (sk48)
        begin, end = _floats(f[2:4])
        values_ok = f[4:6] == ("0", "0") or (_digit(f[4], 0) and _digit(f[5], 1))
        # a negative start: an arc across 0 degrees, -60 to 60 on a pointed line (104-s8b q13)
        across = -360 < begin < 0 < end and end - begin < 360
        if row.note or not values_ok or f[6:8] != ("-11", "e") or not (0 <= begin < end <= 360 or across) \
                or float(f[8]) <= 0:
            _refuse("only arcs 'start end c t -11 e r' with 0 <= start < end <= 360, a positive radius and "
                    "colour 0-9 and line type 1-9 (or '0 0') were checked (line %d)" % row.line)
        return
    if row.kind == "line":
        # none, or colour 0-9 and line type 1-9 without a layer (sk32)
        if not (len(f) == 4 or (len(f) == 6 and _digit(f[4], 0) and _digit(f[5], 1))):
            _refuse("only lines without their own values, or with colour 0-9 and line type 1-9 and no "
                    "layer, were checked (line %d)" % row.line)
    if row.kind in ("circle", "ellipse"):
        values_ok = f[4:6] == ("0", "0") or (_digit(f[4], 0) and _digit(f[5], 1))
        if row.note or not values_ok or f[6:8] != ("-11", "e") or float(f[2]) != 0 or float(f[3]) != 360 \
                or float(f[8]) == 0 or (row.kind == "circle" and float(f[8]) < 0) \
                or (row.kind == "ellipse" and not 0.1 <= float(f[9]) <= 1.0):  # section 3-11
            _refuse("only full circles and ellipses '0 360 c t -11 e r' with colour 0-9 and line type 1-9 "
                    "(or '0 0') were checked (line %d)" % row.line)
    if row.kind == "text":
        reference, text_type = divmod(int(f[5]), 100)
        # 左中 and 右中 pass here only for text input rows 25006 06; _plan lets those rows
        # through in a symbol whose scale the mouse gives only (sk77, sk78).
        # 中下 and 中上 pass here; _plan lets them through in the samples' rows only.
        references = {0, _MIDDLE_BOTTOM} | _PLACED_REFERENCES | (_SIDE_REFERENCES if row.code1 == _MOUSE_TEXT_INPUT else set())
        if row.code1 in _TEXT_INPUT:
            references.add(_MIDDLE_TOP)
        if reference not in references or (reference and reference not in _REFERENCES) \
                or not 1 <= text_type <= 10 \
                or (len(f) == 7 and f[6] != "-11"):
            _refuse("only text types 1-10, with the reference point 中中, 中下 or none (左中 and 右中 in text "
                    "input rows 25006 06), on the writing layer (-11 or no layer) were checked (line %d)"
                    % row.line)
        if not row.text or '"' in row.text or row.text.startswith("$"):
            _refuse("text with fonts or changes was not checked (line %d)" % row.line)


def _checked_angle(theta):
    """The angles of the pointed lines of the samples of #104 stage 8: 0 and 30 degrees."""
    return theta == 0 or math.isclose(theta, math.pi / 6, rel_tol=0, abs_tol=1e-12)


def _stage8_arcs(plan, theta, stretch, from_end):
    """The pointed arcs of 104-s8b q13, 104-s8c q01-q03 and 104-s8e u01-u04: turned with the line, on a line
    of 0 or 30 degrees, first the cut rows (110 10 alone, 110 01 and 101 10, or 110 01 alone), then lines
    01 01 and quadrilateral or triangle solids a1.  The arcs 01 01: the half arcs 0-180, 180-360, -90-90 and
    90-270, arcs across 0 degrees, and arcs across 180 degrees within 90-270, with the writing values or
    their own; the arcs 01 00: -90-90 and 90-270 with the writing values."""
    if from_end or stretch != 1 or not _checked_angle(theta):
        return False
    lines = [(row.code1, row.code2) for kind, row, _ in plan if kind == "line"]
    cuts = [c for c in lines if c != (1, 1)]
    if cuts not in ([(110, 10)], [(110, 1), (101, 10)], [(110, 1)]) or lines[:len(cuts)] != cuts:
        return False
    for kind, row, _ in plan:
        if kind == "line" or (kind == "solid" and row.fields[7] == "a1"):
            continue
        if kind != "arc":
            return False
        begin, end = _floats(row.fields[2:4])
        sideways = (begin, end) in ((-90, 90), (90, 270))
        if (row.code1, row.code2) == (1, 0):
            if not sideways or row.fields[4:6] != ("0", "0"):
                return False
        elif (row.code1, row.code2) != (1, 1) or not (
                sideways or (begin, end) in ((0, 180), (180, 360)) or begin < 0 < end or 90 <= begin < 180 < end <= 270):
            return False
    return True


def _check_pointed_arc(plan, theta, stretch, from_end):
    """Restrict the new combinations to q01-q09 and q11 of stage 7, and the arcs of stage 8, before editing."""
    if _stage8_arcs(plan, theta, stretch, from_end):
        return
    lines = [(row.code1, row.code2) for kind, row, _ in plan if kind == "line"]
    if (len(plan) != 8 or lines != [(110, 1), (101, 10)] + [(1, 1)] * 5
            or plan[-1][0] != "arc" or any(len(row.fields) != 4 for _, row, _ in plan[:-1])
            or float(plan[0][1].fields[2]) != 0 or float(plan[1][1].fields[0]) != 3):
        _refuse("unverified pointed arc and cut rows")
    f = plan[-1][1].fields
    if f[4:6] != ("0", "0") or float(f[8]) != 3:
        _refuse("pointed arcs require inherited writing values and radius 3")
    shape = tuple(_floats(f[:4]))
    slant = math.isclose(theta, math.pi / 6, rel_tol=0, abs_tol=1e-12)
    if shape == (0, 0, 0, 270):
        if from_end:
            valid = theta == 0 and stretch == 1
        else:
            valid = theta == 0 or slant or (stretch == 1 and theta in (math.pi / 2, math.pi))
    elif shape == (0, 0, 45, 200):
        valid = not from_end and stretch == 1 and (theta == 0 or slant)
    else:
        valid = shape == (1, 1, 0, 270) and not from_end and stretch == 1 and slant
    if not valid:
        _refuse("unverified pointed arc, direction or scale")


def _pointed(doc, index, point, plan, stretch, whole, from_end, positioned=False):
    """Origin, angle and ends of the pointed line, and its attributes.  stretch is the
    horizontal scale: the cut widens by it (sk80, sk81, sk95).  positioned: the instruction
    count 2, where point is the position given after the line, and the origin is its foot on
    the line (104-s8a q08-q11); from_end turns the symbol and the redrawn line round (q12)."""
    entity = doc.entities[index]
    if entity.entity_type != "LINE":
        _refuse("the pointed line is not a line")
    a = entity.attributes
    if any(copy for _, _, copy in plan) and a["pen_width"] != 0:
        _refuse("copying a line width was not checked with samples")
    if a["pen_style"] != 1 and any(kind == "line" and (row.code1, row.code2) == (101, 1) and len(row.fields) == 6
                                   for kind, row, _ in plan):
        # q11 pointed at a solid line: its own line type 1 and the line's were the same
        _refuse("rows 101 01 with own values were checked on a solid pointed line only")
    (sx, sy), (ex, ey) = doc.line_points(index, units="paper")
    dx, dy = ex - sx, ey - sy
    length = math.hypot(dx, dy)
    if length == 0:
        _refuse("the pointed line has no length")
    theta = math.atan2(dy, dx)
    if (from_end or not _checked_angle(theta)) and any(
            (kind == "text" and (row.code1 in _TEXT_INPUT or _shrunk(row))) or kind == "point"
            or (row.code1, row.code2) == _UNDERLINE for kind, row, _ in plan):
        # 0 degrees: 104-s8b q07, q08, 104-s8c q06; 30 degrees: 104-s8e u05, u11, u13
        _refuse("text input and change rows, text ending in ^1, rows 300 302 and points on a pointed line were "
                "checked on a 0 degree line and a 30 degree line only, without from_end")
    if any(kind == "arc" for kind, _, _ in plan):
        _check_pointed_arc(plan, theta, stretch, from_end)
        if from_end:
            # _check_pointed_arc lets from_end through on a horizontal line only (q11), so the
            # y values need no swap; this must change if other angles are ever allowed
            sx, ex = ex, sx
            dx, theta = -dx, math.pi
    elif positioned and stretch != 1:
        _refuse("a symbol with the instruction count 2 was checked at the scale 1 only")
    elif positioned and from_end:
        if theta != 0:
            _refuse("from_end with the instruction count 2 was checked on a horizontal line only (q12)")
        sx, sy, ex, ey = ex, ey, sx, sy
        dx, dy, theta = -dx, -dy, math.pi
    elif from_end or stretch < 0:
        _refuse("from_end or a negative scale requires a verified pointed arc")
    elif not 0 <= theta < math.pi / 2:
        # The samples pointed at lines of 0 and 30 degrees drawn left to right, near
        # the start, and then gave the position nearer the end (section 2-2).
        _refuse("only pointed lines of 0 up to 90 degrees, drawn left to right, were checked with samples")
    ux, uy = dx / length, dy / length
    t = (point[0] - sx) * ux + (point[1] - sy) * uy
    if not positioned and abs((point[0] - sx) * uy - (point[1] - sy) * ux) > 0.001:
        _refuse("point must be on the pointed line (within 0.001 mm), as in the samples")
    if not 0 < t < length:
        _refuse("the foot of point on the pointed line must be between its ends" if positioned
                else "point must be between the ends of the pointed line")
    if not whole:
        left = right = None
        for kind, row, _ in plan:
            if kind == "line" and row.code1 % 100 == 10:
                left = t + stretch * float(row.fields[2])
            elif kind == "line" and row.code2 == 10:
                right = t + stretch * float(row.fields[0])
        if stretch < 0:  # q05, q06: the two remaining parts overlap
            left, right = right, left
        if not (0 < left < length if right is None else 0 < left <= right < length):
            _refuse("the symbol does not fit on the pointed line")
    origin = (sx + t * ux, sy + t * uy)
    source = dict(color=a["pen_color"], linetype=a["pen_style"], layer=a["layer"],
                  layer_group=a["layer_group"])
    return origin, theta, ((sx, sy), (ex, ey)), source
