"""Bounded record supplement for observed v230/v300/v351/v420/v600/v700 layouts.

Native ezjww remains the header/metadata reader. This supplement retains
CP932 strings and embedded dimension attributes that its public model loses.
It rejects unknown classes, object references and unbounded/noncanonical counts, except the
noncanonical count form observed in v700 drawings with class schema 700 (NONCANONICAL_COUNT_PAIRS).
Observed gzip/BMP image trailers are validated and retained as raw bytes.
"""
from pathlib import Path
import struct
from jwwkit._ezjww_adapter import read_native_document
from .images import read_image_trailer

BASE_KEYS = ('group', 'pen_style', 'pen_color', 'pen_width', 'layer', 'layer_group', 'flag')
XY_KEYS = ('start_x', 'start_y', 'end_x', 'end_y')
TEXT_KEYS = (*XY_KEYS, 'text_type', 'size_x', 'size_y', 'spacing', 'angle')
SOLID_KEYS = tuple(f'point{i}_{axis}' for i in (1,4,2,3) for axis in ('x','y'))
# rebro_schema0: classes whose schema-0 declarations are accepted, and the element kinds they may hold.
# v700 adds points and solids (#36): observed in 37 real drawings, where jwwkit and ezjww agreed and the
# unedited save was byte-identical. Not checked against a published description or sample.
REBRO_SCHEMA0_CLASSES = {600: ('CDataSen', 'CDataEnko', 'CDataMoji'),
                         700: ('CDataSen', 'CDataEnko', 'CDataMoji', 'CDataTen', 'CDataSolid')}
REBRO_SCHEMA0_TYPES = {600: ('LINE', 'CIRCLE', 'ARC', 'TEXT'),
                       700: ('LINE', 'CIRCLE', 'ARC', 'TEXT', 'POINT', 'SOLID', 'CIRCLE_SOLID')}
# Reading with rebro_schema0 (read-only) also accepts the classes and kinds found in 78 more real drawings (#174):
# v600 with points, solids, blocks and block definitions, v700 with blocks, definitions and dimensions. There
# jwwkit and ezjww agreed and the body re-serialised losslessly. Schema normalization (_normalization_inspection)
# keeps using REBRO_SCHEMA0_CLASSES only, so no more drawings become editable through it.
REBRO_SCHEMA0_READ_CLASSES = {600: ('CDataSen', 'CDataEnko', 'CDataMoji', 'CDataTen', 'CDataSolid', 'CDataBlock',
                                    'CDataList'),
                              700: ('CDataSen', 'CDataEnko', 'CDataMoji', 'CDataTen', 'CDataSolid', 'CDataBlock',
                                    'CDataList', 'CDataSunpou')}
REBRO_SCHEMA0_READ_TYPES = {600: ('LINE', 'CIRCLE', 'ARC', 'TEXT', 'POINT', 'SOLID', 'BLOCK'),
                            700: ('LINE', 'CIRCLE', 'ARC', 'TEXT', 'POINT', 'SOLID', 'CIRCLE_SOLID', 'BLOCK',
                                  'DIMENSION')}
REBRO_SCHEMA0_HINT = ('; schema=0: explicit schema_profile="rebro_schema0" permits only observed '
                      'v600 CDataSen/CDataEnko/CDataMoji/CDataTen/CDataSolid/CDataBlock/CDataList and '
                      'v700 CDataSen/CDataEnko/CDataMoji/CDataTen/CDataSolid/CDataBlock/CDataList/CDataSunpou '
                      '(read-only)')
# Point styles other than 1 and 100 (from v252), found in real drawings (#174): read only with
# allow_unverified_point_styles=True, as points without the code fields (as ezjww reads them). What the style
# means is not verified; each such point is reported and the document is never edited or saved.
UNVERIFIED_POINT_STYLES = frozenset({2, 5, 31, 49})
# ezjww 0.7.14 diagnostics for a list it could not read to the end: the main entity list (severity error;
# the entities before that point are kept and no block definitions are read), the block definition list (error;
# the definitions before that point are kept) and the v700 image archive after it (warning; the images before
# that point are kept). Such a result is refused before the cross-check and before read_document's limited read
# returns it (#117 for the definitions, #124 for the entities and images). jwwkit's own read runs first: its class
# schema reasons (and any failure outside the strict profile) are raised as before; other strict failures are
# named in the refusal.
ENTITY_LIST_TRUNCATED = 'ENTITY_LIST_TRUNCATED'
BLOCK_LIST_TRUNCATED = 'BLOCK_LIST_TRUNCATED'
IMAGE_LIST_TRUNCATED = 'IMAGE_LIST_TRUNCATED'
# (file version, class schema) pairs accepted besides schema == version.
# (600, 700): Jw_cad 10.03.6 saving in the v6 format writes every class
# declaration with schema 700; the record layout still follows version 600.
# Accepted only when all declarations use it; edits may not add new class
# declarations (see preserved.py).
# Old file versions (#17) are read-only. Accepted only in the observed pairs:
# schema == version for 230/300/351 (real drawings, #8), and schema 700 for
# 230/300/351/420 (Jw_cad 10.03.6 saving in the old formats; 420 from one sample only).
# (420, 420) (#170): real drawings only, where jwwkit and ezjww agreed and the body re-serialised
# losslessly (163 drawings, one with extended counts); read-only like the other old versions.
# (420, 0/1/230/310), (300, 1), (351, 1), (230, 65535) (#41): real drawings only (#40), where
# jwwkit and ezjww agreed and the body re-serialised losslessly. Jw_cad 10.03.6 re-saves differed
# only by its own re-save changes, most of them also seen in controls (VERIFICATION.md 5 and 6).
# The body is still read by the file version; only these exact schema values are accepted.
OBSERVED_CLASS_SCHEMA_PAIRS = frozenset({
    (600, 700), (230, 700), (300, 700), (351, 700), (420, 700),
    (420, 0), (420, 1), (420, 230), (420, 310), (300, 1), (351, 1), (230, 65535),
})
JWW_VERSIONS = (230, 300, 351, 420, 600, 700)
SAME_CLASS_SCHEMA_VERSIONS = frozenset({230, 300, 351, 420, 600, 700})
# Canonical extended counts (65535 marker + DWORD >= 65535) in old versions were
# observed only in (230, 700) and (420, 0) drawings (#41), in one (420, 420) drawing (#170), and in 6 (420, 230)
# drawings that also use the long class-reference form below (#174); (420, 230) is accepted only with that form.
OLD_EXTENDED_COUNT_PAIRS = frozenset({(230, 700), (420, 0), (420, 420), (420, 230)})
# A class-reference form of older Jw_cad (#174): from map index 32769 on, every class reference is written as
# WORD 0x7FFF + DWORD, whatever the class index (before it, the usual short form). Found only in (420, 230)
# drawings (6 real drawings, more than 65535 elements each, all switching at map index 32769); read read-only
# and written back in the same form. Another switching point, or a short reference after it, is refused.
MAP_COUNT_REFERENCE_PAIRS = frozenset({(420, 230)})
MAP_COUNT_LONG_FROM = 32769
# Old JWS versions have their own observed class lists; only the JWS reader applies them.
JWS_OBSERVED_OLD_CLASSES = {
    230: frozenset({'CDataSen', 'CDataEnko', 'CDataMoji'}),
    351: frozenset({'CDataSen', 'CDataEnko', 'CDataMoji', 'CDataSolid', 'CDataList'}),
    420: frozenset({'CDataSen', 'CDataEnko'}),
}
NONCANONICAL_COUNT_MESSAGE = ('Unsupported noncanonical/64-bit sequence count (a count below 65535 written in the '
                              'DWORD form is accepted only in v700 drawings whose classes use schema 700)')
