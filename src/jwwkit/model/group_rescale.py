"""群の縮尺を、実寸を保ったまま変える（Jw_cad の［縮尺・読取 設定］の「実寸固定」、#142）。

Jw_cad 10.03.6 の見本（1/50 から 1/100・1/30・1/20）で確かめた決まりだけを使う。
- 倍率 f は「元の分母 / 新しい分母」を先に計算し、紙面の値にそのまま掛ける（最後の桁まで見本と同じ）。
- 線・円・だ円・円弧・だ円の弧・点・ソリッド・円のソリッド・ハッチの線：位置と半径に f を掛ける。扁平率・傾き・角度は
  変えない（だ円の弧は #151、151-s4。最後の桁まで見本と同じ）。
- ブロックを置いたもの：置いた位置と、その倍率に f を掛ける。ブロックの定義は変えない。
- 点マーカー（点の scale）：scale_point_markers=True のときだけ f を掛ける（画面の「点マーカサイズ変更」）。
- 文字サイズ変更（scale_text_size=True、画面の「文字サイズ変更」）：文字の始点・終点・幅・高さ・字間に f を掛け、
  文字種を 0 にする。角度のある文字は、角度を換算した後の始点から終点への向きで計算し直す（#151、151-s3）。
  ブロックの定義の中の文字は変えない（151-s4 の x4n30 で、Jw_cad も定義を変えていなかった）。
  Jw_cad と最後の桁が違うことがある（151-s3 の 1/30 で、位置は最大 6e-14、大きさは最大 3e-14 ほど、角度は最大 2e-13 度ほど）。
- 文字（角度 0）：大きさ・文字種・字間は変えず、文字の中心（横は始点と終点のまん中、縦は始点から高さの半分）に
  f を掛けた所へ動かす。半角のかなを含む文字も同じ（#151、151-s1b）。
- 縦書きの文字（要素の印 flag の 32 の位。角度 0 と、印 32 のちょうど 90°）：高さの代わりに幅 size_x を使って、同じように動かす（#151）。
- 角度のある文字：回転した文字の枠の中心（始点から、文字の向きに長さの半分、直角に高さの半分）に f を掛けた所へ
  動かし、角度は換算した後の始点から終点への向きで計算し直す（#151）。Jw_cad と最後の桁が違うことがある
  （151-s1b で位置は最大 3e-14 ほど、角度も最後の桁）。
- ブロックの定義の中身は、線・円弧・円（だ円でないもの）・ソリッド・文字・点（仮点でないもの）・入れ子のブロック
  （中身も同じ範囲）を受け付ける（#151、151-s1b）。
- 寸法図形（#151、151-s4・151-s5。横・縦・30° の斜め・値が下側・補助線の長さが違うもの）：寸法線の端に f を掛ける。
  値の文字は、寸法線のまん中からの位置を、文字の向きに沿った成分と直角な成分に分け、直角な成分（寸法線との間あき）は
  そのまま、沿った成分は文字サイズ変更のときだけ f 倍にして、換算した寸法線のまん中から置き直す。角度と文字列は変えない。
  文字サイズ変更のときは、大きさと字間も f 倍にし、文字種を 0 にする。Jw_cad と最後の桁が違うことがある
  （位置は最大 1e-13、角度は最大 4e-13 度ほど）。寸法の外の補助の線・点は、ふつうの線・点として f 倍になる。
  SXF の印があるもの、中の補助の欄が 0 でないもの、値の文字がふつうの文字なら拒否する形か縦書きか要素の印が 16400 の
  ほかのもの、値の文字の角度が寸法線の向き（逆向きも含む）と合わないものか -180° より大きく 180° 以下のほかのもの、
  値の文字の中心が寸法線のまん中からずれたもの（文字の向きに沿って 1e-6 より大きく）、寸法線の長さが 0 のもの、
  文字サイズ変更のときに値の文字の字間が 0 でないもの（見本の字間は 0 だけ）は拒否する。
- 仮点（#151、151-s4・151-s5）：動かさない。点マーカサイズ変更のときは、見本で確かめていないので、仮点のある群を拒否する。
確かめていない形（角度のある縦書き、画像など）が群に 1 つでもあれば、何も変えずに拒否する。
群か、その中の層に保護（「／」「×」）があるときも拒否する。
"""
import copy
import math

