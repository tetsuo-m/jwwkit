"""#62: group/layer changes of Jw_cad dimension figures write only the outer record, as Jw_cad does.

The samples in tests/fixtures/jwcad_dimensions were saved by the owner in Jw_cad 10.03.6 (see its README).
"""
import copy
import hashlib
import struct
import unittest
from pathlib import Path

from jwwkit import CadDocument
from jwwkit.model.editing import entity_record
from jwwkit.reader.archive import read_records_bytes
from test_v600_schema700 import TempDirTestCase

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'jwcad_dimensions'
SHA256 = {
    'd0.jww': 'eea7a451a5a3a0eea94936f67fd7e4b0023453ae3a31198a908c95050107493c',
    'd1.jww': '016433e27a652b49eab96c85ac3062626ad7d20d6a2d0e1afbc608efc8d2dec8',
    'd2.jww': '6559e17a8b67be3884a173c9608fe91fc37b3ce8dab8a9e37936e2c3a5c3897d',
    'd3.jww': '96fb14567e2f908f8b2586ea6ed5612de1efa772c82b8d851b36012345eaafd9',
    'd5.jww': '5d4042d53f9e24c16cadf6ff80c2c8a91a6452bea39decf373bfb77f3472b1da',
    'd6.jww': 'd1d2886e20c3831fddc65f542b05fbe7a812834659393f268852b3cd03d3ef89',
    'd7j.jww': '0a1fbb6f420deaccf743f0867b949663de005ec4a1b2bf9b511e664c73cd690b',
    'd7.jww': 'd93f828ff014a2fa0a844aded371bb94a7565269de90bc3ca3d6286ce1c61c56',
    'd8.jww': '7648415a3b82526cb86efea949c0e3775277afec2bff9e6688e8e0c16e5995bd',
    'd9.jww': '072de0e8a82c0a81df14f9723933d00a293b9fa53d5bb4be9d80955823a28a78',
    'd10.jww': '0d2f17741ef975771b54c96a71fcf7a445a304ca145a88acfbcdbd72ec9b1c6d',
    'd11.jww': '0121665eb99017473c3c04072b78a6f015b399a4207c7793a9b767eb9df4e0f2',
}


def members(record):
    return [record['line'], record['text'], *record['aux_lines'], *record['aux_points']]


def tops(data):
    """Top-level records (not inside another record) with their base offsets, in file order."""
    rec = read_records_bytes(data)
    spans = sorted(rec['spans'], key=lambda s: s['base_offset'])
    out = []
    for s in spans:
        if not any(t['base_offset'] <= s['base_offset'] < t['end'] for t in out):
            out.append(s)
    assert len(out) == len(rec['entities'])
    return rec, [(s['base_offset'], r) for s, r in zip(out, rec['entities'])]