# A count below 65535 written as the 65535 marker + DWORD (#43, #46): observed in 40 real v700 drawings with class
# schema 700, in the top-level element list, the block definition list and the lists inside definitions (all
# definitions alike). ezjww 0.7.13 reads them and they re-serialise losslessly when the form is kept; Jw_cad 10.03.6
# reads the same counts and re-saves them in the plain WORD form. Only that form is accepted; the form of each
# list is kept in 'count_forms' and written back (writer.preserved.count_forms).
NONCANONICAL_COUNT_PAIRS = frozenset({(700, 700)})
MIXED_DEFINITION_COUNT_MESSAGE = ('Unobserved mix of noncanonical and plain sequence count forms inside block '
                                  'definitions (some lists write a count below 65535 in the DWORD form and some do not)')


def is_read_only_version(version):
    """Old file versions are read-only (unedited save-as only)."""
    return version not in (600, 700)


def header_layout(version):
    """Header spans after the memo, per the official description and the version conditions (#8).

    Steps: ('skip', n) or ('strings', key, count, bytes after each string).
    """
    at_least_300 = version >= 300
    steps = [
        # Drawing size .. grid reference point (write group 4, 16 groups x
        # (20 + 16 layers x 8), dummies, dimension settings, printer/scale fields).
        ('skip', 2532),
        # 256 layer names + 16 layer group names.
        ('strings', 'layer_names', 272, 0),
        ('skip', 28),  # shadow conditions
    ]
    if at_least_300:
        steps.append(('skip', 16))  # sky map conditions (300 and later)
    steps.append(('skip', 52))  # 2.5D unit, saved screen scale/origin, range memory
    steps.append(('skip', 8 * 28 if at_least_300 else 4 * 24))  # mark jumps
    if at_least_300:
        steps.append(('skip', 56))  # text drawing state (300 and later)
    # Parallel lines .. print settings 664, Ver.2.23-2.30 items 100 (present from v230).
    steps.append(('skip', 664 + 100))
    if version >= 420:
        steps += [
            ('skip', 257 * 8),  # SXF extended colors: screen color and width (4 + 4) each
            ('strings', 'color_names', 257, 16),  # name, print color 4, print width 4, point radius 8
            ('skip', 33 * 16),  # SXF extended line types: pattern (4 x 4) each
            ('strings', 'line_type_names', 33, 84),  # name, segment count 4 + pitch 10 x 8
        ]
    # 380: text types 1-10 x (24 + color 4), write text 32, text alignment/offsets 68.
    steps.append(('skip', 380))
    return steps


class RecordError(ValueError):
    pass


class Record(dict):
    """公開辞書の値を変えず、無変更CStringの原バイトを内部保持する。"""
    source_strings = None
    invalid_text = None     # allow_invalid_text (#170): {field: [{char_index, bytes}]} for replaced text
    unverified_point_style = False   # allow_unverified_point_styles (#174): a point read with such a style


def invalid_text_items(entities, block_defs):
    """The replaced text of records read with allow_invalid_text (#170), one item per replaced sequence, in order:
    where (entities or block_defs), index (in that list), entity (index inside the definition, or None),
    part (None, or 'text' for a dimension's text), field, char_index, bytes (hex)."""
    items = []
    def add(record, where, index, entity, part):
        for field, replaced in (getattr(record, 'invalid_text', None) or {}).items():
            items.extend(dict(where=where, index=index, entity=entity, part=part, field=field, **r) for r in replaced)
    def walk(record, where, index, entity):
        add(record, where, index, entity, None)
        if record.get('type') == 'DIMENSION':
            add(record['text'], where, index, entity, 'text')
    for i, e in enumerate(entities):
        walk(e, 'entities', i, None)
    for i, d in enumerate(block_defs):
        add(d, 'block_defs', i, None, None)
        for j, e in enumerate(d['entities']):
            walk(e, 'block_defs', i, j)
    return items


def unverified_point_items(entities, block_defs):
    """Points read with allow_unverified_point_styles (#174), in order: where, index, entity (as in
    invalid_text_items), part (None, or 'aux_points[k]' for the k-th auxiliary point of a dimension; #175)
    and the style value."""
    items = []
    def walk(record, where, index, entity):
        if getattr(record, 'unverified_point_style', False):
            items.append(dict(where=where, index=index, entity=entity, part=None,
                              pen_style=record['base']['pen_style']))
        if record.get('type') == 'DIMENSION':
            for k, point in enumerate(record['aux_points']):
                if getattr(point, 'unverified_point_style', False):
                    items.append(dict(where=where, index=index, entity=entity, part=f'aux_points[{k}]',
                                      pen_style=point['base']['pen_style']))
    for i, e in enumerate(entities):
        walk(e, 'entities', i, None)
    for i, d in enumerate(block_defs):
        for j, e in enumerate(d['entities']):
            walk(e, 'block_defs', i, j)
    return items