from jwwkit.writer.preserved import entity_record

POINT_KEYS = {
    'LINE': (('start_x', 'start_y'), ('end_x', 'end_y')),
    'CIRCLE': (('center_x', 'center_y'),),
    'ARC': (('center_x', 'center_y'),),
    'POINT': (('x', 'y'),),
    'BLOCK': (('ref_x', 'ref_y'),),
    'SOLID': tuple((f'point{i}_x', f'point{i}_y') for i in (1, 2, 3, 4)),
    'CIRCLE_SOLID': (('center_x', 'center_y'),),
}

# 見本（b0、151-s1b）で確かめたブロックの定義の中身の種類。
DEFINITION_TYPES = frozenset(('LINE', 'ARC', 'CIRCLE', 'SOLID', 'TEXT', 'POINT', 'BLOCK'))
VERTICAL_FLAG = 32
# 見本で確かめた文字の要素の印（#151。151-s1b の 0・32 と、151-s2・151-s3 の合成の図面で確かめた値）。
# どの操作で付く印かは確かめていない。Jw_cad が縮尺の変更でその印の文字をどう動かすかだけを確かめた。
# 見本（142-s3・151-s4・151-s5）の寸法図形の値の文字の要素の印。
DIMENSION_TEXT_FLAGS = frozenset((16400,))
TEXT_FLAGS = frozenset((0, VERTICAL_FLAG, 2, 34, 2048, 2050, 2080, 16384, 16386, 16400, 16402, 16432, 17424, 18448))


def half_width_kana(character):
    return '\uff61' <= character <= '\uff9f'


def vertical(record):
    """Jw_cad の縦書きの文字は、字形の名前ではなく、要素の印 flag の 32 の位で記録される（151-s1b）。"""
    return bool(record['base']['flag'] & VERTICAL_FLAG)


def two_bytes(character):
    """CP932 で 2 バイトになる文字（全角の文字）か。CP932 で書けない文字は False（別の理由で拒否する）。"""
    try:
        return len(character.encode('cp932')) == 2
    except UnicodeEncodeError:
        return False


def text_refusal(record):
    """見本の文字は、半角の英数字・記号、全角の文字（CP932 で 2 バイト。142-s6）、半角のかな（151-s1b）からなり、
    文字種 0〜10、中身が空でないものだった。縦書きは、印 32 の角度 0 と 90° のもの（151-s1b・151-s2）と、合成の印 34・2080・16432 の角度 0 を確かめた。"""
    content = record['content']
    if content.startswith('^@'):
        return '画像や特別な文字（^@ で始まる文字）'
    if record['base']['flag'] not in TEXT_FLAGS:
        return f"要素の印が見本で確かめていない値の文字（印 {record['base']['flag']}）"
    if record['font_name'].startswith('@'):
        return '字形の名前が @ で始まる文字'
    if vertical(record) and record['angle'] != 0 and (record['base']['flag'] != VERTICAL_FLAG or record['angle'] != 90):
        return '角度のある縦書きの文字（見本で確かめた、印 32 の 90° のほか）'
    if record['angle'] == 0 and record['start_y'] != record['end_y']:
        return '角度 0 で始点と終点の高さが違う文字'
    if record['start_x'] == record['end_x'] and record['start_y'] == record['end_y']:
        return '始点と終点が同じ文字'
    if not -360 < record['angle'] < 360:
        return '角度が -360° より大きく 360° より小さいほかの文字'
    if record['angle'] != 0:
        direction = math.degrees(math.atan2(record['end_y'] - record['start_y'], record['end_x'] - record['start_x']))
        if not abs((direction - record['angle'] + 180) % 360 - 180) <= 1e-6:
            return '角度と、始点から終点への向きが合わない文字（1e-6° より大きく違うもの）'
    if not content:
        return '中身が空の文字'
    if not all(' ' <= c <= '~' or two_bytes(c) or half_width_kana(c) for c in content):
        return '半角の英数字・記号、全角の文字、半角のかなのほかの文字（改行など）を含む文字'
    if type(record['text_type']) is not int or not 0 <= record['text_type'] <= 10:
        return '文字種が 0〜10 のほかの文字（斜体・太字の印など）'
    return None


