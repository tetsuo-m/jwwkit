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
    "instruction_count": "指示回数が、説明にある値（整数の 0・1・2・10）ではない",
    "missing_name": "見出しの行に、データ名がない",
    "unexplained_row": "説明にない書き方の行がある",
    "unknown_control_code": "説明にない制御コードがある",
    "no_separator": "区切りの行（990〜999）がないまま、グループかファイルが終わった",
    "line_before_symbol": "記号の前に、説明にない行がある（記号の番号がずれているかもしれない）",
    "too_many_parts": "線・円・文字などの部材が 60 を超える（Jw_cad は 60 を超える部材を無視する）",
}

#: Note attached to groups whose declared count differs from the symbols found.
COUNT_DIFFERS_NOTE = "データ数と記号の数が違う。Jw_cad に付いてくるデータにもあり、Jw_cad はそのデータを使えている。"

_FILE_NAME = re.compile(r"JW_OPT4([B-Z]?)\.DAT", re.IGNORECASE)
_NUMBER = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)")
_INTEGER = re.compile(r"\d+")
_SEPARATOR = re.compile(r"99\d")
_LAYER = re.compile(r"-?[0-9A-Fa-f]{1,3}")
_SOLID = re.compile(r"[ab]\d+")
_BASES = {0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 20}
_CIRCLE_CODE2 = _BASES | {11, 12, 13, 14}  # section 3-9: 1* in code (2) reverses arcs
_COMMANDS = {"11400", "12930"}  # section 10 lists only these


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
    unexplained_lines: tuple[int, ...]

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
        """Read one file.  Names that Jw_cad does not read and bytes that are
        not Shift_JIS (cp932) are refused."""
        path = Path(path)
        if not _FILE_NAME.fullmatch(path.name):
            raise ValueError("Jw_cad reads line-symbol data only from JW_OPT4.DAT and JW_OPT4B.DAT to JW_OPT4Z.DAT")
        size = path.stat().st_size
        if size > MAX_FILE_BYTES:
            raise ValueError("Line-symbol file is too large")
        raw = path.read_bytes()
        try:
            text = raw.decode("cp932")
        except UnicodeDecodeError as exc:
            raise ValueError(f"Line-symbol file is not valid Shift_JIS (cp932) at byte {exc.start}") from None
        groups, outside = _parse(text.splitlines())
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
        for s in self.symbols():
            for code in sorted({r for r, _ in s.reasons}):
                reasons[code] = reasons.get(code, 0) + 1
            for r in s.rows:
                rows[r.kind] = rows.get(r.kind, 0) + 1
        symbols = self.symbols()
        return {
            "letter": self.letter, "bytes": self.size, "groups": len(self.groups), "symbols": len(symbols),
            "readable": sum(s.readable for s in symbols), "unreadable": sum(not s.readable for s in symbols),
            "unreadable_reasons": dict(sorted(reasons.items())),
            "count_differs_groups": sum(g.count_differs for g in self.groups),
            "unexplained_lines": len(self.unexplained_lines) + sum(len(g.unexplained_lines) for g in self.groups),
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
                            "unexplained_lines": list(g.unexplained_lines),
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


def _is_group_header(lines, i):
    """A '#' line followed by a count line and a separator line (section 1)."""
    if not lines[i].lstrip().startswith("#"):
        return False
    rest = [j for j in range(i + 1, len(lines)) if lines[j].strip()][:2]
    return (len(rest) == 2 and _INTEGER.fullmatch(lines[rest[0]].split()[0]) is not None
            and len(lines[rest[0]].split()) == 1
            and _SEPARATOR.fullmatch(lines[rest[1]].strip()) is not None)


def _parse(lines):
    groups, outside = [], []
    i, n = 0, len(lines)
    while i < n:
        if not lines[i].strip():
            i += 1
            continue
        if _is_group_header(lines, i):
            group, i = _parse_group(lines, i)
            groups.append(group)
            continue
        if not lines[i].lstrip().startswith("#"):
            outside.append(i + 1)
        i += 1
    return tuple(groups), tuple(outside)


def _next_nonblank(lines, i):
    while i < len(lines) and not lines[i].strip():
        i += 1
    return i


def _parse_group(lines, i):
    name_line = i
    name = lines[i].lstrip()[1:].rstrip()
    i = _next_nonblank(lines, i + 1)
    declared = int(lines[i].split()[0])
    i = _next_nonblank(lines, i + 1) + 1  # the separator after the count
    symbols, unexplained, pending = [], [], []
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if _is_group_header(lines, i):
            break
        tokens = s.split()
        if s.startswith("#"):
            i += 1
            continue
        if _NUMBER.fullmatch(tokens[0]) and (len(tokens) == 1 or not _NUMBER.fullmatch(tokens[1])) \
                and not _SEPARATOR.fullmatch(s):
            symbol, i = _parse_symbol(lines, i, len(symbols) + 1, pending)
            symbols.append(symbol)
            pending = []
            continue
        unexplained.append(i + 1)
        pending.append(i + 1)
        i += 1
    group = LineSymbolGroup(name, name_line + 1, declared, tuple(symbols), tuple(unexplained))
    return group, i


def _parse_symbol(lines, i, number, pending):
    header = lines[i].strip()
    start = i + 1
    first = header.split()[0]
    name = header[len(first):].strip()
    reasons = [("line_before_symbol", n) for n in pending]
    count = int(first) if _INTEGER.fullmatch(first) else None
    if count not in (0, 1, 2, 10):
        reasons.append(("instruction_count", start))
    if not name:
        reasons.append(("missing_name", start))
    rows, comments, separator = [], 0, None
    i += 1
    while i < len(lines):
        s = lines[i].strip()
        if not s:
            i += 1
            continue
        if _is_group_header(lines, i):
            break
        if s.startswith("#"):
            comments += 1
            i += 1
            continue
        if _SEPARATOR.fullmatch(s):
            separator = int(s)
            i += 1
            break
        parsed = _parse_row(s.split(), lines[i].rstrip(), i + 1)
        if isinstance(parsed, str):
            reasons.append((parsed, i + 1))
        else:
            rows.append(parsed)
        i += 1
    if separator is None:
        reasons.append(("no_separator", start))
    parts = sum(r.kind not in _CONTROL_KINDS for r in rows)
    if parts > MAX_PARTS:
        reasons.append(("too_many_parts", start))
    return LineSymbol(number, start, count, name, separator, tuple(rows), comments, tuple(reasons)), i


_CONTROL_KINDS = {"origin_shift", "scale", "real_size", "mouse_scale", "next_symbol", "command"}


def _code(token):
    return int(token) if _INTEGER.fullmatch(token) else None


def _valid_code(value, *, circle_code2=False, text_code1=False):
    """Families of control codes described in sections 2-9."""
    if value is None:
        return False
    bases = _CIRCLE_CODE2 if circle_code2 else _BASES
    if value < 100:
        return value in bases
    if value < 300:
        return value % 100 in bases  # section 4: 1xx / 2xx take pointed-line attributes
    if value < 400:
        return (value // 10) % 10 in (0, 1, 2) and value % 10 <= 8  # 300: text-relative position
    if text_code1 and 20000 <= value < 27000:
        return (value // 1000) % 10 in (0, 1, 2, 5, 6) and (value // 100) % 10 == 0 and value % 100 in _BASES
    return False


def _numbers(tokens):
    return all(_NUMBER.fullmatch(t) for t in tokens)


def _note(tokens):
    """Text written after a row's values.  The explanation writes notes that
    way itself (section 6 example, section 10 list); a note must not start
    with a number, so that a value is never taken for a note."""
    if tokens and _NUMBER.fullmatch(tokens[0]):
        return False
    return " ".join(tokens) or None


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
        if not (_valid_code(code1, text_code1=True) and _valid_code(code2)):
            return "unknown_control_code"
        return _row("text", line, code1, code2, t[2:quote], None, raw, raw[raw.index('"') + 1:])
    circle = len(rest) >= 4 and rest[3] in ("e", "E")
    if not (_valid_code(code1) and _valid_code(code2, circle_code2=circle)):
        return "unknown_control_code"
    # section 6: points (layer may be left out) and point markers
    if rest and re.fullmatch(r"3000[0-3]", rest[0]):
        if len(t) >= 11 and t[9] == "c":
            ok = _INTEGER.fullmatch(t[7]) and _LAYER.fullmatch(t[8]) and re.fullmatch(r"-?\d+", t[10])
            note = _note(t[11:])
            return _row("point_marker", line, code1, code2, t[2:11], note, raw) if ok and note is not False                 else "unexplained_row"
        if len(t) >= 8 and _INTEGER.fullmatch(t[7]):
            n = 9 if len(t) >= 9 and _LAYER.fullmatch(t[8]) else 8
            note = _note(t[n:])
            if note is not False:
                return _row("point", line, code1, code2, t[2:n], note, raw)
        return "unexplained_row"
    # section 3: circles and arcs; a negative radius and a flatness make an ellipse
    if circle:
        if len(t) < 11 or not (_numbers(rest[:2]) and _LAYER.fullmatch(rest[2]) and _NUMBER.fullmatch(t[10])):
            return "unexplained_row"
        if float(t[10]) < 0:
            if len(t) < 12 or not _NUMBER.fullmatch(t[11]) or (note := _note(t[12:])) is False:
                return "unexplained_row"
            return _row("ellipse", line, code1, code2, t[2:12], note, raw)
        if float(t[10]) == 0 or (note := _note(t[11:])) is False:
            return "unexplained_row"
        return _row("circle", line, code1, code2, t[2:11], note, raw)
    # section 7: solids
    if len(rest) >= 4 and _SOLID.fullmatch(rest[3]):
        if rest[3] not in ("a1", "a2", "a3", "a4", "a5", "a6", "a7", "b1", "b5", "b6"):
            return "unexplained_row"
        note = _note(t[15:])
        if len(t) >= 15 and _numbers(rest[:2]) and _LAYER.fullmatch(rest[2]) and _numbers(t[10:15])                 and note is not False:
            return _row("solid", line, code1, code2, t[2:15], note, raw)
        return "unexplained_row"
    # sections 2 and 4: lines, optionally with colour and line type, then layer
    n = 6
    if len(t) >= 8 and _numbers(t[6:8]):
        n = 9 if len(t) >= 9 and _LAYER.fullmatch(t[8]) else 8
    note = _note(t[n:])
    if note is False:
        return "unexplained_row"
    return _row("line", line, code1, code2, t[2:n], note, raw)