def unverified_point_diagnostic(item):
    place = (f'element {item["index"]}' if item['where'] == 'entities' else
             f'block definition {item["index"]}, element {item["entity"]}')
    if item.get('part'):
        place += f', dimension {item["part"]}'
    return (f'Unverified point style (allow_unverified_point_styles): {place}, style {item["pen_style"]}; '
            'read as a point without the code fields, the meaning of this style is not verified')


def invalid_text_diagnostic(item):
    place = (f'element {item["index"]}' if item['where'] == 'entities' else
             f'block definition {item["index"]}' + ('' if item['entity'] is None else f', element {item["entity"]}'))
    part = '' if item['part'] is None else f' {item["part"]}'
    return (f'Invalid text replaced (allow_invalid_text): {place}{part} {item["field"]}, '
            f'character {item["char_index"]}, bytes {item["bytes"]} -> U+FFFD')


def _count_overrun(exc):
    """Mark a count larger than the bytes left could hold (a file cut just after a count field, or a count that
    is not understood). Only read_document(allow_truncated=True) takes it as an early end (#130). The mark is set
    here, outside the reading frame, so that frame keeps no reference to the error (#29; reader/images.py has the
    same helper, as it cannot import this module)."""
    exc.count_overrun = True
    return exc


def _truncated_record(pos, *, file_ended):
    """The cursor's error, marked when the data ends before the record does (#127).

    Built here rather than in Cursor.take, so that take's frame holds no reference to the error (that would be a
    reference cycle keeping the cursor and the file's bytes alive until the cyclic collector runs, #29)."""
    exc = RecordError(f'Truncated record at {pos}')
    exc.file_ended = file_ended
    return exc


class Cursor:
    def __init__(self, data):
        self.data, self.pos = data, 0
        self.context = 'header'

    def take(self, n):
        if n < 0 or self.pos + n > len(self.data):
            raise _truncated_record(self.pos, file_ended=n >= 0)
        b = self.data[self.pos:self.pos+n]
        self.pos += n
        return b

    def unpack(self, fmt):
        return struct.unpack(fmt, self.take(struct.calcsize(fmt)))

    def string(self, *, preserve_header_bytes=False):
        unicode = False
        length, = self.unpack('<B')
        if length == 255:
            length, = self.unpack('<H')
            if length == 65534:
                unicode = True
                length, = self.unpack('<B')
                if length == 255:
                    length, = self.unpack('<H')
            if length == 65535:
                length, = self.unpack('<I')
        raw = self.take(length*(2 if unicode else 1))
        encoding = 'utf-16le' if unicode else 'cp932'
        # ヘッダーは生バイトを保持するため、不完全な旧CP932名も可逆に表現する。
        # 要素本文では復号エラーを引き続き拒否する。
        errors = 'surrogateescape' if preserve_header_bytes and not unicode else 'strict'
        if unicode or preserve_header_bytes or getattr(self, 'invalid_text', None) is None:
            return raw.decode(encoding, errors=errors)
        return _decode_replacing(raw, self)


def _decode_replacing(raw, c):
    """Element text with allow_invalid_text (#170): each byte sequence that is not CP932 becomes U+FFFD, the same
    as ezjww gives. What was replaced (character index, original bytes) is left in c.last_invalid for the caller;
    the original bytes stay in the record's source_strings, so an unedited body still re-serialises losslessly."""
    parts, replaced, pos = [], [], 0
    while True:
        try:
            parts.append(raw[pos:].decode('cp932'))
            break
        except UnicodeDecodeError as exc:
            parts.append(raw[pos:pos + exc.start].decode('cp932'))
            replaced.append(dict(char_index=sum(map(len, parts)), bytes=raw[pos + exc.start:pos + exc.end].hex()))
            parts.append('\ufffd')
            pos += exc.end
    c.last_invalid = replaced
    return ''.join(parts)


def read_records(path, *, schema_profile='strict', allow_invalid_text=False, allow_unverified_point_styles=False):
    """v600/v700と観測済みの古い版の本文を読む。strict既定、rebro_schema0はv600の7クラス・v700の8クラス（ブロック定義の中も）の観測済みの形だけ。"""
    return read_records_bytes(Path(path).read_bytes(), schema_profile=schema_profile,
                              allow_invalid_text=allow_invalid_text,
                              allow_unverified_point_styles=allow_unverified_point_styles)


def read_records_bytes(data, *, schema_profile='strict', allow_invalid_text=False, allow_unverified_point_styles=False):
    """原バイト列の本文を読む。strict既定、限定schema0は明示指定し、位置付きで拒否する。

    allow_invalid_text=True のときだけ、要素の文字の CP932 で読めないバイトの並びを U+FFFD にし、
    置き換えた所を結果の invalid_text に返す（置き換えがなければ、結果は既定と同じ。#170）。
    allow_unverified_point_styles=True のときだけ、点の線種 2・5・31・49 をコードの欄のない点として読み、
    その点を結果の unverified_points に返す（なければ、結果は既定と同じ。#174）。"""
    return _read_records_bytes(data, schema_profile, allow_invalid_text=allow_invalid_text,
                               allow_unverified_point_styles=allow_unverified_point_styles)


def _read_records_bytes(data, schema_profile, progress=None, *, allow_invalid_text=False,
                        allow_unverified_point_styles=False):
    """read_records_bytes; with a progress dict (read_document(allow_truncated=True), #130), what was read
    completely before the file ended is left in it (see _read_progress)."""
    if schema_profile not in ('strict', 'rebro_schema0'):
        raise ValueError('Unknown schema_profile; use strict or rebro_schema0')
    c = Cursor(data)
    c.schema_profile = schema_profile
    c.class_declarations = []
    c.partial = progress
    if type(allow_invalid_text) is not bool:
        raise TypeError('allow_invalid_text must be bool')
    c.invalid_text = [] if allow_invalid_text else None
    if type(allow_unverified_point_styles) is not bool:
        raise TypeError('allow_unverified_point_styles must be bool')
    c.unverified_points = [] if allow_unverified_point_styles else None
    c.rebro_read_scope = True    # reading (#174); schema normalization builds its own cursor and keeps the #36 scope
    try:
        result = _read_records(c)
        items = invalid_text_items(result['entities'], result['block_defs'])
        if items:
            result['invalid_text'] = items
        points = unverified_point_items(result['entities'], result['block_defs'])
        if points:
            result['unverified_points'] = points
        return result
    except (ValueError, UnicodeError, struct.error) as exc:
        if progress is not None and (_file_ended(exc) or _marked(exc, 'count_overrun')):
            progress.update(offset=c.pos, file_bytes=len(data))
            try:
                _check_partial(c, progress)
            except RecordError as refused:
                progress['refused'] = str(refused)
        raise RecordError(f'{exc}; element={c.context}; offset={c.pos}') from exc
    finally:
        c.partial = None