def definition_refusal(definition, definitions, seen=(), known=None):
    """ブロックの定義の中身が、見本で確かめた範囲か。入れ子は中身もたどる。known に定義ごとの結果を覚える。"""
    known = {} if known is None else known
    if definition is None or not definition.entities or definition.number in seen:
        return True
    if definition.number in known:
        return known[definition.number]
    refused = False
    for child in definition.entities:
        kind, geometry = child.entity_type, child.geometry
        if kind not in DEFINITION_TYPES:
            refused = True
        elif kind in ('ARC', 'CIRCLE') and geometry['flatness'] != 1:
            refused = True
        elif kind == 'POINT' and geometry['is_temporary']:
            refused = True
        elif kind == 'TEXT' and (geometry['content'].startswith('^@') or geometry['font_name'].startswith('@')
                                 or child.attributes['flag'] != 0):
            # 見本の定義の中の文字は、横書きのふつうの文字（要素の印 0）だけだった。
            refused = True
        elif kind == 'BLOCK' and definition_refusal(definitions.get(geometry['def_number']), definitions,
                                                    (*seen, definition.number), known):
            refused = True
        if refused:
            break
    known[definition.number] = refused
    return refused


def zero_record(record):
    return all(value in (0, False) for key, value in record.items() if key not in ('type', 'base'))


def dimension_refusal(record, scale_text_size=False):
    if scale_text_size and record['text']['spacing'] != 0:
        # 見本の値の文字の字間は 0 だけだったので、文字サイズ変更での字間の換算は確かめていない。
        return '文字サイズ変更のときの、値の文字の字間が 0 でない寸法図形'
    if record['sxf_mode'] != 0:
        return 'SXF の印のある寸法図形'
    if not all(zero_record(item) for item in (*record['aux_lines'], *record['aux_points'])):
        return '中の補助の欄が 0 でない寸法図形'
    text, line = record['text'], record['line']
    if text_refusal(text) or vertical(text) or text['base']['flag'] not in DIMENSION_TEXT_FLAGS:
        # ふつうの文字と同じ確かめ（画像・印・@ の字形・縦書き・使える字・文字種・角度の範囲と向き・始点と終点が同じ）。
        # 縦書きの値の文字は、見本にないので拒否する。
        return '値の文字が見本と違う形の寸法図形（ふつうの文字なら拒否する形・縦書き）'
    direction = math.degrees(math.atan2(line['end_y'] - line['start_y'], line['end_x'] - line['start_x']))
    if (line['start_x'], line['start_y']) == (line['end_x'], line['end_y']):
        return '寸法線の長さが 0 の寸法図形'
    if not abs(
            (direction - text['angle'] + 90) % 180 - 90) <= 1e-6:
        # 見本の値の文字は、どれも寸法線と同じ向き（または逆向き）だった。
        return '値の文字の角度が寸法線の向きと合わない寸法図形'
    if not -180 < text['angle'] <= 180:
        return '値の文字の角度が -180° より大きく 180° 以下のほかの寸法図形'
    angle = math.radians(text['angle'])
    middle_x, middle_y = (line['start_x'] + line['end_x']) / 2, (line['start_y'] + line['end_y']) / 2
    center_x, center_y = (text['start_x'] + text['end_x']) / 2, (text['start_y'] + text['end_y']) / 2
    if abs((center_x - middle_x) * math.cos(angle) + (center_y - middle_y) * math.sin(angle)) > 1e-6:
        # 見本の値の文字は、どれも寸法線のまん中にあった。ずらしたものの動きは確かめていない。
        return '値の文字が寸法線のまん中からずれた寸法図形'
    return None


