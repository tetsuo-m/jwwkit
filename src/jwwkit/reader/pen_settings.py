"""線色ごとの画面とプリンタ出力の設定を、JWW のヘッダーから読む（Issue #120）。読むだけ。

並びは公式の説明（jwdatafmt.txt）の「色番号ごとの画面表示色、線幅」「色番号ごとのプリンタ出力色、線幅、実点半径」と、
「線描画の最大幅」に従う。値の意味は、Jw_cad 10.03.6 で 1 か所ずつ変えて保存した見本で確かめた（VERIFICATION.md の 35）。
- 線色 1〜8：画面の線幅、プリンタ出力の色・線幅・点の半径
- 9 番：プリンタ出力の［グレー］（表示のみレイヤ）の色。画面の色の 0 番は背景、9 番は［グレー］
- 線幅の単位：線描画の最大幅が -201〜-300・-401〜-500・-100 なら 1/100 mm、0 か正ならドット（#120 から。正は 100
  だけを見本で確かめた）。1/100 mm の範囲は、公式の説明の式と、見本（137-p1b の -250・-300、137-p2b の -450・-500・-100）
  による（Issue #137）。-1〜-99 は 1/N mm（N は 100 でない）なので、N を理由に書いて拒否する。ほかの負の値も
  拒否する（-101 と -400 は、公式の説明に出てくるが見本がない、と理由を分ける）。
  JWW のこの値は JWF の S_COMM_2 の②と同じ数ではない（120-r2 の w05：②が -100 のとき JWW は -300、②が 100 のとき
  JWW は 100。137-p2b：チェックがオフのときだけ、②は欄の値と同じ）。
確かめていない値（プリンタ出力の 0 番、9 番の線幅と点の半径、画面の色の 1〜8 番、画面の線幅の 0 番と 9 番、最大幅そのもの、
印刷の dpi、実点を指定半径で出力するかのチェック、SXF の拡張の色）は返さない。最大幅が 0 の図面は、#120 のとおりドットとする（ezjww も同じ。0 の意味は、公式の説明にも見本にもない）。v700 だけで返す。返す値を ezjww の値と照合し、合わなければ拒否する（返さない値は照合しない）。
"""
import math
import struct

COLORS = 10
# From the end of the memo string to the "max draw width" DWORD (the dummy DWORD just before it ends there).
# The same in every v700 sample checked (#120). Only the unit taken from its sign is compared with ezjww.
MAX_DRAW_WIDTH_FROM_MEMO_END = 2456
# Inside the header block of 664 + 100 bytes: parallel line spacings 10 x 8 and the both-sides end 8, then
# the screen pens 10 x (color 4 + width 4), then the printer pens 10 x (color 4 + width 4 + point radius 8).
SCREEN_PENS_IN_BLOCK = 10 * 8 + 8
PRINTER_PENS_IN_BLOCK = SCREEN_PENS_IN_BLOCK + COLORS * 8
BLOCK_SIZE = 664 + 100


def _positions(raw):
    """(version, memo end, start of the 664 + 100 byte block) by the same header layout the reader uses."""
    from jwwkit.reader.archive import Cursor, header_layout
    c = Cursor(raw)
    c.take(8)
    version, = c.unpack('<I')
    c.string(preserve_header_bytes=True)
    memo_end = c.pos
    layout = header_layout(version)
    if [step for step in layout if step == ('skip', BLOCK_SIZE)] != [('skip', BLOCK_SIZE)]:
        raise ValueError('The pen settings block is not a single step of the header layout')
    for step in layout:
        if step[0] == 'skip':
            if step[1] == BLOCK_SIZE:
                return version, memo_end, c.pos
            c.take(step[1])
        else:
            for _ in range(step[2]):
                c.string(preserve_header_bytes=True)
                c.take(step[3])
    raise ValueError('The pen settings block was not found in the header layout')


def read_pen_fields(raw):
    """The raw header fields: screen colors and widths, printer colors, widths and point radii (0..9), and the
    max draw width. Reads only; no meaning is given here."""
    version, memo_end, block = _positions(raw)
    screen = [struct.unpack_from('<II', raw, block + SCREEN_PENS_IN_BLOCK + 8 * n) for n in range(COLORS)]
    printer = [struct.unpack_from('<IId', raw, block + PRINTER_PENS_IN_BLOCK + 16 * n) for n in range(COLORS)]
    max_draw_width, = struct.unpack_from('<i', raw, memo_end + MAX_DRAW_WIDTH_FROM_MEMO_END)
    return dict(version=version, screen_colors=[s[0] for s in screen], screen_widths=[s[1] for s in screen],
                printer=[dict(color=p[0], width=p[1], point_radius=p[2]) for p in printer],
                max_draw_width=max_draw_width)


# The max draw widths taken as "line width in 1/100 mm" (Issue #137). The official description (jwdatafmt.txt)
# writes, with "1/100 mm" checked, -101 before Ver.6.00, and from Ver.6.00 -(width before the switch + 200) when
# that width is > 0, else -(its magnitude + 400); its text gives the ranges -201..-300 and -401..-500 (a width of 0
# would give -400, outside that text). Samples show both sides: -250 and -300 (137-p1b, #120) and -450 and -500
# (137-p2b r3, r2). Without the check Jw_cad writes the dialog's value as is, and the dialog takes -1..-100 there
# as 1/N mm: r1 shows -100 written so. That its widths are in 1/100 mm is read from the widths, not shown alone:
# r2 (-100, then the check on) keeps r1's widths and r3 (-50, then on) doubles them, as converting 1/50 mm to
# 1/100 mm would. -1..-99 (1/N mm, N != 100; -13 in r4) are refused with N named, until someone needs them.
# -101 and -400 appear in the description but no sample shows them; other negative values are outside it.
HUNDREDTH_MM_RANGES = ((-300, -201), (-500, -401))
HUNDREDTH_MM_UNCHECKED = -100