def _read_records(c):
    """観測済み本文と入れ子メンバーを読む。拡張個数を有限読取り。非正規個数・未知クラス・未確認末尾は拒否する。"""
    if c.take(8) != b'JwwData.':
        raise RecordError('Invalid JWW signature')
    version, = c.unpack('<I')
    if version not in JWW_VERSIONS:
        raise RecordError(f'Unsupported JWW version {version}: only observed v230/v300/v351/v420/v600/v700 layouts are supported')
    if version not in (600, 700) and c.schema_profile != 'strict':
        raise RecordError('rebro_schema0 applies only to v600/v700')
    if getattr(c, 'partial', None) is not None:
        c.partial['version'] = version
    memo = c.string(preserve_header_bytes=True)
    # Header spans follow the official Jw_cad data format description
    # (https://www.jwcad.net/jwdatafmt.txt, Jw_cad 7.02; see VERIFICATION.md).
    # All 15 v600 originals used in development, our v700 samples and the old-version
    # drawings of #8 independently agree on them.
    names = dict(layer_names=[], color_names=[], line_type_names=[])
    for step in header_layout(version):
        if step[0] == 'skip':
            c.take(step[1])
            continue
        _, key, count, after = step
        for _ in range(count):
            names[key].append(c.string(preserve_header_bytes=True))
            c.take(after)
    layer_names, color_names, line_type_names = names['layer_names'], names['color_names'], names['line_type_names']
    header_end = c.pos
    # Only the JWW path accepts the observed pairs; JWS shares the sequence reader.
    c.accepted_schema_pairs = OBSERVED_CLASS_SCHEMA_PAIRS
    c.same_schema_versions = SAME_CLASS_SCHEMA_VERSIONS
    c.old_extended_counts = 0
    c.noncanonical_counts = []
    entities, definitions, spans = read_entity_sequences(c, version)
    class_schema, count_forms = _check_sequences(c, version, definitions)
    if c.schema_profile == 'rebro_schema0':
        wide = getattr(c, 'rebro_read_scope', False)
        kinds = (REBRO_SCHEMA0_READ_TYPES if wide else REBRO_SCHEMA0_TYPES)[version]
        inside = [r for d in definitions for r in d['entities']]
        if (definitions and not wide) or any(r['type'] not in kinds for r in entities + inside):
            raise RecordError('Unobserved structure for rebro_schema0')
        # Points and solids (v700 #36, v600 and definitions #174): only the forms observed in real drawings.
        # A point style outside 1 is read only with allow_unverified_point_styles (it is checked when read).
        for r in entities + inside:
            # Style 100 with the code fields (point markers) is also found (7 drawings, #174); temporary points are not.
            style = r['base']['pen_style'] if r['type'] == 'POINT' else None
            styles = (1, 100) if wide else (1,)
            if r['type'] == 'POINT' and ((style not in styles and not getattr(r, 'unverified_point_style', False))
                                         or r['is_temporary'] or (r['code'] and style != 100)):
                raise RecordError('Unobserved point form for rebro_schema0')
            if (r['type'] in ('SOLID', 'CIRCLE_SOLID') and (r['base']['pen_color'] == 10
                    or r['base']['pen_style'] != (1 if r['type'] == 'SOLID' else 101))):
                raise RecordError('Unobserved solid form for rebro_schema0')
        if not c.class_declarations or any(d['schema'] != 0 for d in c.class_declarations):
            raise RecordError('rebro_schema0 requires exclusively schema-0 declarations')
    c.context = 'trailer'
    tail_offset = c.pos
    if getattr(c, 'partial', None) is not None:
        c.partial.update(stopped_in='images', open=False, images=0)
    images = read_image_trailer(c) if version == 700 else []
    if c.schema_profile == 'rebro_schema0' and images:
        raise RecordError('Images unobserved for rebro_schema0')
    raw_trailer = c.data[tail_offset:c.pos]
    if c.pos != len(c.data):
        raise RecordError('Unsupported trailer/layout')
    result = dict(entities=entities, block_defs=definitions, header_end=header_end,
                  tail_offset=tail_offset, raw_trailer=raw_trailer, images=images,
                  spans=spans, version=version, memo=memo,
                  schema_profile=c.schema_profile, class_declarations=c.class_declarations,
                  class_schema=class_schema,
                  layer_names=layer_names, color_names=color_names, line_type_names=line_type_names)
    if count_forms is not None:
        # Only drawings that use the form get the key, so the result for every other drawing is unchanged.
        result['count_forms'] = count_forms
    if c.map_count_references:
        result['reference_form'] = 'map_count'     # only such drawings get the key (#174)
    return result


def _check_sequences(c, version, definitions):
    """The checks made once both lists are read: the class schema (a mix is refused), old versions, and the
    count forms. Returns (class_schema, count_forms). Also run on what was read before the file ended (#130)."""
    schemas = {d['schema'] for d in c.class_declarations}
    class_schema = version
    if c.schema_profile == 'strict' and schemas - {version}:
        if len(schemas) != 1:
            raise RecordError(f'Unsupported class schema mix (mixed class schemas are unobserved): {sorted(schemas)}')
        class_schema, = schemas
    if version not in (600, 700):
        if not c.class_declarations:
            raise RecordError(f'Old version {version} without class declarations is unobserved')
        if c.old_extended_counts and (version, class_schema) not in OLD_EXTENDED_COUNT_PAIRS:
            raise RecordError(f'Extended sequence count unobserved for ({version}, {class_schema})')
    if (c.old_extended_counts and (version, class_schema) in MAP_COUNT_REFERENCE_PAIRS
            and not getattr(c, 'map_count_references', False)):
        raise RecordError(f'Extended sequence count unobserved for ({version}, {class_schema}) '
                          'without the long class-reference form')
    if getattr(c, 'map_count_references', False) and (version, class_schema) not in MAP_COUNT_REFERENCE_PAIRS:
        raise RecordError(f'Map-count class-reference form unobserved for ({version}, {class_schema})')
    return class_schema, _count_forms(c, version, class_schema, definitions)