def refusal(record, definitions, known=None, scale_point_markers=False, scale_text_size=False):
    """確かめていない形なら、その理由を返す。受け付ける形なら None。"""
    kind = record['type']
    if kind == 'DIMENSION':
        return dimension_refusal(record, scale_text_size)
    if kind == 'TEXT':
        return text_refusal(record)
    if kind == 'BLOCK':
        if definition_refusal(definitions.get(record['def_number']), definitions, known=known):
            return '見本で確かめていない要素（寸法図形・円のソリッド・だ円・仮点・画像や縦書きの文字など）を中に持つか、中身のないブロック'
    if kind == 'POINT' and record['is_temporary'] and scale_point_markers:
        return '点マーカサイズ変更のときの仮点（見本で確かめていない）'
    if kind == 'CIRCLE_SOLID' and (record['base']['pen_style'] != 101 or record['flatness'] != 1
                                   or record['arc_angle'] != 2 * math.pi):
        return '円のソリッドのうち、まるい円の全体のほかの形'
    if kind not in POINT_KEYS:
        return f'種類 {kind} の要素'
    return None


def rescaled(record, factor, scale_point_markers, scale_text_size=False):
    """換算した写しを返す（受け取った記録は変えない）。"""
    record = copy.deepcopy(record)
    kind = record['type']
    if kind == 'TEXT' and scale_text_size:
        # 文字サイズ変更：枠ごと f 倍する（151-s3。中心を f 倍して、f 倍した枠を戻すのと同じ）。
        for key in ('start_x', 'start_y', 'end_x', 'end_y', 'size_x', 'size_y', 'spacing'):
            record[key] *= factor
        record['text_type'] = 0
        if record['angle'] != 0:
            record['angle'] = math.degrees(math.atan2(record['end_y'] - record['start_y'],
                                                      record['end_x'] - record['start_x']))
    elif kind == 'TEXT' and record['angle'] != 0:
        # 回転した枠の中心を f 倍し、そこから枠を戻す。151-s1b で、ほかの順より多く最後の桁まで合った順。
        dx, dy = record['end_x'] - record['start_x'], record['end_y'] - record['start_y']
        length = math.hypot(dx, dy)
        cos, sin = dx / length, dy / length
        half_x, half_y = dx / 2, dy / 2
        height = record['size_x'] if vertical(record) else record['size_y']
        up_x, up_y = -height / 2 * sin, height / 2 * cos
        center_x = record['start_x'] + half_x + up_x
        center_y = record['start_y'] + half_y + up_y
        record['start_x'] = center_x * factor - (half_x + up_x)
        record['start_y'] = center_y * factor - (half_y + up_y)
        record['end_x'] = center_x * factor + (half_x - up_x)
        record['end_y'] = center_y * factor + (half_y - up_y)
        record['angle'] = math.degrees(math.atan2(record['end_y'] - record['start_y'],
                                                  record['end_x'] - record['start_x']))
    elif kind == 'DIMENSION':
        rescale_dimension(record, factor, scale_text_size)
    elif kind == 'POINT' and record['is_temporary']:
        pass  # 仮点は動かさない（151-s4・151-s5）
    elif kind == 'TEXT':
        half_width = (record['end_x'] - record['start_x']) / 2
        half_height = (record['size_x'] if vertical(record) else record['size_y']) / 2
        center_x = (record['start_x'] + record['end_x']) / 2
        center_y = record['start_y'] + half_height
        record['start_x'] = center_x * factor - half_width
        record['end_x'] = center_x * factor + half_width
        record['start_y'] = record['end_y'] = center_y * factor - half_height
    else:
        for x_key, y_key in POINT_KEYS[kind]:
            record[x_key] *= factor
            record[y_key] *= factor
        if kind in ('CIRCLE', 'ARC', 'CIRCLE_SOLID'):
            record['radius'] *= factor
        elif kind == 'BLOCK':
            record['scale_x'] *= factor
            record['scale_y'] *= factor
        elif kind == 'POINT' and scale_point_markers:
            record['scale'] *= factor
    if any(isinstance(v, float) and not math.isfinite(v) for v in record.values()):
        raise ValueError('換算後の値が有限ではありません')
    return record