class JwcadDimensionTests(TempDirTestCase):
    def test_fixtures_are_the_reviewed_samples(self):
        for name, digest in SHA256.items():
            self.assertEqual(hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest(), digest, name)

    def move_all(self, source, name, **kwargs):
        doc = CadDocument.open(FIXTURES / source)
        for i in range(len(doc.entities)):
            doc.set_entity_attributes(i, **kwargs)
        path = self.folder / name
        doc.save(path)
        return path.read_bytes()

    def test_moving_like_jwcad_gives_jwcad_bytes_except_its_flag_and_state(self):
        for source, target, kwargs in (('d1.jww', 'd2.jww', dict(layer_group=1, layer=2)),
                                       ('d1.jww', 'd3.jww', dict(layer_group=1)),
                                       ('d8.jww', 'd9.jww', dict(layer_group=1, layer=2)),
                                       # Moved once by Jw_cad (outer flag 8194, form B): again, and back.
                                       ('d2.jww', 'd5.jww', dict(layer_group=2, layer=3)),
                                       ('d2.jww', 'd6.jww', dict(layer_group=0, layer=0)),
                                       # From the d6 shape (outer flag 8194, inner parts in the same place):
                                       # no Jw_cad sample moves it further; d2 has the same records.
                                       ('d6.jww', 'd2.jww', dict(layer_group=1, layer=2))):
            with self.subTest(target=target):
                src = (FIXTURES / source).read_bytes(); want = (FIXTURES / target).read_bytes()
                got = self.move_all(source, f'moved_{source}_{target}', **kwargs)
                self.assertEqual(len(got), len(want))
                rec, records = tops(got)
                end = rec['header_end']
                # jwwkit does not touch the header (write group/layer, group/layer states, save values).
                self.assertEqual(got[:end], src[:end])
                # In the records, only Jw_cad's selection flag (bit 2, non-text records) and the group/layer of
                # the six setting texts (not public elements, so not moved by this loop) differ.
                allowed = set()
                for offset, r in records:
                    if r['type'] == 'TEXT':
                        allowed |= {offset + 9, offset + 10, offset + 11, offset + 12}
                    else:
                        allowed |= {offset + 13, offset + 14}
                diff = {i for i in range(end, len(got)) if got[i] != want[i]}
                self.assertTrue(diff)
                self.assertLessEqual(diff, allowed)
                for offset, r in records:
                    if r['type'] != 'TEXT':
                        flag, = struct.unpack_from('<H', got, offset + 13)
                        self.assertEqual(struct.unpack_from('<H', want, offset + 13)[0], flag | 2)
                # Every dimension: outer group/layer as Jw_cad's, inner parts unchanged (as in the source).
                _, theirs = tops(want); _, before = tops(src)
                dims = [(a, b, c) for (_, a), (_, b), (_, c) in zip(records, theirs, before) if a['type'] == 'DIMENSION']
                self.assertEqual(len(dims), 2 if source == 'd8.jww' else 10)
                for mine, jw, orig in dims:
                    self.assertEqual((mine['base']['layer_group'], mine['base']['layer']),
                                     (jw['base']['layer_group'], jw['base']['layer']))
                    self.assertEqual(members(mine), members(orig))
                    self.assertEqual(members(mine), members(jw))

    def test_jwwkit_move_is_d7j_and_jwcad_moves_it_like_its_own(self):
        """d7j: d1 moved to group 1, layer 2 by jwwkit. d7: d7j moved again by Jw_cad (to group 2, layer 3)."""
        # jwwkit changes no per-save value, so the same API move gives d7j byte for byte.
        got = self.move_all('d1.jww', 'moved_d1_d7j', layer_group=1, layer=2)
        self.assertEqual(got, (FIXTURES / 'd7j.jww').read_bytes())
        # Jw_cad then moved jwwkit's dimensions as it moves its own: every record of d7 equals d5's
        # (d1 -> d2 -> d5 in Jw_cad only); only the header differs.
        d5 = (FIXTURES / 'd5.jww').read_bytes(); d7 = (FIXTURES / 'd7.jww').read_bytes()
        self.assertEqual(len(d7), len(d5))
        rec5, rec7 = read_records_bytes(d5), read_records_bytes(d7)
        self.assertEqual(rec7['header_end'], rec5['header_end'])
        end = rec7['header_end']
        self.assertEqual(d7[end:], d5[end:])
        self.assertEqual(rec7['entities'], rec5['entities'])
        _, records = tops(d7)
        dims = [r for _, r in records if r['type'] == 'DIMENSION']
        self.assertEqual(len(dims), 10)
        for r in dims:
            self.assertEqual((r['base']['layer_group'], r['base']['layer'], r['base']['flag']), (2, 3, 8194))
            self.assertEqual({(m['base']['layer_group'], m['base']['layer']) for m in members(r)}, {(0, 0)})
        # The header differs in 4 bytes of Jw_cad's per-save values and in 3 bytes kept from the header of the
        # drawing each move started from (d1's in d7j, Jw_cad's d2 for d5).
        d1, d2 = (FIXTURES / 'd1.jww').read_bytes(), (FIXTURES / 'd2.jww').read_bytes()
        self.assertEqual({i for i in range(end) if d7[i] != d5[i]}, {32, 48, 56, 2396, 2397, 2472, 4680})
        for i in (32, 48, 56):
            self.assertEqual((d7[i], d5[i]), (d1[i], d2[i]))

    def test_layer_only_and_a_second_move_write_only_the_outer_record(self):
        doc = CadDocument.open(FIXTURES / 'd1.jww')
        dims = [i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION']
        before = {i: entity_record(doc.entities[i]) for i in dims}
        for i in dims:
            doc.set_entity_attributes(i, layer=5)
        for i in dims:
            after = entity_record(doc.entities[i])
            self.assertEqual((after['base']['layer_group'], after['base']['layer']), (0, 5))
            self.assertEqual(members(after), members(before[i]))
        # Moved by jwwkit, the inner parts are in another place than the outer record (form C); it moves again.
        for i in dims:
            doc.set_entity_attributes(i, layer_group=1, layer=3, preserve='real')
            doc.set_entity_attributes(i, layer_group=0, layer=0)
        path = self.folder / 'back.jww'
        doc.save(path)
        self.assertEqual(path.read_bytes(), (FIXTURES / 'd1.jww').read_bytes())

    def dimension(self, source='d1.jww', text_type=3):
        # Text type 3: text type 1 with outer flag 0/2 is the E111 shape (group-only changes, kept as before).
        doc = CadDocument.open(FIXTURES / source)
        return doc, next(i for i, e in enumerate(doc.entities)
                         if e.entity_type == 'DIMENSION' and e.geometry['text']['text_type'] == text_type)

    def changed(self, edit, source='d1.jww', text_type=3):
        """The source document with one dimension's stored record changed by edit (in memory only)."""
        doc, index = self.dimension(source, text_type)
        record = entity_record(doc.entities[index])
        edit(record)
        from jwwkit.model.editing import commit
        commit(doc, index, doc.entities[index], record)
        return doc, index

    def test_unobserved_shapes_are_refused(self):
        def aux(r): r['aux_lines'][0]['end_x'] = 1.0
        def text_flag(r): r['text']['base']['flag'] = 16384
        def line_flag(r): r['line']['base']['flag'] = 0
        def mixed(r): r['text']['base']['layer'] = 4
        def outer_flag(r): r['base']['flag'] = 0
        def aux_flag(r): r['aux_points'][1]['base']['flag'] = 1
        def aux_point(r): r['aux_points'][2]['y'] = -1.0
        def sxf(r): r['sxf_mode'] = 1
        cases = dict(aux=aux, text_flag=text_flag, line_flag=line_flag, mixed=mixed, outer_flag=outer_flag,
                     aux_flag=aux_flag, aux_point=aux_point, sxf=sxf)
        for name, edit in cases.items():
            for kwargs in (dict(layer=2), dict(layer_group=1), dict(layer_group=1, layer=2)):
                with self.subTest(shape=name, **kwargs):
                    doc, index = self.changed(edit)
                    before = entity_record(doc.entities[index])
                    with self.assertRaisesRegex(ValueError, '文字種付き寸法'):
                        doc.set_entity_attributes(index, **kwargs)
                    self.assertEqual(entity_record(doc.entities[index]), before)
        # Outer flags other than 8192 and 8194 (8194 = moved once by Jw_cad) stay refused.
        for flag in (8196, 8195):
            def other(r): r['base']['flag'] = flag
            with self.subTest(outer_flag=flag):
                doc, index = self.changed(other)
                before = entity_record(doc.entities[index])
                with self.assertRaisesRegex(ValueError, '文字種付き寸法'):
                    doc.set_entity_attributes(index, layer=2)
                self.assertEqual(entity_record(doc.entities[index]), before)

    def test_text_type_0_still_moves_its_inner_parts_unlike_jwcad(self):
        """Text type 0 keeps its behaviour (#62 decision): the inner parts move too, where Jw_cad leaves them
        (d10 -> d11). d10 is an input with edited text fields that Jw_cad opened and saved (see the README)."""
        got = self.move_all('d10.jww', 'moved_d11.jww', layer_group=1, layer=2)
        _, mine = tops(got)
        _, theirs = tops((FIXTURES / 'd11.jww').read_bytes())
        dims = [(a, b) for (_, a), (_, b) in zip(mine, theirs) if a['type'] == 'DIMENSION']
        self.assertEqual(len(dims), 2)
        for a, b in dims:
            self.assertEqual(a['text']['text_type'], 0)
            self.assertEqual((a['base']['layer_group'], a['base']['layer']), (b['base']['layer_group'], b['base']['layer']))
            self.assertEqual({(m['base']['layer_group'], m['base']['layer']) for m in members(a)}, {(1, 2)})
            self.assertEqual({(m['base']['layer_group'], m['base']['layer']) for m in members(b)}, {(0, 0)})

    def test_only_v700_drawings(self):
        """The same Jw_cad dimensions (text type 2) saved as v700 and as v600: only the v700 ones move."""
        saved = FIXTURES.parent / 'jwcad_saved'
        for version, accepted in ((700, True), (600, False)):
            doc = CadDocument.open(saved / f'jwcad10036_save_v{version}.jww')
            dims = [i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION']
            self.assertEqual(len(dims), 3)
            for i in dims:
                with self.subTest(version=version, index=i):
                    before = entity_record(doc.entities[i])
                    self.assertEqual(before['text']['text_type'], 2)
                    if accepted:
                        doc.set_entity_attributes(i, layer=3)
                        after = entity_record(doc.entities[i])
                        self.assertEqual(after['base']['layer'], 3)
                        self.assertEqual(members(after), members(before))
                    else:
                        with self.assertRaisesRegex(ValueError, '文字種付き寸法の層変更'):
                            doc.set_entity_attributes(i, layer=3)

    def test_building_replacement_archives_only_the_outer_record(self):
        """plan_building_replacement names the archive group: a Jw_cad dimension moves by its outer record."""
        from jwwkit.line_document import JwwDocument, Line, Text
        from jwwkit.model.point import Point
        from jwwkit.replacement_workflow import plan_building_replacement, replacement_reference_points
        from jwwkit.safe_edit import execute_plan
        paths = {}
        for name in ('source', 'incoming'):
            built = JwwDocument()
            for group in (1, 2, 3):
                built.set_group_scale(group, 100)
            built.set_group_scale(8, 50)
            if name == 'source':
                built.add_dimension(Line((0, 10), (4, 10), flag=8192, layer_group=1),
                                    Text((1, 11), (2, 11), '400', text_type=3, flag=16400, layer_group=1),
                                    aux_lines=[Line((0, 0), (0, 0), layer_group=1) for _ in range(2)],
                                    aux_points=[Point((0, 0), layer_group=1) for _ in range(4)], layer_group=1)
            built.save(self.folder / f'base_{name}.jww')
            doc = CadDocument.open(self.folder / f'base_{name}.jww')
            doc.add_line((0, 0), (1000, 100 if name == 'incoming' else 0), layer_group=1, units='real')
            doc.add_line((50, 50), (60, 60), layer_group=2, units='real')
            for point in ((0, 0), (1000, 0)):
                doc.add_point(point, layer_group=3, layer=0, units='real', is_temporary=True)
            paths[name] = self.folder / f'{name}.jww'
            doc.save(paths[name])
        result = plan_building_replacement(
            paths['source'], paths['incoming'], self.folder / 'replaced.jww', self.folder / 'replaced.plan.json',
            work_dir=self.folder, building_group=1, settings_policy='destination', archive_group=8,
            source_reference_indices=[r['index'] for r in replacement_reference_points(paths['incoming'])],
            target_reference_indices=[r['index'] for r in replacement_reference_points(paths['source'])],
            distance_tolerance=0, angle_tolerance=0)
        report = execute_plan(result['path'], approved_sha256=result['sha256'])
        self.assertTrue(report['workflow_audit']['passed'])
        before = next(e for e in CadDocument.open(paths['source']).entities if e.entity_type == 'DIMENSION')
        after = [e for e in CadDocument.open(self.folder / 'replaced.jww').entities if e.entity_type == 'DIMENSION']
        self.assertEqual(len(after), 1)
        self.assertEqual((after[0].attributes['layer_group'], after[0].attributes['layer']), (8, 0))
        self.assertEqual(after[0].geometry, before.geometry)   # the inner parts stay in group 1

    def test_e111_shape_keeps_group_only_and_refuses_a_layer_change(self):
        """Text type 1 with outer flag 0: the group alone changes, on the outer record only (as before #62);
        a layer change is refused (before #62 a layer-only change was accepted and written on the inner parts)."""
        for flag in (0, 2):
            def e111(r): r['base']['flag'] = flag
            doc, index = self.changed(e111, text_type=1)
            before = entity_record(doc.entities[index])
            for kwargs in (dict(layer=2), dict(layer_group=1, layer=2)):
                with self.subTest(flag=flag, **kwargs):
                    with self.assertRaisesRegex(ValueError, '文字種付き寸法'):
                        doc.set_entity_attributes(index, **kwargs)
                    self.assertEqual(entity_record(doc.entities[index]), before)
            doc.set_entity_attributes(index, layer_group=1)
            after = entity_record(doc.entities[index])
            self.assertEqual((after['base']['layer_group'], after['base']['layer'], after['base']['flag']), (1, 0, flag))
            self.assertEqual(members(after), members(before))

    def test_other_scales_and_colors_stay_refused(self):
        doc, index = self.dimension()
        doc.set_group_scale(1, 100)
        with self.assertRaisesRegex(ValueError, '文字種付き寸法の色・グループ変更'):
            doc.set_entity_attributes(index, layer_group=1)
        doc.set_entity_attributes(index, layer_group=2, layer=1)
        # Inner parts in group 0 (1/50), outer in group 2 (1/50): a layer change in group 2 is fine,
        # but group 0 at another scale makes every later move refused.
        doc.set_entity_attributes(index, layer=4)
        doc.set_group_scale(0, 100)
        with self.assertRaisesRegex(ValueError, '文字種付き寸法の層変更'):
            doc.set_entity_attributes(index, layer=5)
        doc, index = self.dimension()
        with self.assertRaisesRegex(ValueError, '文字種付き寸法の色・グループ変更'):
            doc.set_entity_attributes(index, color=3, layer=2)

    def test_linetype_with_a_layer_change_still_reaches_the_inner_parts(self):
        doc, index = self.dimension()
        before = entity_record(doc.entities[index])
        doc.set_entity_attributes(index, layer=2, linetype=2)
        after = entity_record(doc.entities[index])
        self.assertEqual((after['base']['layer'], after['base']['pen_style']), (2, 2))
        expected = copy.deepcopy(before)
        for part in members(expected):
            if part['type'] not in ('TEXT', 'POINT'):
                part['base']['pen_style'] = 2
        self.assertEqual(members(after), members(expected))


class JwcadDimensionTidyTests(TempDirTestCase):
    def test_the_layer_tidy_moves_the_jwcad_dimensions(self):
        """#80 (kept as it was): the dimensions drawn in Jw_cad (#62) are tidied with all their elements."""
        from jwwkit.layer_tidy import analyze
        for sample, target in (('d2.jww', 'd1.jww'), ('d3.jww', 'd1.jww'), ('d5.jww', 'd2.jww'),
                               ('d9.jww', 'd8.jww'), ('d11.jww', 'd10.jww')):
            with self.subTest(sample=sample):
                result = analyze(FIXTURES / sample, FIXTURES / target)
                doc = CadDocument.open(FIXTURES / target)
                self.assertEqual(result['review']['left_alone'], [])
                dims = {i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION'}
                self.assertTrue(dims)
                self.assertLessEqual(dims, {int(k) for k in result['moves']})


ARCHICAD = FIXTURES.parent / 'archicad_dimensions'
ARCHICAD_SHA256 = {
    'ac2_resave.jww': 'ff0be0a0d62ef26fc459bce1d5b1edb730ef941537e528e8986bbcac424c8403',
    'ac2_gun1_sou2.jww': '051e36935e595104fc258790d56c0dcb60e85c6f5e5081ea3da18b65d6ac55db',
    'ac2_sou3.jww': '6bd23ed504a7d986d8f8fdd7e6a60a7e6a312d92b47d1838bba0fdcc49ff7c51',
    'ac2_gun2.jww': 'b336998f151d66816000239f6b2cf2cd0f85e1d3db3882ac44cdd5b2bf53accd',
    'ac2_modoshi.jww': 'd7b8919d475f455bf3588411e40b66cb2c90767d00a6262478ef3738f2c581ec',
}


class ArchicadDimensionTests(TempDirTestCase):
    """#69: the Archicad export resaved by Jw_cad 10.03.6 (tests/fixtures/archicad_dimensions, README). Jw_cad moves
    its dimension figures by the outer record only, like its own (#62), and keeps their outer linetype 0."""

    def test_fixtures_are_the_reviewed_samples(self):
        for name, digest in ARCHICAD_SHA256.items():
            self.assertEqual(hashlib.sha256((ARCHICAD / name).read_bytes()).hexdigest(), digest, name)

    def move_all(self, source, name, **kwargs):
        doc = CadDocument.open(ARCHICAD / source)
        for i in range(len(doc.entities)):
            doc.set_entity_attributes(i, **kwargs)
        path = self.folder / name
        doc.save(path)
        return path.read_bytes()

    def test_moving_like_jwcad_gives_jwcad_bytes_except_its_flag_and_state(self):
        for source, target, kwargs in (('ac2_resave.jww', 'ac2_gun1_sou2.jww', dict(layer_group=1, layer=2)),
                                       ('ac2_resave.jww', 'ac2_sou3.jww', dict(layer=3)),
                                       ('ac2_resave.jww', 'ac2_gun2.jww', dict(layer_group=2)),
                                       # Moved once by Jw_cad (outer flag 8194, inner parts elsewhere): back.
                                       ('ac2_gun1_sou2.jww', 'ac2_modoshi.jww', dict(layer_group=0, layer=0))):
            with self.subTest(target=target):
                src = (ARCHICAD / source).read_bytes(); want = (ARCHICAD / target).read_bytes()
                got = self.move_all(source, f'moved_{target}', **kwargs)
                self.assert_like_jwcad(got, src, want)

    def assert_like_jwcad(self, got, src, want):
        """got (jwwkit moved src) equals want (Jw_cad moved src) except the header, flag 2 of Jw_cad and the
        group/layer of the setting texts."""
        self.assertEqual(len(got), len(want))
        rec, records = tops(got)
        end = rec['header_end']
        # jwwkit does not touch the header (Jw_cad's screen state and per-save values).
        self.assertEqual(got[:end], src[:end])
        # In the records, only Jw_cad's selection flag (bit 2; also on the one ordinary text) and the
        # group/layer of the six setting texts (not public elements, so not moved by this loop) differ.
        allowed = set()
        for offset, r in records:
            if r['type'] == 'TEXT' and r['text_type'] == 1:
                allowed |= {offset + 9, offset + 10, offset + 11, offset + 12}
            else:
                allowed |= {offset + 13, offset + 14}
        diff = {i for i in range(end, len(got)) if got[i] != want[i]}
        self.assertLessEqual(diff, allowed)
        for offset, r in records:
            if not (r['type'] == 'TEXT' and r['text_type'] == 1):
                flag, = struct.unpack_from('<H', got, offset + 13)
                self.assertEqual(struct.unpack_from('<H', want, offset + 13)[0], flag | 2)
        _, theirs = tops(want); _, before = tops(src)
        dims = [(a, b, c) for (_, a), (_, b), (_, c) in zip(records, theirs, before) if a['type'] == 'DIMENSION']
        self.assertEqual(len(dims), 8)
        for mine, jw, orig in dims:
            self.assertEqual((mine['base']['layer_group'], mine['base']['layer']),
                             (jw['base']['layer_group'], jw['base']['layer']))
            self.assertEqual(mine['base']['pen_style'], 0)   # kept, as Jw_cad keeps it
            self.assertEqual(members(mine), members(orig))
            self.assertEqual(members(mine), members(jw))

    def dimensions(self, source='ac2_resave.jww'):
        doc = CadDocument.open(ARCHICAD / source)
        return doc, [i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION']

    def test_other_changes_with_the_outer_linetype_0_stay_refused(self):
        """Only a group/layer change keeps the outer linetype 0 out of the check; color, linetype or width with it,
        and any change of coordinates (#73: move, copy), are refused as before."""
        cases = dict(color=(lambda d, i: d.set_entity_attributes(i, layer=2, color=3), '文字種付き寸法の色'),
                     linetype=(lambda d, i: d.set_entity_attributes(i, layer=2, linetype=1), '群・層だけの変更に限ります'),
                     width=(lambda d, i: d.set_entity_attributes(i, layer=2, width=1), '線幅変更'),
                     move=(lambda d, i: d.move_entities([i], (10, 5)), 'Linetype is not defined'),
                     copy=(lambda d, i: d.copy_entities([i], (10, 5)), 'Linetype is not defined'),
                     move_one=(lambda d, i: d.move_entity(i, (10, 5)), 'Linetype is not defined'))
        for name, (operation, message) in cases.items():
            with self.subTest(operation=name):
                doc, dims = self.dimensions()
                before = [entity_record(e) for e in doc.entities]
                with self.assertRaisesRegex(ValueError, message):
                    operation(doc, dims[0])
                self.assertEqual([entity_record(e) for e in doc.entities], before)

    def inject(self, doc, index, record):
        """Put a changed stored record in memory without the edit check (to build unobserved shapes)."""
        from dataclasses import replace
        from jwwkit.model.common_entities import model_entity
        updated = model_entity(record)
        entities = list(doc.entities)
        entities[index] = replace(entities[index], attributes=updated.attributes, geometry=updated.geometry)
        doc.entities = tuple(entities)

    def test_unobserved_shapes_are_refused(self):
        def text_type(r): r['text']['text_type'] = 10001
        def text_flag(r): r['text']['base']['flag'] = 16384
        def line_flag(r): r['line']['base']['flag'] = 0
        def line_style(r): r['line']['base']['pen_style'] = 2
        def aux_line(r): r['aux_lines'][1]['end_x'] += 1.0
        def aux_line_flag(r): r['aux_lines'][0]['base']['flag'] = 0
        def aux_point(r): r['aux_points'][2]['y'] += 1.0
        def aux_point_style(r): r['aux_points'][0]['base']['pen_style'] = 0   # the export before resaving
        def aux_point_flag(r): r['aux_points'][3]['base']['flag'] = 8192
        def mixed(r): r['text']['base']['layer'] = 4
        def outer_flag(r): r['base']['flag'] = 8196
        def sxf(r): r['sxf_mode'] = 1
        cases = dict(text_type=text_type, text_flag=text_flag, line_flag=line_flag, line_style=line_style,
                     aux_line=aux_line, aux_line_flag=aux_line_flag, aux_point=aux_point,
                     aux_point_style=aux_point_style, aux_point_flag=aux_point_flag, mixed=mixed,
                     outer_flag=outer_flag, sxf=sxf)
        for name, edit in cases.items():
            for kwargs in (dict(layer=2), dict(layer_group=1), dict(layer_group=1, layer=2)):
                with self.subTest(shape=name, **kwargs):
                    doc, dims = self.dimensions()
                    record = entity_record(doc.entities[dims[0]])
                    edit(record)
                    self.inject(doc, dims[0], record)
                    with self.assertRaisesRegex(ValueError, '文字種付き寸法'):
                        doc.set_entity_attributes(dims[0], **kwargs)
                    self.assertEqual(entity_record(doc.entities[dims[0]]), record)

    def test_zero_moves_with_the_outer_linetype_0_stay_refused(self):
        """A move keeps the linetype check, even by zero (#73 relation)."""
        for name, operation in (('zero move', lambda d, i: d.move_entities([i], (0, 0))),
                                ('zero move one', lambda d, i: d.move_entity(i, (0, 0)))):
            with self.subTest(operation=name):
                doc, dims = self.dimensions()
                with self.assertRaisesRegex(ValueError, 'Linetype is not defined'):
                    operation(doc, dims[0])

    def test_the_group_and_layer_it_already_has_are_kept(self):
        """PR #79 (commander): giving the group/layer the dimension already has changes nothing and is accepted, as for
        any other element (a tidy-up sending everything to one layer does not stop). Before, this was refused by the
        linetype check; the expectation changed with that decision."""
        for source, kwargs in (('ac2_resave.jww', dict(layer_group=0, layer=0)), ('ac2_resave.jww', dict(layer=0)),
                               ('ac2_gun1_sou2.jww', dict(layer_group=1, layer=2)), ('ac2_gun1_sou2.jww', dict(layer_group=1))):
            with self.subTest(source=source, **kwargs):
                doc, dims = self.dimensions(source)
                before = [entity_record(e) for e in doc.entities]
                for i in dims:
                    doc.set_entity_attributes(i, **kwargs)
                self.assertEqual([entity_record(e) for e in doc.entities], before)
                path = self.folder / f'kept_{source}_{len(kwargs)}.jww'
                doc.save(path)
                self.assertEqual(path.read_bytes(), (ARCHICAD / source).read_bytes())

    def test_a_scale_change_after_the_move_is_refused_with_its_own_message(self):
        # Moved there, then the destination's scale; moved back from Jw_cad's move, then the old group's scale.
        for source, kwargs, group in (('ac2_resave.jww', dict(layer_group=1), 1),
                                      ('ac2_gun1_sou2.jww', dict(layer_group=0, layer=0), 1)):
            with self.subTest(source=source):
                doc, dims = self.dimensions(source)
                doc.set_entity_attributes(dims[0], **kwargs)
                doc.set_group_scale(group, 50)
                with self.assertRaisesRegex(ValueError, '縮尺を変えられません'):
                    doc.save(self.folder / f'scaled_{source}')
                self.assertFalse((self.folder / f'scaled_{source}').exists())

    def test_an_approved_plan_moves_them_like_the_api(self):
        """safe_edit: plan -> approval -> execution gives the same drawing as the API (and so Jw_cad's, but its flag)."""
        from jwwkit.safe_edit import execute_plan, write_plan
        doc = CadDocument.open(ARCHICAD / 'ac2_resave.jww')
        indices = list(range(len(doc.entities)))
        actions = [dict(op='set_entity_attributes', indices=[i], kwargs=dict(layer_group=1, layer=2)) for i in indices]
        receipt = write_plan(doc, indices, actions, self.folder / 'planned.jww', self.folder / 'planned.plan.json')
        execute_plan(receipt['path'], approved_sha256=receipt['sha256'])
        direct = self.move_all('ac2_resave.jww', 'direct.jww', layer_group=1, layer=2)
        self.assertEqual((self.folder / 'planned.jww').read_bytes(), direct)

    def test_the_layer_tidy_moves_them_like_jwcad(self):
        """#80: compare_drawings takes this shape, so layer_tidy moves the dimensions too (before #80 they were left
        alone as unsupported). Tidying after a sample Jw_cad moved gives Jw_cad's bytes, as the direct move does."""
        from jwwkit import layer_tidy
        from jwwkit.safe_edit import execute_plan
        for sample, target in (('ac2_gun1_sou2.jww', 'ac2_resave.jww'), ('ac2_sou3.jww', 'ac2_resave.jww'),
                               ('ac2_gun2.jww', 'ac2_resave.jww'), ('ac2_modoshi.jww', 'ac2_gun1_sou2.jww')):
            with self.subTest(sample=sample):
                out, plan = self.folder / f'tidied_{sample}', self.folder / f'plan_{sample}.json'
                receipt = layer_tidy.write_plan(ARCHICAD / sample, ARCHICAD / target, out, plan)
                self.assertEqual(receipt['review']['left_alone'], [])
                doc, dims = self.dimensions(target)
                self.assertLessEqual(set(dims), {int(k) for k in layer_tidy.analyze(ARCHICAD / sample, ARCHICAD / target)['moves']})
                execute_plan(receipt['plan']['path'], approved_sha256=receipt['plan']['sha256'])
                self.assert_like_jwcad(out.read_bytes(), (ARCHICAD / target).read_bytes(), (ARCHICAD / sample).read_bytes())

    def test_the_comparison_takes_this_shape(self):
        from jwwkit.drawing_comparison import compare_drawings
        same = compare_drawings(ARCHICAD / 'ac2_resave.jww', ARCHICAD / 'ac2_resave.jww')
        self.assertTrue(same['complete'])
        self.assertEqual(same['summary']['unchanged'], len(CadDocument.open(ARCHICAD / 'ac2_resave.jww').entities))
        moved = compare_drawings(ARCHICAD / 'ac2_resave.jww', ARCHICAD / 'ac2_gun1_sou2.jww')
        self.assertEqual(moved['unsupported'], [])
        _, dims = self.dimensions()
        for match in moved['matches']:
            if match['left_indices'][0] in dims:
                self.assertEqual(match['category'], 'attributes_changed')
                fields = {c['field'] for c in match['attribute_changes']}
                self.assertEqual(fields, {'.layer_group', '.layer', '.flag'})   # the outer record only, as Jw_cad
        self.assertEqual(sum(m['left_indices'][0] in dims for m in moved['matches']), len(dims))

    def test_the_comparison_keeps_its_bounds_for_this_shape(self):
        """Out of the shape stays unsupported; the auxiliary positions and the value text take part in the match."""
        from dataclasses import replace
        from jwwkit.drawing_comparison import _rows, _scope, _geometry
        from jwwkit._comparison_composites import changes
        from jwwkit.model.common_entities import model_entity

        def rows_with(change):
            doc, dims = self.dimensions()
            record = entity_record(doc.entities[dims[0]]); change(record)
            updated = model_entity(record)
            entities = list(doc.entities)
            entities[dims[0]] = replace(entities[dims[0]], attributes=updated.attributes, geometry=updated.geometry)
            doc.entities = tuple(entities)
            return _rows(doc, _scope(None), 'real', (0, 0, 0)), dims[0]
        plain, i = rows_with(lambda r: None)
        self.assertEqual(plain[i]['status'], 'supported')
        self.assertTrue(plain[i]['comparison_attributes']['archicad_dimension_shape'])

        def one_aux_moved(r):
            r['aux_lines'][0]['start_x'] += 1.0
        def other_flag(r):
            r['base']['flag'] = 0
        def aux_point_linetype(r):
            r['aux_points'][0]['base']['pen_style'] = 0
        for name, change in (('one auxiliary line moved', one_aux_moved), ('outer flag 0', other_flag),
                             ('auxiliary point linetype 0', aux_point_linetype)):
            with self.subTest(case=name):
                rows, i = rows_with(change)
                self.assertEqual(rows[i]['status'], 'unsupported')
                self.assertEqual(rows[i]['reason'], 'Unverified standard line style number')

        def all_aux_moved(r):
            for c in r['aux_lines']:
                c['start_x'] += 1.0; c['end_x'] += 1.0
            for c in r['aux_points']:
                c['x'] += 1.0
        def value(r):
            r['text']['content'] = r['text']['content'] + '0'
        # Auxiliaries off the dimension line are not this shape (the line stays here): unsupported.
        rows, i = rows_with(all_aux_moved)
        self.assertEqual(rows[i]['status'], 'unsupported')
        # Auxiliary positions are compared, from either side: one auxiliary line moved in the comparison rows.
        left, i = rows_with(lambda r: None)
        right, _ = rows_with(lambda r: None)
        moved_aux = right[i]['children'][2]
        moved_aux['comparison_geometry']['points'] = [[x + 1.0, y] for x, y in moved_aux['comparison_geometry']['points']]
        self.assertIsNotNone(_geometry(left[i], left[i], 0.0, 0.0))
        self.assertIsNone(_geometry(left[i], right[i], 0.0, 0.0))
        self.assertIsNone(_geometry(right[i], left[i], 0.0, 0.0))
        # The value text is compared: a different value is a text change (layer_tidy leaves it as content_differs).
        from jwwkit.layer_tidy import _content_same
        changed, i = rows_with(value)
        errors = _geometry(left[i], changed[i], 0.0, 0.0)
        self.assertIsNotNone(errors)
        _, contents, _ = changes(left[i], changed[i], errors, 0.0)
        self.assertEqual([c['field'] for c in contents], ['.text.content'])
        self.assertFalse(_content_same(left[i], changed[i], errors))
        self.assertTrue(_content_same(left[i], left[i], _geometry(left[i], left[i], 0.0, 0.0)))

        # Either side: this shape against an ordinary dimension (outer linetype 1) whose one auxiliary line differs.
        def ordinary_moved_aux(r):
            r['base']['pen_style'] = 1
            r['aux_lines'][0]['start_x'] += 1.0
        other, i = rows_with(ordinary_moved_aux)
        self.assertEqual(other[i]['status'], 'supported')
        self.assertNotIn('archicad_dimension_shape', other[i]['comparison_attributes'])
        self.assertIsNone(_geometry(left[i], other[i], 0.0, 0.0))
        self.assertIsNone(_geometry(other[i], left[i], 0.0, 0.0))

        # Inside a block (a nested record), this shape stays unsupported.
        doc, dims = self.dimensions()
        nested = _rows(doc, _scope(None), 'real', (0, 0, 0), _entities=[doc.entities[dims[0]]])
        self.assertEqual(nested[0]['status'], 'unsupported')
        self.assertEqual(nested[0]['reason'], 'Unverified standard line style number')

    def test_an_outer_linetype_changed_to_1_is_an_ordinary_dimension(self):
        from jwwkit.drawing_comparison import compare_drawings
        doc, dims = self.dimensions()
        doc.set_entity_attributes(dims[0], linetype=1)
        doc.save(self.folder / 'linetype1.jww')
        result = compare_drawings(self.folder / 'linetype1.jww', self.folder / 'linetype1.jww')
        self.assertTrue(result['complete'])
        row = result['left_entities'][dims[0]]
        self.assertNotIn('archicad_dimension_shape', row['comparison_attributes'])
        self.assertTrue(result['left_entities'][dims[1]]['comparison_attributes']['archicad_dimension_shape'])

    def test_a_changed_outer_linetype_is_not_this_shape(self):
        """The samples all have the outer linetype 0. After a linetype-only change (kept from 0.5.1), the group/layer
        change is refused (no Jw_cad sample), in either order."""
        doc, dims = self.dimensions()
        doc.set_entity_attributes(dims[0], linetype=1)
        with self.assertRaisesRegex(ValueError, '文字種付き寸法'):
            doc.set_entity_attributes(dims[0], layer=2)
        doc, dims = self.dimensions()
        doc.set_entity_attributes(dims[0], layer=2)
        doc.set_entity_attributes(dims[0], linetype=1)
        with self.assertRaisesRegex(ValueError, '文字種付き寸法'):
            doc.set_entity_attributes(dims[0], layer=3)

    def test_other_scales_stay_refused(self):
        doc, dims = self.dimensions()
        doc.set_group_scale(1, 50)
        with self.assertRaisesRegex(ValueError, '文字種付き寸法の色・グループ変更'):
            doc.set_entity_attributes(dims[0], layer_group=1)

    def test_the_save_checks_the_same_way(self):
        """A stored record changed beside the edit API: at the save, only an outer group/layer change of this shape
        keeps the outer linetype 0 out of the check."""
        doc, dims = self.dimensions()
        record = entity_record(doc.entities[dims[0]])
        record['base']['layer_group'], record['base']['layer'] = 3, 4
        self.inject(doc, dims[0], record)
        doc.save(self.folder / 'outer_only.jww')
        saved = entity_record(CadDocument.open(self.folder / 'outer_only.jww').entities[dims[0]])
        self.assertEqual(saved, record)
        for name, edit in (('color', lambda r: r['base'].update(pen_color=3)),
                           ('member', lambda r: r['line']['base'].update(layer=4)),
                           ('coordinate', lambda r: r['line'].update(start_x=r['line']['start_x'] + 1))):
            with self.subTest(change=name):
                doc, dims = self.dimensions()
                record = entity_record(doc.entities[dims[0]])
                record['base']['layer'] = 4
                edit(record)
                self.inject(doc, dims[0], record)
                with self.assertRaisesRegex(ValueError, 'Linetype is not defined'):
                    doc.save(self.folder / f'refused_{name}.jww')
                self.assertFalse((self.folder / f'refused_{name}.jww').exists())

    def test_only_v700_drawings(self):
        from jwwkit.model.editing import archicad_dimension_shape
        doc, dims = self.dimensions()
        record = entity_record(doc.entities[dims[0]])
        self.assertTrue(archicad_dimension_shape(doc, record))

        class V600:
            version = 600
        self.assertFalse(archicad_dimension_shape(V600(), record))


if __name__ == '__main__':
    unittest.main()