def _check_partial(c, progress):
    """Run _check_sequences on what was read completely before the file ended (read_document's
    allow_truncated, #130). A count form seen in a definition that was not read to its end is not counted. The class
    declarations and old extended counts are those seen so far, including in the record that was cut: they can
    only refuse more."""
    if 'version' not in progress or progress.get('stopped_in') is None:
        return                                   # the file ended in the header: refused by read_document
    definitions = progress.get('block_defs', [])
    done = {f'block_defs[{index}].entities' for index in range(len(definitions))}
    kept = c.noncanonical_counts
    c.noncanonical_counts = [label for label in kept if not label.startswith('block_defs[') or label in done]
    try:
        _check_sequences(c, progress['version'], definitions)
    finally:
        c.noncanonical_counts = kept


def _count_forms(c, version, class_schema, definitions):
    """Which lists write a count below 65535 as marker + DWORD (None when none does). Accepted only for the
    observed pair and form (NONCANONICAL_COUNT_PAIRS); the lists inside definitions must all agree."""
    labels = set(c.noncanonical_counts)
    if not labels:
        return None
    # The class schema must be seen in the declarations: a drawing without any is not taken as schema 700.
    if (c.schema_profile != 'strict' or (version, class_schema) not in NONCANONICAL_COUNT_PAIRS
            or not c.class_declarations):
        raise RecordError(NONCANONICAL_COUNT_MESSAGE)
    every = {f'block_defs[{index}].entities' for index in range(len(definitions))}
    if labels - every - {'entities', 'block_defs'}:
        raise RecordError(NONCANONICAL_COUNT_MESSAGE)
    # A list of 65535 or more is written as marker + DWORD in either form, so it tells nothing about the form.
    inside = {f'block_defs[{index}].entities' for index, definition in enumerate(definitions)
              if len(definition['entities']) < 65535}
    if labels & inside and not inside <= labels:
        raise RecordError(MIXED_DEFINITION_COUNT_MESSAGE)
    return dict(entities='entities' in labels, block_defs='block_defs' in labels,
                # None: no definitions to tell the form of the lists inside them (new ones are written plainly)
                definition_entities=(inside <= labels) if inside else None)



