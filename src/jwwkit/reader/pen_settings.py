"""線色ごとの画面とプリンタ出力の設定を、JWW のヘッダーから読む（Issue #120）。読むだけ。

並びは公式の説明（jwdatafmt.txt）の「色番号ごとの画面表示色、線幅」「色番号ごとのプリンタ出力色、線幅、実点半径」と、
「線描画の最大幅」に従う。値の意味は、Jw_cad 10.03.6 で 1 か所ずつ変えて保存した見本で確かめた（VERIFICATION.md の 35）。
- 線色 1〜8：画面の線幅、プリンタ出力の色・線幅・点の半径
- 9 番：プリンタ出力の［グレー］（表示のみレイヤ）の色。画面の色の 0 番は背景、9 番は［グレー］
- 線幅の単位：線描画の最大幅が -300 なら 1/100 mm（見本）、0 か正ならドット（#120 から。正は 100 だけを見本で確かめた）。
  ほかの負の値（-500、-100、-13 など）は、単位を確かめていないので拒否する（Issue #137）。JWW のこの値は JWF の
  S_COMM_2 の②と同じ数ではない（120-r2 の w05：②が -100 のとき JWW は -300、②が 100 のとき JWW は 100）。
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


# The only negative max draw width seen with "line width in 1/100 mm" checked in a Jw_cad sample (#120: every
# checked sample, while the JWF export showed -100). Other negative values (-500, -100, -13 in the drawings
# counted for #137) are refused until a sample shows what they mean. The official description (jwdatafmt.txt)
# writes, with "1/100 mm" set, -101 before Ver.6.00 and from Ver.6.00 -(width before the switch + 200) when that
# width is > 0, else -(its magnitude + 400); its text gives the ranges -201..-300 and -401..-500. Without the
# check it writes the max draw width as is, and Jw_cad's dialog takes 1..100 (dots) or -1..-100 (1/N mm) there,
# so -100 and -13 may be such a 1/N mm with the check off. None of this is shown by a sample yet.
HUNDREDTH_MM_MAX_DRAW_WIDTH = -300


def _width_unit(max_draw_width):
    """The unit of the printer widths from the max draw width. 0 and positive values are the dot unit, as since
    #120 and as ezjww reads them (100 is shown by samples; 0, in 39 v700 drawings, is outside the dialog's ranges
    and unverified). Of the negative values only the one checked in samples is taken (#137)."""
    if max_draw_width >= 0:
        return 'dot'
    if max_draw_width == HUNDREDTH_MM_MAX_DRAW_WIDTH:
        return 'hundredth_mm'
    raise ValueError(f'Unverified line width unit (max draw width {max_draw_width}; only '
                     f'{HUNDREDTH_MM_MAX_DRAW_WIDTH} is verified as 1/100 mm), so the pen settings are refused; the drawing itself '
                     'is read and written as before')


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