def _width_unit(max_draw_width):
    """The unit of the printer widths from the max draw width. 0 and positive values are the dot unit, as since
    #120 and as ezjww reads them (100 is shown by samples; 0, in 39 v700 drawings, is outside the dialog's ranges
    and unverified). Of the negative values, those of the official description's 1/100 mm ranges and -100 are
    1/100 mm (#137)."""
    if max_draw_width >= 0:
        return 'dot'
    if max_draw_width == HUNDREDTH_MM_UNCHECKED or any(low <= max_draw_width <= high
                                                       for low, high in HUNDREDTH_MM_RANGES):
        return 'hundredth_mm'
    if max_draw_width > HUNDREDTH_MM_UNCHECKED:
        reason = f'1/N mm (N={-max_draw_width}) with the "1/100 mm" check off; only N=100 is taken as 1/100 mm'
    else:
        reason = ('in the official description (-101 before Ver.6.00, -400 from a width of 0) but not shown by a '
                  'sample' if max_draw_width in (-101, -400) else 'outside the ranges of the official description')
        reason += '; -100, -201..-300 and -401..-500 are 1/100 mm'
    raise ValueError(f'Unverified line width unit (max draw width {max_draw_width}; {reason}), so the pen '
                     'settings are refused; the drawing itself is read and written as before')


def _check_against_ezjww(own, native):
    """Refuse unless ezjww reads the same values for everything returned (#120, owner's choice A): the screen
    widths and printer pens of line colors 1-8, the printer pen 9 color, screen colors 0 and 9, and the width
    unit. Values not returned are not compared: ezjww drops the high byte of a printer color, and 14 v700
    drawings write 0x02000000 as printer color 0, which is not returned."""
    pens, colors = native.get('pens'), native.get('pen_colors')
    if not isinstance(pens, dict) or not isinstance(colors, list) or len(colors) < COLORS:
        raise ValueError('ezjww returned no pen settings for this drawing, so they cannot be cross-checked')
    printer = list(pens.get('printer') or ())
    widths = list(pens.get('screen_widths') or ())
    if len(printer) < COLORS or len(widths) < COLORS or not all(isinstance(p, dict) for p in printer):
        raise ValueError('ezjww returned too few pen settings, so they cannot be cross-checked')
    width_unit = _width_unit(own['max_draw_width'])
    lines = range(1, 9)
    pairs = (('screen widths', [own['screen_widths'][n] for n in lines], [widths[n] for n in lines]),
             ('printer pens', [own['printer'][n] for n in lines],
              [dict(color=printer[n].get('color'), width=printer[n].get('width'),
                    point_radius=printer[n].get('point_radius')) for n in lines]),
             ('printer gray color', own['printer'][9]['color'], printer[9].get('color')),
             ('screen colors', [own['screen_colors'][0], own['screen_colors'][9]], [colors[0], colors[9]]),
             ('width unit', width_unit, pens.get('width_unit')))
    for name, mine, theirs in pairs:
        if mine != theirs:
            raise ValueError(f'Pen settings do not match ezjww ({name}), so they are refused')
    return width_unit


def _color(value, where):
    # COLORREF: red in the low byte, then green, then blue (#120 samples w02, v2). A value with the high byte
    # set is unobserved.
    if value > 0xFFFFFF:
        raise ValueError(f'Unverified color value {value} ({where}), so the pen settings are refused')
    return dict(red=value & 0xFF, green=(value >> 8) & 0xFF, blue=(value >> 16) & 0xFF, value=value)


def pen_settings(raw, native):
    """The checked pen settings of a v700 drawing's bytes, cross-checked with ezjww's header (native: dict with
    'pens' and 'pen_colors')."""
    own = read_pen_fields(raw)
    if own['version'] != 700:
        raise ValueError(f'Pen settings are verified only for v700 drawings (this is v{own["version"]})')
    _width_unit(own['max_draw_width'])  # refuse an unverified unit before the cross-check (#137)
    width_unit = _check_against_ezjww(own, native)
    for n in range(1, 9):
        p = own['printer'][n]
        if not math.isfinite(p['point_radius']):
            raise ValueError(f'Unverified point radius (printer pen {n}), so the pen settings are refused')
    return dict(
        line_colors={n: dict(screen_width=own['screen_widths'][n],
                             printer_color=_color(own['printer'][n]['color'], f'printer pen {n}'),
                             printer_width=own['printer'][n]['width'],
                             printer_point_radius=own['printer'][n]['point_radius'])
                     for n in range(1, 9)},
        printer_gray_color=_color(own['printer'][9]['color'], 'printer pen 9'),
        screen_background_color=_color(own['screen_colors'][0], 'screen color 0'),
        screen_gray_color=_color(own['screen_colors'][9], 'screen color 9'),
        width_unit=width_unit)