def read_entity_sequences(c, version):
    """Shared bounded MFC sequences; caller verifies container/version/trailer."""
    classes, spans, next_index = {}, [], 1
    c.map_count_references = False     # long class references from MAP_COUNT_LONG_FROM on (#174)

    def base():
        if version < 351:  # the pen width field exists from 351
            keys=tuple(k for k in BASE_KEYS if k!='pen_width')
            return dict(zip(keys,c.unpack('<IBHHHH')),pen_width=0)
        return dict(zip(BASE_KEYS, c.unpack('<IBHHHHH')))

    def string_fields(record, keys):
        # CP932の同一文字に複数ある符号位置も、無変更フィールドは原バイト保持。
        original_strings = {}
        for key in keys:
            start = c.pos
            c.last_invalid = None
            value = c.string()
            record[key] = value
            original_strings[key] = (value, c.data[start:c.pos])
            if c.last_invalid:
                record.invalid_text = {**(record.invalid_text or {}), key: c.last_invalid}
        record.source_strings = original_strings

    def payload(name):
        start = c.pos
        observed_old_classes = getattr(c, 'jws_observed_old_classes', {})
        if version in observed_old_classes and name not in observed_old_classes[version]:
            raise RecordError(f'Unobserved old JWS class/schema: {name}/{version}')
        if name not in {'CDataSen','CDataTen','CDataMoji','CDataEnko','CDataBlock','CDataList','CDataSunpou','CDataSolid'}:
            raise RecordError(f'Unsupported class {name} at payload offset={start}')
        b = base()
        if name == 'CDataSen':
            r = dict(type='LINE', base=b, **dict(zip(XY_KEYS, c.unpack('<dddd'))))
        elif name == 'CDataTen':
            x, y, temp = c.unpack('<ddI')
            r = dict(type='POINT', base=b, x=x, y=y, is_temporary=bool(temp), code=0, angle=0.0, scale=0.0)
            if version < 252:
                # No code fields before 252. The description says the style is always 1;
                # real v230 drawings also use 0 (#8). Other values are unobserved.
                if b['pen_style'] not in (0, 1):
                    raise RecordError('Unsupported point style before v252')
            elif b['pen_style'] == 100:
                r.update(zip(('code','angle','scale'), c.unpack('<Idd')))
            elif b['pen_style'] != 1:
                if getattr(c, 'unverified_points', None) is None or b['pen_style'] not in UNVERIFIED_POINT_STYLES:
                    raise RecordError('Unsupported point style')
                r = Record(r)                    # read as a point without the code fields (#174)
                r.unverified_point_style = True
        elif name == 'CDataMoji':
            r = Record(type='TEXT', base=b, **dict(zip(TEXT_KEYS, c.unpack('<ddddIdddd'))))
            string_fields(r, ('font_name', 'content'))
        elif name == 'CDataEnko':
            r = dict(base=b, **dict(zip(('center_x','center_y','radius','start_angle','arc_angle','tilt_angle','flatness'), c.unpack('<ddddddd'))))
            full, = c.unpack('<I')
            r.update(type='CIRCLE' if full else 'ARC', is_full_circle=bool(full))
        elif name == 'CDataBlock':
            r = dict(type='BLOCK', base=b, **dict(zip(('ref_x','ref_y','scale_x','scale_y','rotation','def_number'), c.unpack('<dddddI'))))
        elif name == 'CDataList':
            number, referenced, timestamp = c.unpack('<III')
            r = Record(type='BLOCK_DEF', base=b, number=number, is_referenced=bool(referenced), timestamp=timestamp, name='', entities=[])
            string_fields(r, ('name',))
            r['entities'] = sequence(c.context+'.entities')
        elif name == 'CDataSunpou':
            line, text = payload('CDataSen'), payload('CDataMoji')
            if version < 420:
                # No SXF part before 420; same shape as ezjww returns.
                r = dict(type='DIMENSION', base=b, line=line, text=text, sxf_mode=None, aux_lines=[], aux_points=[])
            else:
                mode, = c.unpack('<H')
                r = dict(type='DIMENSION', base=b, line=line, text=text, sxf_mode=mode,
                         aux_lines=[payload('CDataSen') for _ in range(2)],
                         aux_points=[payload('CDataTen') for _ in range(4)])
        elif name == 'CDataSolid':
            values = c.unpack('<8d')
            if b['pen_style'] >= 101:
                # 公開形式はstyle>=101を円系8数値として保存する。
                # E104見本の105もezjwwと全欄一致。読取り/原表現保持と、
                # 編集許可(style101の既確認範囲)は分離する。
                keys = ('center_x','center_y','radius','flatness','tilt_angle','start_angle','arc_angle','solid_mode')
                r = dict(type='CIRCLE_SOLID', base=b, **dict(zip(keys, values)), color=None)
            else:
                r = dict(type='SOLID', base=b, **dict(zip(SOLID_KEYS, values)), color=None)
            if b['pen_color'] == 10:
                r['color'], = c.unpack('<I')
        else:
            raise RecordError(f'Unsupported class {name}')
        spans.append(dict(class_name=name, base_offset=start, end=c.pos, base=b))
        return r

    def sequence(label):
        nonlocal next_index
        # read_document(allow_truncated=True) (#130): the two lists keep what was read completely
        progress = getattr(c, 'partial', None) if label in ('entities', 'block_defs') else None
        if progress is not None:
            progress.update(stopped_in=label, open=False)
            progress[label] = []
        n, = c.unpack('<H')
        if n == 65535:
            if version not in (600,700):
                # Old JWW: checked against the class schema after reading (OLD_EXTENDED_COUNT_PAIRS).
                if not hasattr(c, 'old_extended_counts'):
                    raise RecordError('Extended sequence count unobserved for this old schema')
                c.old_extended_counts += 1
            n, = c.unpack('<I')
            if n == 0xffffffff:
                raise RecordError(NONCANONICAL_COUNT_MESSAGE)
            if n < 65535:
                # Recorded only by the JWW reader for v700; checked against the class schema after reading.
                forms = getattr(c, 'noncanonical_counts', None)
                if forms is None or version != 700:
                    raise RecordError(NONCANONICAL_COUNT_MESSAGE)
                forms.append(label)
        if n > (len(c.data)-c.pos)//2:
            raise _count_overrun(RecordError('Sequence count exceeds remaining record-tag capacity'))
        records = progress[label] if progress is not None else []
        for index in range(n):
            c.context = f'{label}[{index}]'
            tag, = c.unpack('<H')
            if progress is not None:
                progress['open'] = True                 # a record has started (its tag is read)
            if tag == 65535:
                declaration_offset = c.pos - 2
                schema, length = c.unpack('<HH')
                name_bytes = c.take(length)
                observer=getattr(c,'_class_declaration_observer',None)
                if observer is not None:observer(name_bytes,schema,declaration_offset,next_index)
                name = name_bytes.decode('ascii')
                profile = getattr(c, 'schema_profile', 'strict')
                same_schema_versions = getattr(c, 'same_schema_versions', None)
                if schema == version and same_schema_versions is not None and version not in same_schema_versions:
                    raise RecordError(f'Unsupported class schema: {schema}, class={name} (unobserved for v{version})')
                if schema != version:
                    scope = REBRO_SCHEMA0_READ_CLASSES if getattr(c, 'rebro_read_scope', False) else REBRO_SCHEMA0_CLASSES
                    accepted = (profile == 'rebro_schema0' and version in scope
                                and schema == 0 and name in scope[version])
                    accepted = accepted or (profile == 'strict'
                                and (version, schema) in getattr(c, 'accepted_schema_pairs', ()))
                    if not accepted:
                        hint = (REBRO_SCHEMA0_HINT if schema == 0 and version in (600,700) else '')
                        raise RecordError(f'Unsupported class schema: {schema}, class={name}{hint}')
                if hasattr(c, 'class_declarations'):
                    c.class_declarations.append(dict(name=name, schema=schema,
                        class_index=next_index, offset=declaration_offset))
                classes[next_index] = name
                next_index += 1
            elif tag == 32767:
                # 大規模図面で確認したMFCのDWORDクラス参照。オブジェクト参照は拒否。
                extended, = c.unpack('<I')
                class_index = extended & 0x7fffffff
                if not extended & 0x80000000 or class_index not in classes:
                    raise RecordError('Unsupported extended object/class reference')
                if class_index < 32767 and not c.map_count_references:
                    # the long form where the short one would do: the map-count form (#174)
                    if next_index != MAP_COUNT_LONG_FROM:
                        raise RecordError(f'Unobserved switch to long class references (map index {next_index})')
                    c.map_count_references = True
                name = classes[class_index]
            elif tag & 32768 and (tag & 32767) in classes:
                if c.map_count_references:
                    raise RecordError('Unsupported mix of class-reference forms (a short one after the long form)')
                name = classes[tag & 32767]
            else:
                raise RecordError('Unsupported object/class reference')
            next_index += 1
            if next_index >= 0x7fffffff:
                raise RecordError('Reference table limit')
            records.append(payload(name))
            if progress is not None:
                progress['open'] = False
        return records

    try:
        entities, definitions = sequence('entities'), sequence('block_defs')
    finally:
        # payload and sequence call each other (and payload itself), so their closures form a
        # reference cycle that holds the cursor and every span; clear it so that the records are
        # freed as soon as the caller drops them, without waiting for the cyclic collector (#29).
        del payload, sequence
    return entities, definitions, spans


