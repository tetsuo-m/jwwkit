"""群の縮尺を、実寸を保ったまま変える（Jw_cad の［縮尺・読取 設定］の「実寸固定」、#142）。

Jw_cad 10.03.6 の見本（1/50 から 1/100・1/30・1/20）で確かめた決まりだけを使う。
- 倍率 f は「元の分母 / 新しい分母」を先に計算し、紙面の値にそのまま掛ける（最後の桁まで見本と同じ）。
- 線・円・だ円・円弧・点・ソリッド・円のソリッド・ハッチの線：位置と半径に f を掛ける。
- ブロックを置いたもの：置いた位置と、その倍率に f を掛ける。ブロックの定義は変えない。
- 点マーカー（点の scale）：scale_point_markers=True のときだけ f を掛ける（画面の「点マーカサイズ変更」）。
- 文字（角度 0）：大きさ・文字種・字間は変えず、文字の中心（横は始点と終点のまん中、縦は始点から高さの半分）に
  f を掛けた所へ動かす。
確かめていない形（寸法図形、角度のある文字、画像、だ円の弧など）が群に 1 つでもあれば、何も変えずに拒否する。
"""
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


def refusal(record):
    """確かめていない形なら、その理由を返す。受け付ける形なら None。"""
    kind = record['type']
    if kind == 'DIMENSION':
        return '寸法図形'
    if kind == 'TEXT':
        if record['content'].startswith('^@'):
            return '画像や特別な文字（^@ で始まる文字）'
        if record['angle'] != 0 or record['start_y'] != record['end_y']:
            return '角度のある文字'
        return None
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


def rescale_group(document, index, old_scale, new_scale, scale_point_markers):
    """群 index の要素を、実寸を保つように換算した並びを返す（文書はまだ変えない）。"""
    from .editing import checked
    factor = old_scale / new_scale
    entities = list(document.entities)
    found = {}
    targets = [i for i, e in enumerate(entities) if e.attributes['layer_group'] == index]
    records = {}
    for i in targets:
        record = entity_record(entities[i])
        reason = refusal(record)
        if reason:
            found[reason] = found.get(reason, 0) + 1
        records[i] = record
    if found:
        listed = '、'.join(f'{reason} {count} 個' for reason, count in found.items())
        raise ValueError(f'群 {index:X} に、実寸を保つ縮尺の変更を Jw_cad の見本で確かめていない要素があるため、'
                         f'何も変えませんでした：{listed}。Jw_cad で変えるか、keep_real_size=False（図寸固定）を使ってください')
    for i in targets:
        entities[i] = checked(document, entities[i], rescaled(records[i], factor, scale_point_markers))
    return tuple(entities)
