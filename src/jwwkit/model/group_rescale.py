"""群の縮尺を、実寸を保ったまま変える（Jw_cad の［縮尺・読取 設定］の「実寸固定」、#142）。

Jw_cad 10.03.6 の見本（1/50 から 1/100・1/30・1/20）で確かめた決まりだけを使う。
- 倍率 f は「元の分母 / 新しい分母」を先に計算し、紙面の値にそのまま掛ける（最後の桁まで見本と同じ）。
- 線・円・だ円・円弧・点・ソリッド・円のソリッド・ハッチの線：位置と半径に f を掛ける。
- ブロックを置いたもの：置いた位置と、その倍率に f を掛ける。ブロックの定義は変えない。
- 点マーカー（点の scale）：scale_point_markers=True のときだけ f を掛ける（画面の「点マーカサイズ変更」）。
- 文字（角度 0）：大きさ・文字種・字間は変えず、文字の中心（横は始点と終点のまん中、縦は始点から高さの半分）に
  f を掛けた所へ動かす。
確かめていない形（寸法図形、角度のある文字、画像、だ円の弧など）が群に 1 つでもあれば、何も変えずに拒否する。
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

# 見本（b0）のブロックの定義の中身は、線だけだった。
DEFINITION_TYPES = frozenset(('LINE',))


def two_bytes(character):
    """CP932 で 2 バイトになる文字（全角の文字）か。CP932 で書けない文字は False（別の理由で拒否する）。"""
    try:
        return len(character.encode('cp932')) == 2
    except UnicodeEncodeError:
        return False


def text_refusal(record):
    """見本の文字は、半角の英数字だけ、横書き（字形の名前が @ で始まらない）、文字種 0〜10、中身が空でないものだった。"""
    content = record['content']
    if content.startswith('^@'):
        return '画像や特別な文字（^@ で始まる文字）'
    if record['angle'] != 0 or record['start_y'] != record['end_y']:
        return '角度のある文字'
    if record['font_name'].startswith('@'):
        return '縦書きの文字'
    if not content:
        return '中身が空の文字'
    if any(two_bytes(c) for c in content):
        return '全角の文字を含む文字（全角の文字は、まだ Jw_cad の見本で確かめていません）'
    if not all(' ' <= c <= '~' for c in content):
        return '半角の英数字・記号のほかの文字を含む文字'
    if type(record['text_type']) is not int or not 0 <= record['text_type'] <= 10:
        return '文字種が 0〜10 のほかの文字（斜体・太字の印など）'
    return None


def refusal(record, definitions):
    """確かめていない形なら、その理由を返す。受け付ける形なら None。"""
    kind = record['type']
    if kind == 'DIMENSION':
        return '寸法図形'
    if kind == 'TEXT':
        return text_refusal(record)
    if kind == 'BLOCK':
        definition = definitions.get(record['def_number'])
        if definition is None or not definition.entities or any(
                e.entity_type not in DEFINITION_TYPES for e in definition.entities):
            return '線のほかの要素を中に持つブロック（入れ子を含む）'
    if kind == 'ARC' and record['flatness'] != 1:
        return 'だ円の弧'
    if kind == 'POINT' and record['is_temporary']:
        return '仮点'
    if kind == 'CIRCLE_SOLID' and (record['base']['pen_style'] != 101 or record['flatness'] != 1
                                   or record['arc_angle'] != 2 * math.pi):
        return '円のソリッドのうち、まるい円の全体のほかの形'
    if kind not in POINT_KEYS:
        return f'種類 {kind} の要素'
    return None


def rescaled(record, factor, scale_point_markers):
    """換算した写しを返す（受け取った記録は変えない）。"""
    record = copy.deepcopy(record)
    kind = record['type']
    if kind == 'TEXT':
        half_width = (record['end_x'] - record['start_x']) / 2
        half_height = record['size_y'] / 2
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


def refuse(index, listed):
    raise ValueError(f'群 {index:X} は、実寸を保つ縮尺の変更を Jw_cad の見本で確かめていない形のため、'
                     f'何も変えませんでした：{listed}。Jw_cad で変えるか、keep_real_size=False（図寸固定）を使ってください')


def rescale_group(document, index, old_scale, new_scale, scale_point_markers):
    """群 index の要素を、実寸を保つように換算した並びを返す（文書はまだ変えない）。"""
    from .editing import checked
    group = document.header['layer_groups'][index]
    protected = (['群'] if group['protect'] else []) + [
        f'層 {layer:X}' for layer, item in enumerate(group['layers']) if item['protect']]
    if protected:
        refuse(index, '保護（「／」「×」）のある群か層（' + '、'.join(protected) + '）。保護のある群・層の縮尺変更は、まだ Jw_cad の見本で確かめていません')
    factor = old_scale / new_scale
    entities = list(document.entities)
    definitions = {d.number: d for d in document.block_definitions}
    found = {}
    targets = [i for i, e in enumerate(entities) if e.attributes['layer_group'] == index]
    records = {}
    for i in targets:
        record = entity_record(entities[i])
        reason = refusal(record, definitions)
        if reason:
            found[reason] = found.get(reason, 0) + 1
        records[i] = record
    if found:
        refuse(index, '、'.join(f'{reason} {count} 個' for reason, count in found.items()))
    for i in targets:
        try:
            entities[i] = checked(document, entities[i], rescaled(records[i], factor, scale_point_markers))
        except ValueError as exc:
            raise ValueError(f'keep_real_size: 換算した要素が、jwwkit の要素の確かめを通りませんでした（群 {index:X}、'
                             f'要素番号 {i}）。何も変えませんでした：{exc}') from exc
    return tuple(entities)