def _refuse_truncated_lists(native, own_read_error=None):
    """Refuse ezjww's result when it reports a list it could not read to the end (#117, #124).

    Called after jwwkit's own read and before the cross-check or read_document's limited read, so that a
    partial list of entities, definitions or images is never compared or returned. With more than one, the first
    in the order ezjww reads them (entities, definitions, images) is named. When jwwkit's own read failed, its
    reason (own_read_error) is added to the refusal."""
    reported = {d.get('code') for d in native.get('diagnostics') or ()
                if isinstance(d, dict) and isinstance(d.get('code'), str)}
    for code, start in ((ENTITY_LIST_TRUNCATED, f'Entity list truncated: ezjww reported {ENTITY_LIST_TRUNCATED} and '
                                                f'read only {len(native.get("entities") or ())} entities'),
                        (BLOCK_LIST_TRUNCATED, f'Block definition list truncated: ezjww reported {BLOCK_LIST_TRUNCATED} '
                                               f'and read only {len(native.get("block_defs") or ())} definitions'),
                        (IMAGE_LIST_TRUNCATED, f'Image list truncated: ezjww reported {IMAGE_LIST_TRUNCATED} and could '
                                               f'not read the embedded images to the end')):
        if code in reported:
            raise RecordError(
                f'{start}, so the drawing is refused'
                + (f'; jwwkit could not read it either: {own_read_error}' if own_read_error else '')
            ) from own_read_error
    return native


def _file_ended(exc):
    """True when jwwkit's own read stopped because the file ends before the record it was reading (#127).

    read_records wraps the cursor's error in a RecordError naming the element and offset; the cursor's error is
    found on the __cause__ chain."""
    return _marked(exc, 'file_ended')


def _marked(exc, mark):
    """True when exc or an error on its __cause__ chain carries the mark (file_ended, count_overrun)."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        if getattr(exc, mark, False):
            return True
        seen.add(id(exc))
        exc = exc.__cause__
    return False


def read_document(path, *, schema_profile='strict', allow_truncated=False, allow_invalid_text=False,
                  allow_unverified_point_styles=False):
    """既知本文を標準Readerと照合して文字・寸法属性を補う。未照合文字は診断を残し安全な編集保存を保証しない。

    jwwkit が読めない図面（strict で、クラスの版でない理由）は、ezjww の結果を照合せずに返す（限定の読取り）。
    そのときは、いつも診断を付ける。ただし、ファイルが途中で終わっている図面と、個数が残りのバイトより大きい図面（切れているか、
    jwwkit が知らない個数の書き方）は、返さずに拒否する（#127・#132）。
    allow_truncated=True のときだけ、途中で終わっている図面の、jwwkit が読み切り ezjww と一致した分を返す（#130）。
    そのときの結果には、いつも truncated と truncated_at を付ける。truncated は、切れて読み切った分を返したら True、
    最後まで読み切ったら False、照合していない限定の読取りなら None（分からない）。
    allow_invalid_text=True のときだけ、要素の文字の CP932 で読めないバイトの並びを U+FFFD にして読み、
    置き換えた所を invalid_text と診断に出す（#170。ezjww の文字と同じであることを確かめる）。
    allow_unverified_point_styles=True のときだけ、点の線種 2・5・31・49 を読み、その点を unverified_points と
    診断に出す（#174）。"""
    if type(allow_invalid_text) is not bool:
        raise TypeError('allow_invalid_text must be bool')
    if type(allow_unverified_point_styles) is not bool:
        raise TypeError('allow_unverified_point_styles must be bool')
    native = read_native_document(path)
    progress = {} if allow_truncated else None
    try:
        extra = {}   # the default call is as before
        if allow_invalid_text:
            extra['allow_invalid_text'] = True
        if allow_unverified_point_styles:
            extra['allow_unverified_point_styles'] = True
        raw = (read_records(path, schema_profile=schema_profile, **extra)
               if progress is None else _read_records_bytes(Path(path).read_bytes(), schema_profile, progress,
                                                            allow_invalid_text=allow_invalid_text,
                                                            allow_unverified_point_styles=allow_unverified_point_styles))
    except (RecordError, UnicodeError, struct.error) as exc:
        if schema_profile != 'strict' or 'Unsupported class schema' in str(exc):
            raise
        if allow_truncated and (_file_ended(exc) or _marked(exc, 'count_overrun')):
            return _truncated_result(native, progress, exc)
        _refuse_truncated_lists(native, exc)
        if _file_ended(exc):
            # The file ends before jwwkit's read does: ezjww's unchecked result may be cut short (#127).
            raise RecordError(f'File truncated: jwwkit could not read the file to the end ({exc}), '
                              'so the drawing is refused') from exc
        if _marked(exc, 'count_overrun'):
            # A count larger than the bytes left: the file may be cut just after the count, or the count may be
            # written in a form jwwkit does not know. ezjww's unchecked result may lack elements (#132).
            raise RecordError(f'Count exceeds the bytes left ({exc}): the file may be cut just after a count, '
                              'or jwwkit may not know how this count is written, so the drawing is refused; '
                              'read_document(path, allow_truncated=True) returns what was read, '
                              'with a diagnostic') from exc
        # Basic/native read compatibility is retained; copying lossy text is
        # blocked by the existing save diagnostic check. A diagnostic is always added (#127): with text or
        # dimensions in the same words as before, otherwise naming that jwwkit could not verify the drawing.
        def has_text(items):
            return any(e['type'] in ('TEXT','DIMENSION') for e in items)
        if has_text(native['entities']) or any(has_text(d['entities']) for d in native['block_defs']):
            native['diagnostics'].append(f'Exact text/embedded attributes unverified: {exc}')
        else:
            native['diagnostics'].append(f'jwwkit could not verify the drawing: {exc}')
        if allow_truncated:
            native.update(truncated=None, truncated_at=None)   # not checked: unknown whether it is cut (#130)
        return native
    result = _cross_check(_refuse_truncated_lists(native), raw)
    if allow_truncated:
        result.update(truncated=False, truncated_at=None)
    return result


