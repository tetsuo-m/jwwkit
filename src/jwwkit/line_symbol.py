"""Read-only line-symbol data (JW_OPT4*.DAT) used by Jw_cad's 線記号変形.

The rules follow the explanation that Jw_cad ships inside its own JW_OPT4.DAT
("データの説明" sections 1-10).  Rows written in a way the explanation does not
describe are not guessed: the symbol is returned as unreadable, with reasons.
This module only reads; it never draws or writes anything.
"""
from dataclasses import dataclass
from pathlib import Path
import re

__all__ = [
    "LINE_SYMBOL_REASONS", "LineSymbol", "LineSymbolFile", "LineSymbolGroup", "LineSymbolRow",
    "list_line_symbol_files",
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
_COMMANDS = {"11400", "12930"}  # section 10 lists only these
_CONTROL_HEAD = re.compile(r"500|700|800|75[01]|76[0-8]|10000|11400|12930")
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
            symbol, i = self.symbol(i, len(symbols) + 1, uncertain_from)
            symbols.append(symbol)
            if uncertain_from is None and ({c for c, _ in symbol.reasons} & _SHIFTING
                                           or symbol.instruction_count is None):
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
        count = int(first) if _INTEGER.fullmatch(first) else None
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
        if isinstance(row, LineSymbolRow) and not _INTEGER.fullmatch(row.fields[0]):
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
        return "unexplained_row"
    # sections 2 and 4: lines, optionally with colour and line type, then layer
    if not _valid_codes("line", code1, code2):
        return "unknown_control_code"
    n = 6
    if len(t) >= 8 and _numbers(t[6:8]):
        n = 9 if len(t) >= 9 and _LAYER.fullmatch(t[8]) else 8
    note = _note(t[n:])
    if note is False or (n == 8 and len(t) > 8 and _HEX_WORD.fullmatch(t[8])):
        return "unexplained_row"
    return _row("line", line, code1, code2, t[2:n], note, raw)