def rescale_dimension(record, factor, scale_text_size):
    line, text = record['line'], record['text']
    middle_x, middle_y = (line['start_x'] + line['end_x']) / 2, (line['start_y'] + line['end_y']) / 2
    for key in ('start_x', 'start_y', 'end_x', 'end_y'):
        line[key] *= factor
    new_x, new_y = (line['start_x'] + line['end_x']) / 2, (line['start_y'] + line['end_y']) / 2
    angle = math.radians(text['angle'])
    cos, sin = math.cos(angle), math.sin(angle)
    along_factor = factor if scale_text_size else 1
    for end in ('start', 'end'):
        dx, dy = text[end + '_x'] - middle_x, text[end + '_y'] - middle_y
        along, across = (dx * cos + dy * sin) * along_factor, -dx * sin + dy * cos
        text[end + '_x'] = new_x + along * cos - across * sin
        text[end + '_y'] = new_y + along * sin + across * cos
    if scale_text_size:
        for key in ('size_x', 'size_y', 'spacing'):
            text[key] *= factor
        text['text_type'] = 0
    for part in (line, text):
        if any(isinstance(v, float) and not math.isfinite(v) for v in part.values()):
            raise ValueError('換算後の値が有限ではありません')


def refuse(index, listed):
    raise ValueError(f'群 {index:X} は、実寸を保つ縮尺の変更を Jw_cad の見本で確かめていない形のため、'
                     f'何も変えませんでした：{listed}。Jw_cad で変えるか、keep_real_size=False（図寸固定）を使ってください')


def rescale_group(document, index, old_scale, new_scale, scale_point_markers, scale_text_size=False,
                  allow_protected=False):
    """群 index の要素を、実寸を保つように換算した並びを返す（文書はまだ変えない）。"""
    from .editing import checked
    group = document.header['layer_groups'][index]
    if group['protect']:
        # 146-p1 の見本：Jw_cad は、保護のある群の縮尺の欄を灰色にして、変えさせない。
        raise ValueError(f'群 {index:X} は保護（「／」「×」）のある群のため、何も変えませんでした。Jw_cad では、保護のある群の縮尺は'
                         '変えられません（#146）。実寸固定は、allow_protected=True でも変えません')
    protected = [f'層 {layer:X}' for layer, item in enumerate(group['layers']) if item['protect']]
    if protected and not allow_protected:
        # 146-p1 の見本：Jw_cad は、保護のある層の要素も、保護のない層と同じ決まりで換算する。
        raise ValueError(f'群 {index:X} には保護（「／」「×」）のある層（' + '、'.join(protected) + '）があるため、何も変えませんでした。'
                         '実寸を保つ縮尺の変更は、保護のある層の要素も動かします。変えてよいときは allow_protected=True を指定してください（#146）')
    if protected and (scale_point_markers or scale_text_size):
        # 146-p1 の見本は、文字サイズ変更・点マーカサイズ変更のどちらもなしだけ。
        raise ValueError(f'群 {index:X} には保護（「／」「×」）のある層（' + '、'.join(protected) + '）があるため、何も変えませんでした。'
                         '保護のある層を持つ群で、文字サイズ変更・点マーカサイズ変更を一緒に使う形は、Jw_cad の見本で確かめていません（#146）')
    factor = old_scale / new_scale
    entities = list(document.entities)
    definitions = {d.number: d for d in document.block_definitions}
    found = {}
    targets = [i for i, e in enumerate(entities) if e.attributes['layer_group'] == index]
    records = {}
    known = {}
    for i in targets:
        record = entity_record(entities[i])
        reason = refusal(record, definitions, known, scale_point_markers, scale_text_size)
        if reason:
            found[reason] = found.get(reason, 0) + 1
        records[i] = record
    if found:
        refuse(index, '、'.join(f'{reason} {count} 個' for reason, count in found.items()))
    for i in targets:
        try:
            entities[i] = checked(document, entities[i], rescaled(records[i], factor, scale_point_markers, scale_text_size))
        except ValueError as exc:
            raise ValueError(f'keep_real_size: 換算した要素が、jwwkit の要素の確かめを通りませんでした（群 {index:X}、'
                             f'要素番号 {i}）。何も変えませんでした：{exc}') from exc
    return tuple(entities)