def _truncated_result(native, progress, exc):
    """read_document(allow_truncated=True) for a file that ends before jwwkit's read does (#130).

    Returns ezjww's result cut to what jwwkit read completely (the record that was cut is not returned), after
    checking those records against ezjww's like the cross-check does; jwwkit's records are returned, as there.
    ezjww's own result is not trusted past that point: on files cut near the end it can return the last block
    definition with only part of its elements and no diagnostic (#130). The counts, names, references and
    settings that ezjww derived from the whole of its result are derived again from what is returned."""
    if 'offset' not in progress:
        # the wrapped error and the cursor's disagree on where the read stopped: refuse rather than guess
        raise RecordError(f'File truncated: jwwkit could not tell where the read stopped ({exc}), '
                          'so the drawing is refused') from exc
    if 'refused' in progress:
        raise RecordError(f'{progress["refused"]} (the file also ends early: {exc})') from exc
    stopped_in = progress.get('stopped_in')
    reason = 'file_end' if _file_ended(exc) else 'count_check'
    if stopped_in is None:
        raise RecordError(f'File truncated in the header: jwwkit could not read the header to the end ({exc}), '
                          'so the drawing is refused even with allow_truncated') from exc
    entities, definitions = progress.get('entities', []), progress.get('block_defs', [])
    # A list jwwkit read to its end must have the same count in ezjww's result (as in the cross-check); only the
    # definition list it stopped in may be longer there, by the one definition that was cut, and no list after the
    # one it stopped in may have started. On the 68 cut samples that are returned, ezjww's definition list was one
    # longer on 14 and its element list was never longer: a longer element list is unobserved and refused.
    expected = dict(entities='equal',
                    block_defs=('none' if stopped_in == 'entities' else
                                'one_more' if stopped_in == 'block_defs' else 'equal'))
    for key, have in (('entities', len(entities)), ('block_defs', len(definitions))):
        returned, rule = len(native[key]), expected[key]
        if ((rule == 'equal' and returned != have) or (rule == 'none' and returned)
                or (rule == 'one_more' and not have <= returned <= have + 1)):
            raise RecordError(f'File truncated: ezjww returned {returned} {key} where jwwkit read {have} completely '
                              f'(stopped in {stopped_in}), so the drawing is refused') from exc
    names = native['block_def_names']
    native['entities'] = native['entities'][:len(entities)]
    native['block_defs'] = native['block_defs'][:len(definitions)]
    native = _cross_check(native, dict(entities=entities, block_defs=definitions))
    numbers = {d['number'] for d in definitions}
    references = [e for e in entities if e['type'] == 'BLOCK']
    references += [e for d in definitions for e in d['entities'] if e['type'] == 'BLOCK']
    unresolved = sorted({e['def_number'] for e in references if e['def_number'] not in numbers})
    counts = {}
    for e in entities:
        counts[e['type']] = counts.get(e['type'], 0) + 1
    native.update(
        entity_counts=counts,
        block_def_names={number: name for number, name in names.items() if number in numbers},
        validation=dict(total_references=len(references), resolved_references=len(references) - sum(
            e['def_number'] not in numbers for e in references), unresolved_def_numbers=unresolved,
            has_unresolved=bool(unresolved)),
        metadata_settings=[s for s in native['metadata_settings'] if s['entity_index'] < len(entities)],
        truncated=True,
        truncated_at=dict(reason=reason, stopped_in=stopped_in, offset=progress['offset'], file_bytes=progress['file_bytes'],
                          entities=len(entities), block_defs=len(definitions), images=progress.get('images', 0),
                          dropped_partial=bool(progress.get('open'))))
    if reason == 'file_end':
        start = 'File truncated: jwwkit could not read the file to the end'
    else:
        start = 'Count exceeds the bytes left: the file may be cut just after a count, or the count is not understood'
    native['diagnostics'].append(f'{start} ({exc}); only what jwwkit read completely is returned '
                                 f'(allow_truncated, stopped in {stopped_in})')
    return native


def _read_document_with(path, raw):
    """read_document for records the caller has already read from the file's bytes (#25).

    CadDocument.open passes the read it made for the re-serialisation check, so the cross-check
    runs on exactly the records it keeps as the source snapshot. ezjww still reads the file.
    """
    return _cross_check(_refuse_truncated_lists(read_native_document(path)), raw)


def _cross_check(native, raw):
    """Check jwwkit's records against ezjww's result; return ezjww's result with jwwkit's records."""
    def check(a, b):
        if isinstance(a, dict):
            for k, v in a.items():
                if k in ('font_name','content','timestamp'):
                    continue
                if k in b:
                    check(v, b[k])
                elif k not in ('base','type'):
                    raise RecordError(f'Native field missing: {k}')
        elif isinstance(a, list):
            if len(a) != len(b):
                raise RecordError('Native/raw record count mismatch')
            for x, y in zip(a, b):
                check(x, y)
        elif a != b:
            raise RecordError('Native/raw numeric or attribute mismatch')
    # Guard: ezjww returning no elements while jwwkit reads some cannot be cross-checked.
    if raw['entities'] and not native['entities']:
        raise RecordError(f'ezjww returned no elements but jwwkit read {len(raw["entities"])}; '
                          'the drawing cannot be cross-checked')
    check(raw['entities'], native['entities'])
    # Guard, like the one for elements: ezjww returning no block definitions while jwwkit reads some.
    # ezjww up to 0.7.13 did this silently above 10000 definitions (0.7.14 returns them all, #117);
    # should any version do it again, refuse with this reason. Never fill in or skip the check.
    if raw['block_defs'] and not native['block_defs']:
        raise RecordError(f'ezjww returned no block definitions but jwwkit read {len(raw["block_defs"])}; '
                          'the drawing cannot be cross-checked')
    check(raw['block_defs'], native['block_defs'])
    del check  # check calls itself: drop the closure cycle (#29)
    # Text replaced with allow_invalid_text (#170): ezjww must give the same text (with U+FFFD in the same places).
    # The check above skips text contents, so the replaced fields are compared here.
    items = invalid_text_items(raw['entities'], raw['block_defs'])
    for item in items:
        mine, theirs = raw[item['where']][item['index']], native[item['where']][item['index']]
        if item['entity'] is not None:
            mine, theirs = mine['entities'][item['entity']], theirs['entities'][item['entity']]
        if item['part'] is not None:
            mine, theirs = mine[item['part']], theirs[item['part']]
        # ezjww drops the 0x00 bytes at the end of every text (#174); jwwkit keeps the bytes as in the file.
        if mine[item['field']].rstrip('\x00') != (theirs.get(item['field']) or '').rstrip('\x00'):
            raise RecordError(f'Replaced text differs from ezjww ({invalid_text_diagnostic(item)})')
    points = unverified_point_items(raw['entities'], raw['block_defs'])
    native['entities'] = raw['entities']
    native['block_defs'] = raw['block_defs']
    if items:
        native['invalid_text'] = items
        native['diagnostics'].extend(invalid_text_diagnostic(item) for item in items)
    if points:
        native['unverified_points'] = points
        native['diagnostics'].extend(unverified_point_diagnostic(item) for item in points)
    return native
