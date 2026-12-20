"""#142: set_group_scale(keep_real_size=True) は、Jw_cad の「実寸固定」と同じ決まりで紙面の値を換算する。

決まりは Jw_cad 10.03.6 の見本（1/50 から 1/100・1/30・1/20）で、最後の桁まで確かめたもの。
倍率は「元の分母 / 新しい分母」を先に計算して、そのまま掛ける。
"""
import copy, json, math, tempfile, unittest
from dataclasses import replace
from pathlib import Path

from jwwkit.model import group_rescale
from jwwkit.cad_model import CadDocument
from jwwkit.line_document import JwwDocument
from jwwkit.safe_edit import write_plan, execute_plan


class KeepRealSizeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        base = self.folder / 'base.jww'
        new = JwwDocument()
        for g in range(16):
            new.set_group_scale(g, 50)
        new.save(base)
        cad = CadDocument.open(base)
        cad.add_line((0, -10), (100, -10))  # 群 0：変えない
        cad.add_line((-150.3, 20.1), (-100.7, 40.9), layer_group=1)
        cad.add_circle((-80.1, 30.3), 10.7, layer_group=1)
        cad.add_circle((-50.2, 30.4), 10.3, layer_group=1, flatness=0.5, tilt_angle=0.3)
        cad.add_arc((-20.9, 30.2), 10.1, 0.26, 2.09, layer_group=1)
        cad.add_point((0.7, 30.1), layer_group=1)
        cad.add_point((10.3, 30.7), layer_group=1, code=1, angle=0.0, scale=1.0)
        cad.add_solid([(-150.1, 100.2), (-120.3, 100.2), (-120.3, 120.7), (-150.1, 120.7)], layer_group=2)
        cad.add_circle_solid((-90.3, 110.1), 10.9, layer_group=2)
        for i, text_type in enumerate((1, 5, 10)):
            preset = cad.get_text_preset(text_type)
            cad.add_text((-150.3 + 20 * i, 160.7), content=f'T{text_type}', layer_group=3, **preset)
        cad.add_text((-60.1, 160.3), content='FREE', layer_group=3, text_type=0, size_x=4.0, size_y=4.0,
                     spacing=0.5)
        self.source = self.folder / 'source.jww'
        cad.save(self.source)

    def open(self):
        return CadDocument.open(self.source)

    def pairs(self, before, after, group):
        return [(a, b) for a, b in zip(before.entities, after.entities) if a.attributes['layer_group'] == group]

    def test_factor_is_old_over_new_multiplied_as_is(self):
        for new_scale in (100, 30, 20, 7):
            factor = 50 / new_scale
            before, cad = self.open(), self.open()
            cad.set_group_scale(1, new_scale, keep_real_size=True)
            cad.set_group_scale(2, new_scale, keep_real_size=True)
            self.assertEqual(cad.get_group_scale(1), new_scale)
            for a, b in self.pairs(before, cad, 1) + self.pairs(before, cad, 2):
                for key, value in a.geometry.items():
                    expected = value
                    if key in ('start_x', 'start_y', 'end_x', 'end_y', 'center_x', 'center_y', 'radius', 'x', 'y') \
                            or key.startswith('point'):
                        expected = value * factor
                    self.assertEqual(b.geometry[key], expected, (a.entity_type, key, new_scale))
                self.assertEqual(a.attributes, b.attributes)
            # 群 0 と群 3 は変わらない
            for g in (0, 3):
                self.assertEqual([e.geometry for e in before.entities if e.attributes['layer_group'] == g],
                                 [e.geometry for e in cad.entities if e.attributes['layer_group'] == g])

    def test_point_marker_scale_only_when_asked(self):
        for markers in (False, True):
            cad = self.open()
            cad.set_group_scale(1, 30, keep_real_size=True, scale_point_markers=markers)
            code_point = [e for e in cad.entities if e.entity_type == 'POINT' and e.geometry['code']][0]
            self.assertEqual(code_point.geometry['scale'], 1.0 * (50 / 30) if markers else 1.0)

    def test_text_keeps_size_and_moves_its_center(self):
        before, cad = self.open(), self.open()
        cad.set_group_scale(3, 30, keep_real_size=True)
        factor = 50 / 30
        for a, b in self.pairs(before, cad, 3):
            g, h = a.geometry, b.geometry
            half_width = (g['end_x'] - g['start_x']) / 2; half_height = g['size_y'] / 2
            center_x = (g['start_x'] + g['end_x']) / 2; center_y = g['start_y'] + half_height
            self.assertEqual(h['start_x'], center_x * factor - half_width)
            self.assertEqual(h['end_x'], center_x * factor + half_width)
            self.assertEqual(h['start_y'], center_y * factor - half_height)
            self.assertEqual(h['end_y'], h['start_y'])
            for key in ('size_x', 'size_y', 'spacing', 'text_type', 'angle', 'content', 'font_name'):
                self.assertEqual(h[key], g[key])

    def test_saved_and_reopened(self):
        cad = self.open()
        cad.set_group_scale(1, 30, keep_real_size=True, scale_point_markers=True)
        expected = [e.geometry for e in cad.entities]
        out = self.folder / 'out.jww'; cad.save(out)
        again = CadDocument.open(out)
        self.assertEqual([e.geometry for e in again.entities], expected)
        self.assertEqual(again.get_group_scale(1), 30)

    def test_default_keeps_paper_geometry_and_bytes(self):
        old, new = self.open(), self.open()
        old.set_group_scale(1, 100)
        new.set_group_scale(1, 100, keep_real_size=False)
        a, b = self.folder / 'a.jww', self.folder / 'b.jww'
        old.save(a); new.save(b)
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertEqual([e.geometry for e in old.entities], [e.geometry for e in self.open().entities])

    def assertRefused(self, cad, group, words, **options):
        before = (cad.entities, json.dumps(cad.header, default=str))
        with self.assertRaises(ValueError) as caught:
            cad.set_group_scale(group, 100, keep_real_size=True, **options)
        self.assertIn(words, str(caught.exception))
        self.assertIs(cad.entities, before[0])
        self.assertEqual(json.dumps(cad.header, default=str), before[1])

    def test_refuses_unverified_shapes_without_changing_anything(self):
        cad = self.open()
        index = [i for i, e in enumerate(cad.entities) if e.entity_type == 'TEXT'][0]
        entities = list(cad.entities)
        entities[index] = replace(entities[index], geometry={**entities[index].geometry, 'angle': 30.0})
        cad.entities = tuple(entities)
        self.assertRefused(cad, 3, '角度と、始点から終点への向きが合わない文字（1e-6° より大きく違うもの） 1 個')
        # だ円の弧は、#151（151-s4）から受け付ける（JwcadSampleTests151s4）。

    def test_refuses_point_markers_without_keep_real_size(self):
        cad = self.open()
        with self.assertRaises(ValueError):
            cad.set_group_scale(1, 100, scale_point_markers=True)
        with self.assertRaises(TypeError):
            cad.set_group_scale(1, 100, keep_real_size=1)
        self.assertEqual(cad.get_group_scale(1), 50)

    def test_plan_execution(self):
        cad = self.open()
        actions = [dict(op='set_group_scale', kwargs=dict(layer_group=1, scale=30, keep_real_size=True,
                                                          scale_point_markers=True))]
        out = self.folder / 'planned.jww'
        planned = write_plan(cad, [], actions, out, self.folder / 'plan.json')
        execute_plan(planned['path'], approved_sha256=planned['sha256'])
        direct = self.open(); direct.set_group_scale(1, 30, keep_real_size=True, scale_point_markers=True)
        self.assertEqual([e.geometry for e in CadDocument.open(out).entities], [e.geometry for e in direct.entities])


    def test_same_scale_touches_nothing(self):
        cad = self.open(); before = cad.entities
        cad.set_group_scale(3, 50, keep_real_size=True)
        self.assertIs(cad.entities, before)

    def test_plan_with_element_moved_into_the_group_first(self):
        cad = self.open()
        index = [i for i, e in enumerate(cad.entities) if e.attributes['layer_group'] == 0][0]
        actions = [dict(op='set_entity_attributes', indices=[index], kwargs=dict(layer_group=1)),
                   dict(op='set_group_scale', kwargs=dict(layer_group=1, scale=100, keep_real_size=True))]
        out = self.folder / 'moved.jww'
        planned = write_plan(cad, [index], actions, out, self.folder / 'plan2.json')
        execute_plan(planned['path'], approved_sha256=planned['sha256'])
        direct = self.open()
        direct.set_entity_attributes(index, layer_group=1)
        direct.set_group_scale(1, 100, keep_real_size=True)
        self.assertEqual([e.geometry for e in CadDocument.open(out).entities], [e.geometry for e in direct.entities])



FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'group_scale_real'
# Jw_cad で保存し直すたびに変わるヘッダーの所（2396・2397・2472・2473 と、4680 からの数）。
RESAVE = {2396, 2397, 2472, 2473, 4680, 4681}


class JwcadSampleTests(unittest.TestCase):
    """合成の図面 b0（どの群も 1/50）と、Jw_cad 10.03.6 で群の縮尺を変えた見本（サンドボックスと所有者の手作り）。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def open(self):
        return CadDocument.open(FIXTURES / 'b0.jww')

    def test_saved_bytes_match_jwcad_samples(self):
        cases = [('r1', 1, 100, {}), ('o1', 1, 100, {}), ('r2', 2, 100, {}), ('r4', 4, 100, {}),
                 ('m1n30', 1, 30, {'scale_point_markers': True}), ('r3n30', 3, 30, {}), ('r0', 0, 100, {}),
                 ('p1', 1, 100, None)]
        for name, group, scale, options in cases:
            with self.subTest(name=name):
                cad = self.open()
                if options is None:
                    cad.set_group_scale(group, scale)
                else:
                    cad.set_group_scale(group, scale, keep_real_size=True, **options)
                out = self.folder / f'{name}.jww'; cad.save(out)
                ours, sample = out.read_bytes(), (FIXTURES / f'{name}.jww').read_bytes()
                self.assertEqual(len(ours), len(sample))
                self.assertEqual({i for i in range(len(ours)) if ours[i] != sample[i]} - RESAVE, set())

    def test_full_width_text_values_match_jwcad_samples(self):
        # c0 は b0 に jwwkit で全角の文字を足したもの（Jw_cad で保存し直していない）なので、バイトでなく値で比べる。
        for name, scale in (('c3', 100), ('c3n30', 30)):
            with self.subTest(name=name):
                cad = CadDocument.open(FIXTURES / 'c0.jww')
                cad.set_group_scale(3, scale, keep_real_size=True)
                sample = CadDocument.open(FIXTURES / f'{name}.jww')
                self.assertEqual([(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in cad.entities],
                                 [(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in sample.entities])
                self.assertEqual(cad.get_group_scale(3), sample.get_group_scale(3))

    def test_block_reference_position_and_scale(self):
        before, cad = self.open(), self.open()
        cad.set_group_scale(4, 100, keep_real_size=True)
        block = [(a, b) for a, b in zip(before.entities, cad.entities) if a.entity_type == 'BLOCK'][0]
        for key in ('ref_x', 'ref_y', 'scale_x', 'scale_y'):
            self.assertEqual(block[1].geometry[key], block[0].geometry[key] * 0.5)
        self.assertEqual(block[1].geometry['rotation'], block[0].geometry['rotation'])
        self.assertEqual(before.block_definitions, cad.block_definitions)

    def assertRefused(self, cad, group, words):
        entities, header = cad.entities, json.dumps(cad.header, default=str)
        with self.assertRaises(ValueError) as caught:
            cad.set_group_scale(group, 100, keep_real_size=True)
        self.assertIn(words, str(caught.exception))
        self.assertIs(cad.entities, entities)
        self.assertEqual(json.dumps(cad.header, default=str), header)

    def changed(self, kind, **geometry):
        cad = self.open()
        index = [i for i, e in enumerate(cad.entities) if e.entity_type == kind][0]
        entities = list(cad.entities)
        entities[index] = replace(entities[index], geometry={**entities[index].geometry, **geometry})
        cad.entities = tuple(entities)
        return cad, entities[index].attributes['layer_group']

    def test_refusals(self):
        # 寸法図形は #151（151-s4・151-s5）から受け付ける。見本と違う形の寸法図形だけを拒否する。
        cad = self.open()
        index = [i for i, e in enumerate(cad.entities) if e.entity_type == 'DIMENSION'][0]
        dimension = cad.entities[index].geometry
        aux_line = {**dimension['aux_lines'][0], 'end_x': 1.0}
        aux_point = {**dimension['aux_points'][0], 'code': 1}
        for geometry, words in [(dict(sxf_mode=1), 'SXF の印のある寸法図形'),
                                (dict(aux_lines=[aux_line, dimension['aux_lines'][1]]), '中の補助の欄が 0 でない寸法図形'),
                                (dict(aux_points=[aux_point, *dimension['aux_points'][1:]]), '中の補助の欄が 0 でない寸法図形'),
                                (dict(text={**dimension['text'], 'content': '^@BMa.bmp'}), '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'font_name': '@ＭＳ ゴシック'}), '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'text_type': 11}), '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'end_x': dimension['text']['start_x'],
                                            'end_y': dimension['text']['start_y']}), '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'base': {**dimension['text']['base'], 'flag': 1}}),
                                 '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'angle': float('nan')}), '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'base': {**dimension['text']['base'], 'flag': 32}}),
                                 '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'content': 'A\nB'}), '値の文字が見本と違う形の寸法図形'),
                                (dict(line={**dimension['line'], 'end_y': dimension['line']['end_y'] + 10}),
                                 '値の文字の角度が寸法線の向きと合わない寸法図形'),
                                (dict(line={**dimension['line'], 'end_x': dimension['line']['start_x'],
                                            'end_y': dimension['line']['start_y']}),
                                 '寸法線の長さが 0 の寸法図形'),
                                (dict(text={**dimension['text'], 'base': {**dimension['text']['base'], 'flag': 0}}),
                                 '値の文字が見本と違う形の寸法図形'),
                                (dict(text={**dimension['text'], 'start_x': dimension['text']['start_x'] + 5,
                                            'end_x': dimension['text']['end_x'] + 5}),
                                 '値の文字が寸法線のまん中からずれた寸法図形'),
                                (dict(text={**dimension['text'], 'start_x': dimension['text']['end_x'],
                                            'end_x': dimension['text']['start_x'], 'angle': -180.0}),
                                 '値の文字の角度が -180° より大きく 180° 以下のほかの寸法図形')]:
            with self.subTest(words=words, geometry=list(geometry)):
                self.assertRefused(*self.changed('DIMENSION', **geometry), words)
        for geometry, words in [(dict(content='^@BMa.bmp'), '^@ で始まる文字'),
                                (dict(font_name='@ＭＳ ゴシック'), '字形の名前が @ で始まる文字'),
                                (dict(content=''), '中身が空の文字'),
                                (dict(content='A\nB'), '改行など'),
                                (dict(text_type=10001), '文字種が 0〜10 のほかの文字'),
                                (dict(angle=90.0), '角度と、始点から終点への向きが合わない文字'),
                                (dict(angle=float('nan')), '角度が -360° より大きく 360° より小さいほかの文字'),
                                (dict(angle=360.0), '角度が -360° より大きく 360° より小さいほかの文字'),
                                (dict(angle=-360.0), '角度が -360° より大きく 360° より小さいほかの文字'),
                                (dict(angle=float('inf')), '角度が -360° より大きく 360° より小さいほかの文字')]:
            with self.subTest(words=words):
                self.assertRefused(*self.changed('TEXT', **geometry), words)
        # 仮点は動かさない（#151）。点マーカサイズ変更のときだけ、見本で確かめていないので拒否する。
        cad, group = self.changed('POINT', is_temporary=True)
        entities, header = cad.entities, json.dumps(cad.header, default=str)
        with self.assertRaises(ValueError) as caught:
            cad.set_group_scale(group, 100, keep_real_size=True, scale_point_markers=True)
        self.assertIn('点マーカサイズ変更のときの仮点', str(caught.exception))
        self.assertIs(cad.entities, entities)
        self.assertEqual(json.dumps(cad.header, default=str), header)
        cad.set_group_scale(group, 100, keep_real_size=True)
        point = [e for e in cad.entities if e.entity_type == 'POINT' and e.geometry['is_temporary']][0]
        self.assertEqual(dict(point.geometry), dict([e for e in entities if e.entity_type == 'POINT'
                                                     and e.geometry['is_temporary']][0].geometry))
        self.assertRefused(*self.changed('CIRCLE_SOLID', flatness=0.5), '円のソリッド')

    def test_refuses_block_whose_definition_holds_unverified_kinds(self):
        for kind, geometry in (('DIMENSION', {}), ('CIRCLE_SOLID', {}), ('CIRCLE', {'flatness': 0.5}), ('ARC', {'flatness': 0.5}),
                               ('POINT', {'is_temporary': True})):
            with self.subTest(kind=kind):
                cad = self.open()
                child = [e for e in cad.entities if e.entity_type == kind][0]
                child = replace(child, geometry={**child.geometry, **geometry})
                definition = cad.block_definitions[0]
                cad.block_definitions = (replace(definition, entities=definition.entities + (child,)),) + tuple(cad.block_definitions[1:])
                self.assertRefused(cad, 4, '見本で確かめていない要素')

    def test_refuses_protected_group_or_layer(self):
        for where in ('group', 'layer'):
            with self.subTest(where=where):
                cad = self.open()
                if where == 'group':
                    cad.header['layer_groups'][1]['protect'] = 1
                else:
                    cad.header['layer_groups'][1]['layers'][3]['protect'] = 2
                self.assertRefused(cad, 1, '保護')

    def test_ordinary_point_marker_scale_stays_zero(self):
        cad = self.open()
        cad.set_group_scale(1, 30, keep_real_size=True, scale_point_markers=True)
        ordinary = [e for e in cad.entities if e.entity_type == 'POINT' and e.attributes['layer_group'] == 1
                    and not e.geometry['code']]
        self.assertTrue(ordinary)
        self.assertTrue(all(e.geometry['scale'] == 0.0 for e in ordinary))

    def test_failure_on_the_way_changes_nothing(self):
        from unittest import mock
        from jwwkit.model import editing
        cad = self.open(); entities, header = cad.entities, json.dumps(cad.header, default=str)
        real, calls = editing.checked, []
        def failing(document, original, record):
            calls.append(1)
            if len(calls) == 3:
                raise ValueError('test failure')
            return real(document, original, record)
        with mock.patch.object(editing, 'checked', failing):
            with self.assertRaises(ValueError) as caught:
                cad.set_group_scale(1, 100, keep_real_size=True)
        self.assertIn('keep_real_size: 換算した要素が、jwwkit の要素の確かめを通りませんでした（群 1', str(caught.exception))
        self.assertEqual(str(caught.exception.__cause__), 'test failure')
        self.assertIs(cad.entities, entities)
        self.assertEqual(json.dumps(cad.header, default=str), header)

    def test_edit_result_counts_changed_elements(self):
        from jwwkit._edit_result_core import apply_method
        cad = self.open()
        result, _ = apply_method(cad, 'set_group_scale', layer_group=1, scale=100, keep_real_size=True)
        changed = sum(e.attributes['layer_group'] == 1 for e in self.open().entities)
        self.assertEqual(sum(1 for c in result['changes'] if c.get('resource_type') != 'group'), changed)
        self.assertFalse([w for w in result['warnings'] if w['code'] == 'GROUP_SCALE_PAPER_FIXED'])

    def test_plan_refuses_a_deletion_inside_the_rescaled_group(self):
        from unittest import mock
        cad = self.open()
        actions = [dict(op='set_group_scale', kwargs=dict(layer_group=1, scale=100, keep_real_size=True))]
        planned = write_plan(cad, [], actions, self.folder / 'out.jww', self.folder / 'plan.json')
        real = CadDocument.set_group_scale
        def also_deletes(self_, *args, **kwargs):
            real(self_, *args, **kwargs)
            index = [i for i, e in enumerate(self_.entities) if e.attributes['layer_group'] == 1][0]
            self_.entities = self_.entities[:index] + self_.entities[index + 1:]
        with mock.patch.object(CadDocument, 'set_group_scale', also_deletes):
            with self.assertRaises(ValueError) as caught:
                execute_plan(planned['path'], approved_sha256=planned['sha256'])
        self.assertIn('Non-target entity changed', str(caught.exception))
        self.assertFalse((self.folder / 'out.jww').exists())

    def test_plan_refuses_a_value_the_rule_does_not_give(self):
        from unittest import mock
        cad = self.open()
        actions = [dict(op='set_group_scale', kwargs=dict(layer_group=1, scale=100, keep_real_size=True))]
        planned = write_plan(cad, [], actions, self.folder / 'out.jww', self.folder / 'plan.json')
        real = CadDocument.set_group_scale
        def nudges(self_, *args, **kwargs):
            real(self_, *args, **kwargs)
            index = [i for i, e in enumerate(self_.entities) if e.entity_type == 'LINE' and e.attributes['layer_group'] == 1][0]
            entities = list(self_.entities)
            entities[index] = replace(entities[index], geometry={**entities[index].geometry, 'start_x': entities[index].geometry['start_x'] + 1})
            self_.entities = tuple(entities)
        with mock.patch.object(CadDocument, 'set_group_scale', nudges):
            with self.assertRaises(ValueError):
                execute_plan(planned['path'], approved_sha256=planned['sha256'])

class JwcadSampleTests151(unittest.TestCase):
    """#151：v0 は、jwwkit で角度のある文字・半角のかなの文字・中身の違うブロックを足した図面に、
    Jw_cad 10.03.6 で縦書きの文字 2 個と入れ子のブロックを足して保存したもの（151-s1b）。v3・v4 などは、
    その群を Jw_cad の「実寸固定」で 1/50 から 1/100・1/30 にした見本。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def converted(self, group, scale):
        cad = CadDocument.open(FIXTURES / 'v0.jww')
        cad.set_group_scale(group, scale, keep_real_size=True)
        return cad, CadDocument.open(FIXTURES / f'v{group}{"" if scale == 100 else "n30"}.jww')

    def test_blocks_with_other_kinds_inside_match_bytes(self):
        for scale in (100, 30):
            with self.subTest(scale=scale):
                cad, _ = self.converted(4, scale)
                out = self.folder / f'out{scale}.jww'; cad.save(out)
                ours = out.read_bytes()
                sample = (FIXTURES / f'v4{"" if scale == 100 else "n30"}.jww').read_bytes()
                self.assertEqual(len(ours), len(sample))
                self.assertEqual({i for i in range(len(ours)) if ours[i] != sample[i]} - RESAVE, set())

    def test_vertical_text_uses_width_as_height(self):
        # Jw_cad の縦書きは flag の 32 の位で記録され、角度 0、終点は横に「字数 × 高さ」。中心の高さに幅を使う。
        # 群 3 のほかの形に頼らないように、縦書きの文字のほかの文字（角度・半角のかな）を除いてから換算する。
        for scale in (100, 30):
            with self.subTest(scale=scale):
                cad = CadDocument.open(FIXTURES / 'v0.jww')
                cad.entities = tuple(e for e in cad.entities if not (
                    e.entity_type == 'TEXT' and e.attributes['layer_group'] == 3 and not e.attributes['flag'] & 32
                    and (e.geometry['angle'] != 0 or any('\uff61' <= c <= '\uff9f' for c in e.geometry['content']))))
                cad.set_group_scale(3, scale, keep_real_size=True)
                sample = CadDocument.open(FIXTURES / f'v3{"" if scale == 100 else "n30"}.jww')
                ours = [e.geometry for e in cad.entities if e.entity_type == 'TEXT' and e.attributes['flag'] & 32]
                theirs = [e.geometry for e in sample.entities if e.entity_type == 'TEXT' and e.attributes['flag'] & 32]
                self.assertEqual(len(ours), 2)
                self.assertEqual([dict(g) for g in ours], [dict(g) for g in theirs])

    def test_text_group_matches_jwcad_with_last_digit_tolerance_for_angled_text(self):
        # 角度のある文字だけは、位置と角度が Jw_cad と最後の桁で違うことがある（151-s1b で最大 3e-14 ほど）。
        for scale in (100, 30):
            with self.subTest(scale=scale):
                cad, sample = self.converted(3, scale)
                self.assertEqual(cad.get_group_scale(3), sample.get_group_scale(3))
                self.assertEqual(len(cad.entities), len(sample.entities))
                for ours, theirs in zip(cad.entities, sample.entities):
                    self.assertEqual((ours.entity_type, dict(ours.attributes)), (theirs.entity_type, dict(theirs.attributes)))
                    angled = ours.entity_type == 'TEXT' and theirs.geometry['angle'] != 0
                    for key, value in theirs.geometry.items():
                        if angled and key in ('start_x', 'start_y', 'end_x', 'end_y', 'angle'):
                            self.assertAlmostEqual(ours.geometry[key], value, delta=1e-12, msg=key)
                        else:
                            self.assertEqual(ours.geometry[key], value, msg=key)

    def test_refuses_vertical_text_with_an_angle(self):
        cad = CadDocument.open(FIXTURES / 'v0.jww')
        index = [i for i, e in enumerate(cad.entities) if e.entity_type == 'TEXT' and e.attributes['flag'] & 32][0]
        entities = list(cad.entities)
        g = entities[index].geometry
        # 印 32 の 90° は 151-s2 で確かめたので、見本のない 270° で拒否を確かめる。
        entities[index] = replace(entities[index], geometry={**g, 'angle': 270.0, 'end_x': g['start_x'],
                                                             'end_y': g['start_y'] - (g['end_x'] - g['start_x'])})
        cad.entities = tuple(entities)
        with self.assertRaises(ValueError) as caught:
            cad.set_group_scale(3, 100, keep_real_size=True)
        self.assertIn('角度のある縦書きの文字', str(caught.exception))


    def test_plan_execution_with_new_shapes(self):
        for group in (3, 4):
            with self.subTest(group=group):
                cad = CadDocument.open(FIXTURES / 'v0.jww')
                actions = [dict(op='set_group_scale', kwargs=dict(layer_group=group, scale=30, keep_real_size=True))]
                out = self.folder / f'planned{group}.jww'
                planned = write_plan(cad, [], actions, out, self.folder / f'plan{group}.json')
                execute_plan(planned['path'], approved_sha256=planned['sha256'])
                direct, _ = self.converted(group, 30)
                self.assertEqual([e.geometry for e in CadDocument.open(out).entities], [e.geometry for e in direct.entities])

    def test_refuses_nested_or_cyclic_definitions_with_unverified_inside(self):
        base = CadDocument.open(FIXTURES / 'v0.jww')
        nested = [d for d in base.block_definitions if any(c.entity_type == 'BLOCK' for c in d.entities)][0]
        inner_number = [c for c in nested.entities if c.entity_type == 'BLOCK'][0].geometry['def_number']
        dimension = [e for e in CadDocument.open(FIXTURES / 'b0.jww').entities if e.entity_type == 'DIMENSION'][0]
        for case in ('inner_dimension', 'cycle'):
            with self.subTest(case=case):
                cad = CadDocument.open(FIXTURES / 'v0.jww')
                definitions = list(cad.block_definitions)
                k = [i for i, d in enumerate(definitions) if d.number == inner_number][0]
                if case == 'inner_dimension':
                    definitions[k] = replace(definitions[k], entities=definitions[k].entities + (dimension,))
                else:
                    loop = [c for c in nested.entities if c.entity_type == 'BLOCK'][0]
                    loop = replace(loop, geometry={**loop.geometry, 'def_number': nested.number})
                    definitions[k] = replace(definitions[k], entities=definitions[k].entities + (loop,))
                cad.block_definitions = tuple(definitions)
                entities = cad.entities
                with self.assertRaises(ValueError) as caught:
                    cad.set_group_scale(4, 100, keep_real_size=True)
                self.assertIn('見本で確かめていない要素', str(caught.exception))
                self.assertIs(cad.entities, entities)

    def test_refuses_text_whose_start_and_end_disagree(self):
        cad = CadDocument.open(FIXTURES / 'v0.jww')
        index = [i for i, e in enumerate(cad.entities) if e.entity_type == 'TEXT' and e.geometry['angle'] == 0
                 and not e.attributes['flag'] & 32 and e.attributes['layer_group'] == 3][0]
        for change, words in ((lambda g: {'end_y': g['start_y'] + 1}, '角度 0 で始点と終点の高さが違う文字'),
                              (lambda g: {'end_x': g['start_x'], 'end_y': g['start_y']}, '始点と終点が同じ文字')):
            with self.subTest(words=words):
                cad = CadDocument.open(FIXTURES / 'v0.jww')
                entities = list(cad.entities)
                g = entities[index].geometry
                entities[index] = replace(entities[index], geometry={**g, **change(g)})
                cad.entities = tuple(entities)
                with self.assertRaises(ValueError) as caught:
                    cad.set_group_scale(3, 100, keep_real_size=True)
                self.assertIn(words, str(caught.exception))

    def test_refuses_missing_empty_or_unverified_definitions(self):
        base = CadDocument.open(FIXTURES / 'v0.jww')
        text_def = [d for d in base.block_definitions if [c.entity_type for c in d.entities] == ['TEXT']][0]
        arc_def = [d for d in base.block_definitions if 'ARC' in [c.entity_type for c in d.entities]][0]
        def edit(number, change):
            cad = CadDocument.open(FIXTURES / 'v0.jww')
            cad.block_definitions = tuple(change(d) if d.number == number else d for d in cad.block_definitions)
            return cad
        def child(d, kind, **geometry):
            return replace(d, entities=tuple(replace(c, geometry={**c.geometry, **geometry}) if c.entity_type == kind else c
                                             for c in d.entities))
        def flagged(d):
            return replace(d, entities=tuple(replace(c, attributes={**c.attributes, 'flag': 32}) for c in d.entities))
        cases = {
            'empty': edit(text_def.number, lambda d: replace(d, entities=())),
            'missing': edit(text_def.number, lambda d: replace(d, number=999)),
            'elliptic_arc': edit(arc_def.number, lambda d: child(d, 'ARC', flatness=0.5)),
            'image_text': edit(text_def.number, lambda d: child(d, 'TEXT', content='^@BMa.bmp')),
            'at_font_text': edit(text_def.number, lambda d: child(d, 'TEXT', font_name='@ＭＳ ゴシック')),
            'vertical_text': edit(text_def.number, flagged),
        }
        for case, cad in cases.items():
            with self.subTest(case=case):
                entities = cad.entities
                with self.assertRaises(ValueError) as caught:
                    cad.set_group_scale(4, 100, keep_real_size=True)
                self.assertIn('見本で確かめていない要素', str(caught.exception))
                self.assertIs(cad.entities, entities)

    def test_angles_without_samples_keep_length_height_and_move_the_frame_center(self):
        # 180°・300° などは見本がないが、決まり（回転した枠の中心に f を掛け、長さ・高さを変えない）を合成の文字で確かめる。
        import math
        for angle in (180.0, 300.0, -45.0):
            with self.subTest(angle=angle):
                cad = CadDocument.open(FIXTURES / 'b0.jww')
                text = cad.add_text((10.0, 20.0), None, 'AB', angle=angle, layer_group=6)
                g = text.geometry
                cad.set_group_scale(6, 30, keep_real_size=True)
                h = [e for e in cad.entities if e.entity_type == 'TEXT' and e.attributes['layer_group'] == 6][-1].geometry
                f = 50 / 30
                def center(x):
                    t = math.radians(x['angle']); length = math.hypot(x['end_x'] - x['start_x'], x['end_y'] - x['start_y'])
                    return (x['start_x'] + length / 2 * math.cos(t) - x['size_y'] / 2 * math.sin(t),
                            x['start_y'] + length / 2 * math.sin(t) + x['size_y'] / 2 * math.cos(t))
                for a, b in zip(center(h), center(g)):
                    self.assertAlmostEqual(a, b * f, delta=1e-12)
                self.assertAlmostEqual(math.hypot(h['end_x'] - h['start_x'], h['end_y'] - h['start_y']),
                                       math.hypot(g['end_x'] - g['start_x'], g['end_y'] - g['start_y']), delta=1e-12)
                self.assertEqual((h['size_x'], h['size_y'], h['spacing']), (g['size_x'], g['size_y'], g['spacing']))
                self.assertAlmostEqual((h['angle'] - angle + 180) % 360 - 180, 0, delta=1e-9)

    def test_refuses_text_with_unverified_flag(self):
        for flag in (4, 16, 8192, 16404):
            with self.subTest(flag=flag):
                cad = CadDocument.open(FIXTURES / 'v0.jww')
                index = [i for i, e in enumerate(cad.entities) if e.entity_type == 'TEXT' and e.attributes['layer_group'] == 3][0]
                entities = list(cad.entities)
                entities[index] = replace(entities[index], attributes={**entities[index].attributes, 'flag': flag})
                cad.entities = tuple(entities)
                with self.assertRaises(ValueError) as caught:
                    cad.set_group_scale(3, 100, keep_real_size=True)
                self.assertIn(f'要素の印が見本で確かめていない値の文字（印 {flag}）', str(caught.exception))
                definitions = CadDocument.open(FIXTURES / 'v0.jww')
                text_def = [d for d in definitions.block_definitions if [c.entity_type for c in d.entities] == ['TEXT']][0]
                definitions.block_definitions = tuple(
                    replace(d, entities=tuple(replace(c, attributes={**c.attributes, 'flag': flag}) for c in d.entities))
                    if d.number == text_def.number else d for d in definitions.block_definitions)
                with self.assertRaises(ValueError) as caught:
                    definitions.set_group_scale(4, 100, keep_real_size=True)
                self.assertIn('見本で確かめていない要素', str(caught.exception))


class JwcadSampleTests151s2(unittest.TestCase):
    """#151（151-s2）：d2 は、jwwkit で群 3 に要素の印が 0・32 のほかの値の文字を足した合成の図面。w0 は、
    Jw_cad 10.03.6 で d2 に印 32 の 90° の縦書きの文字を足して保存したもの。w3・w3n30 は、その群 3 を
    Jw_cad の「実寸固定」で 1/100・1/30 にした見本。確かめたのは、その印の文字を Jw_cad がどう動かすかだけで、
    どの操作で印が付くかは確かめていない。"""

    FLAGS = {2, 34, 2048, 2050, 2080, 16384, 16386, 16400, 16402, 16432}

    def test_jwcad_kept_the_flags_and_values_written_by_jwwkit(self):
        d2, w0 = CadDocument.open(FIXTURES / 'd2.jww'), CadDocument.open(FIXTURES / 'w0.jww')
        ours = {e.geometry['content']: (e.attributes['flag'], dict(e.geometry)) for e in d2.entities if e.entity_type == 'TEXT'}
        theirs = {e.geometry['content']: (e.attributes['flag'], dict(e.geometry)) for e in w0.entities if e.entity_type == 'TEXT'}
        self.assertEqual({k: v for k, v in theirs.items() if k in ours}, ours)
        self.assertEqual({flag for flag, _ in ours.values()} - {0, 32}, self.FLAGS)
        flagged = [e for e in d2.entities if e.entity_type == 'TEXT' and e.attributes['flag'] not in (0, 32)]
        self.assertEqual(len(flagged), 17)
        self.assertEqual(len({e.geometry['content'] for e in flagged}), 17)

    def test_accepted_flags_are_the_checked_ones(self):
        self.assertEqual(group_rescale.TEXT_FLAGS, self.FLAGS | {0, 32} | JwcadSampleTests151s3.FLAGS)

    def test_text_group_matches_jwcad(self):
        for scale, name in ((100, 'w3'), (30, 'w3n30')):
            with self.subTest(name=name):
                cad = CadDocument.open(FIXTURES / 'w0.jww')
                cad.set_group_scale(3, scale, keep_real_size=True)
                sample = CadDocument.open(FIXTURES / f'{name}.jww')
                self.assertEqual(cad.get_group_scale(3), sample.get_group_scale(3))
                self.assertEqual(len(cad.entities), len(sample.entities))
                for ours, theirs in zip(cad.entities, sample.entities):
                    self.assertEqual((ours.entity_type, dict(ours.attributes)), (theirs.entity_type, dict(theirs.attributes)))
                    angled = ours.entity_type == 'TEXT' and theirs.geometry['angle'] != 0
                    for key, value in theirs.geometry.items():
                        if angled and key in ('start_x', 'start_y', 'end_x', 'end_y', 'angle'):
                            self.assertAlmostEqual(ours.geometry[key], value, delta=1e-12, msg=key)
                        else:
                            self.assertEqual(ours.geometry[key], value, msg=key)
                vertical = [(o.geometry, t.geometry) for o, t in zip(cad.entities, sample.entities)
                            if o.entity_type == 'TEXT' and o.attributes['flag'] == 32 and t.geometry['angle'] == 90]
                self.assertEqual(len(vertical), 1)
                self.assertEqual(dict(vertical[0][0]), dict(vertical[0][1]))
                # 幅と高さが違うので、高さで求める決まりでは合わない（幅の決まりを確かめたことになる）。
                self.assertNotEqual(vertical[0][1]['size_x'], vertical[0][1]['size_y'])

    def test_refuses_vertical_text_with_other_angle_or_flag(self):
        for flag, angle in ((32, 270.0), (16432, 90.0), (34, 90.0), (2080, 90.0), (32, 30.0), (32, -270.0),
                            (32, 90.0000001)):
            with self.subTest(flag=flag, angle=angle):
                cad = CadDocument.open(FIXTURES / 'w0.jww')
                index = [i for i, e in enumerate(cad.entities)
                         if e.entity_type == 'TEXT' and e.attributes['flag'] == 32 and e.geometry['angle'] == 90][0]
                entities = list(cad.entities)
                g = dict(entities[index].geometry)
                if angle != 90.0:
                    # 向きを角度に合わせる（向きの食い違いで拒否されないように）。
                    length = math.hypot(g['end_x'] - g['start_x'], g['end_y'] - g['start_y'])
                    g.update(angle=angle, end_x=g['start_x'] + length * math.cos(math.radians(angle)),
                             end_y=g['start_y'] + length * math.sin(math.radians(angle)))
                entities[index] = replace(entities[index], geometry=g, attributes={**entities[index].attributes, 'flag': flag})
                cad.entities = tuple(entities)
                before = cad.entities
                with self.assertRaises(ValueError) as caught:
                    cad.set_group_scale(3, 100, keep_real_size=True)
                self.assertIn('角度のある縦書きの文字', str(caught.exception))
                self.assertIs(cad.entities, before)
                self.assertEqual(cad.get_group_scale(3), 50)


class JwcadSampleTests151s3(unittest.TestCase):
    """#151（151-s3）：d4 は、151-s2 の w0 に jwwkit で群 3 の文字 6 個（要素の印 18448・17424 の角度 0 と 30°、印 0 の 30°、
    印 32 の角度 0 の縦書き）を足した合成の図面。s3-w0 は、Jw_cad 10.03.6 で d4 をそのまま保存したもの。s3-x3・s3-x3n30 は、
    その群 3 を「実寸固定」「文字サイズ変更」ありで 1/100・1/30 にした見本。s3-y3・s3-y3n30 は、チェックなしの見本。"""

    FLAGS = {17424, 18448}
    SAMPLES = (('s3-y3', 100, False), ('s3-y3n30', 30, False), ('s3-x3', 100, True), ('s3-x3n30', 30, True))
    # Jw_cad と最後の桁が違う値（151-s3 で測った最大：位置 5.7e-14、大きさ 2.7e-14、角度 1.6e-13 度）。
    TOLERANCE = 1e-12

    def test_jwcad_kept_the_flags_written_by_jwwkit(self):
        d4, w0 = CadDocument.open(FIXTURES / 'd4.jww'), CadDocument.open(FIXTURES / 's3-w0.jww')
        self.assertEqual([(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in w0.entities],
                         [(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in d4.entities])
        flags = [e.attributes['flag'] for e in w0.entities if e.entity_type == 'TEXT' and e.attributes['flag'] in self.FLAGS]
        self.assertEqual(sorted(flags), [17424, 17424, 18448, 18448])

    def test_group_matches_jwcad(self):
        for name, scale, text_size in self.SAMPLES:
            with self.subTest(name=name):
                cad = CadDocument.open(FIXTURES / 's3-w0.jww')
                cad.set_group_scale(3, scale, keep_real_size=True, scale_text_size=text_size)
                sample = CadDocument.open(FIXTURES / f'{name}.jww')
                self.assertEqual([cad.get_group_scale(g) for g in range(16)], [sample.get_group_scale(g) for g in range(16)])
                self.assertEqual(len(cad.entities), len(sample.entities))
                for ours, theirs in zip(cad.entities, sample.entities):
                    self.assertEqual((ours.entity_type, dict(ours.attributes)), (theirs.entity_type, dict(theirs.attributes)))
                    angled = ours.entity_type == 'TEXT' and theirs.geometry['angle'] != 0
                    for key, value in theirs.geometry.items():
                        # 幅つきで比べるのは、最後の桁が違うと分かっている所だけ：文字サイズ変更ありの文字の値と、
                        # 角度のある文字の位置・角度。チェックなしの角度 0 の文字と、文字の大きさ・字間は完全に一致する。
                        loose = ours.entity_type == 'TEXT' and isinstance(value, float) and (
                            text_size or (angled and key in ('start_x', 'start_y', 'end_x', 'end_y', 'angle')))
                        if loose:
                            self.assertAlmostEqual(ours.geometry[key], value, delta=self.TOLERANCE, msg=key)
                        else:
                            self.assertEqual(ours.geometry[key], value, msg=key)
                # ブロックの定義（中の文字を含む）は変えない。Jw_cad の見本でも変わっていない。
                self.assertEqual([(d.number, [(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in d.entities])
                                  for d in cad.block_definitions],
                                 [(d.number, [(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in d.entities])
                                  for d in sample.block_definitions])

    def test_samples_have_angled_and_vertical_texts(self):
        w0 = CadDocument.open(FIXTURES / 's3-w0.jww')
        texts = [e for e in w0.entities if e.entity_type == 'TEXT' and e.attributes['layer_group'] == 3]
        self.assertEqual(len(texts), 43)
        self.assertEqual({e.geometry['angle'] for e in texts}, {0.0, 30.0, 90.0})
        self.assertIn((32, 90.0), {(e.attributes['flag'], e.geometry['angle']) for e in texts})
        pairs = {(e.attributes['flag'], e.geometry['angle']) for e in texts}
        self.assertLessEqual({(17424, 0.0), (17424, 30.0), (18448, 0.0), (18448, 30.0), (32, 0.0)}, pairs)

    def test_text_size_changes_only_with_the_check(self):
        w0 = CadDocument.open(FIXTURES / 's3-w0.jww')
        texts = [e.geometry for e in w0.entities if e.entity_type == 'TEXT' and e.attributes['layer_group'] == 3]
        for name, scale, text_size in self.SAMPLES:
            with self.subTest(name=name):
                sample = CadDocument.open(FIXTURES / f'{name}.jww')
                theirs = [e.geometry for e in sample.entities if e.entity_type == 'TEXT' and e.attributes['layer_group'] == 3]
                factor = 50 / scale
                for before, after in zip(texts, theirs):
                    if text_size:
                        self.assertEqual(after['text_type'], 0)
                        self.assertAlmostEqual(after['size_y'], before['size_y'] * factor, delta=self.TOLERANCE)
                    else:
                        self.assertEqual((after['text_type'], after['size_x'], after['size_y'], after['spacing']),
                                         (before['text_type'], before['size_x'], before['size_y'], before['spacing']))

    def test_text_size_keeps_block_definitions_with_text(self):
        # 151-s4 の x4n30：Jw_cad は、文字サイズ変更でもブロックの定義（中の文字）を変えず、置いた位置と倍率だけを変えた。
        cad = CadDocument.open(FIXTURES / 'v0.jww')
        definitions = [(d.number, [dict(e.geometry) for e in d.entities]) for d in cad.block_definitions]
        cad.set_group_scale(4, 100, keep_real_size=True, scale_text_size=True)
        self.assertEqual(cad.get_group_scale(4), 100)
        self.assertEqual([(d.number, [dict(e.geometry) for e in d.entities]) for d in cad.block_definitions], definitions)

    def test_text_size_keeps_nested_block_definitions_with_text(self):
        cad = CadDocument.open(FIXTURES / 'v0.jww')
        numbers = {d.number: d for d in cad.block_definitions}
        with_text = [n for n, d in numbers.items() if [c.entity_type for c in d.entities] == ['TEXT']][0]
        outer = [d for d in cad.block_definitions if any(c.entity_type == 'BLOCK' for c in d.entities)][0]
        children = [replace(c, geometry={**c.geometry, 'def_number': with_text}) if c.entity_type == 'BLOCK' else c
                    for c in outer.entities]
        cad.block_definitions = tuple(replace(d, entities=tuple(children)) if d is outer else d for d in cad.block_definitions)
        definitions = [(d.number, [dict(e.geometry) for e in d.entities]) for d in cad.block_definitions]
        cad.set_group_scale(4, 100, keep_real_size=True, scale_text_size=True)
        self.assertEqual([(d.number, [dict(e.geometry) for e in d.entities]) for d in cad.block_definitions], definitions)

    def test_text_size_accepts_blocks_without_text(self):
        cad = CadDocument.open(FIXTURES / 's3-w0.jww')
        self.assertTrue(any(e.entity_type == 'BLOCK' and e.attributes['layer_group'] == 4 for e in cad.entities))
        cad.set_group_scale(4, 100, keep_real_size=True, scale_text_size=True)
        self.assertEqual(cad.get_group_scale(4), 100)

    def test_scale_text_size_needs_keep_real_size(self):
        cad = CadDocument.open(FIXTURES / 's3-w0.jww')
        with self.assertRaises(ValueError):
            cad.set_group_scale(3, 100, scale_text_size=True)
        with self.assertRaises(TypeError):
            cad.set_group_scale(3, 100, keep_real_size=True, scale_text_size=1)
        self.assertEqual(cad.get_group_scale(3), 50)

    def test_saved_and_reopened(self):
        with tempfile.TemporaryDirectory() as folder:
            cad = CadDocument.open(FIXTURES / 's3-w0.jww')
            cad.set_group_scale(3, 30, keep_real_size=True, scale_text_size=True)
            out = Path(folder) / 'x3n30.jww'
            cad.save(out)
            again = CadDocument.open(out)
            self.assertEqual(again.get_group_scale(3), 30)
            self.assertEqual([dict(e.geometry) for e in again.entities], [dict(e.geometry) for e in cad.entities])

    def test_plan_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            cad = CadDocument.open(FIXTURES / 's3-w0.jww')
            actions = [dict(op='set_group_scale', kwargs=dict(layer_group=3, scale=30, keep_real_size=True, scale_text_size=True))]
            planned = write_plan(cad, [], actions, folder / 'planned.jww', folder / 'plan.json')
            execute_plan(planned['path'], approved_sha256=planned['sha256'])
            direct = CadDocument.open(FIXTURES / 's3-w0.jww')
            direct.set_group_scale(3, 30, keep_real_size=True, scale_text_size=True)
            self.assertEqual([e.geometry for e in CadDocument.open(folder / 'planned.jww').entities],
                             [e.geometry for e in direct.entities])


class JwcadSampleTests151s4(unittest.TestCase):
    """#151（151-s4）：d5 は、151-s3 の w0 に jwwkit で、群 1 に文字、群 3 に 330°・200° の文字、群 4 に中に文字を持つブロック、
    群 7 にだ円・だ円の弧・仮点 2 個を足した合成の図面。s4-w0 は、Jw_cad 10.03.6 で d5 をそのまま保存したもの。
    s4-e7・s4-e7n30 は群 7、s4-k5・s4-k5n30・s4-k5xn30 は群 5（寸法図形）、s4-x3n30 は群 3、s4-x4n30 は群 4、
    s4-q1n30 は群 1 を、実寸固定で変えた見本（x・q は文字サイズ変更あり、q は点マーカサイズ変更もあり）。"""

    TOLERANCE = 1e-12

    def open(self, name='s4-w0'):
        return CadDocument.open(FIXTURES / f'{name}.jww')

    def test_jwcad_kept_the_synthetic_values(self):
        d5, w0 = CadDocument.open(FIXTURES / 'd5.jww'), self.open()
        self.assertEqual([(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in w0.entities],
                         [(e.entity_type, dict(e.attributes), dict(e.geometry)) for e in d5.entities])
        self.assertEqual(len(w0.entities), 81)

    def compare(self, cad, sample, group, skip=lambda e: False):
        self.assertEqual(cad.get_group_scale(group), sample.get_group_scale(group))
        ours = [e for e in cad.entities if not skip(e)]
        theirs = [e for e in sample.entities if not skip(e)]
        self.assertEqual(len(ours), len(theirs))
        for o, t in zip(ours, theirs):
            self.assertEqual((o.entity_type, dict(o.attributes)), (t.entity_type, dict(t.attributes)))
            self.assertEqual(set(o.geometry), set(t.geometry))
            if o.attributes['layer_group'] != group:
                self.assertEqual(dict(o.geometry), dict(t.geometry))  # 変えていない群は、最後の桁まで同じ
                continue
            for key, value in t.geometry.items():
                if o.entity_type == 'TEXT' and isinstance(value, float):
                    self.assertAlmostEqual(o.geometry[key], value, delta=self.TOLERANCE, msg=key)
                else:
                    self.assertEqual(o.geometry[key], value, msg=(o.entity_type, key))
        self.assertEqual([(d.number, [dict(e.geometry) for e in d.entities]) for d in cad.block_definitions],
                         [(d.number, [dict(e.geometry) for e in d.entities]) for d in sample.block_definitions])

    def test_ellipse_arcs_match_jwcad(self):
        # 群 7 の仮点は、まだ受け付けないので外して比べる（Jw_cad は仮点を動かさなかった。決まりは未決）。
        temporary = lambda e: e.entity_type == 'POINT' and e.geometry['is_temporary']
        for name, scale in (('s4-e7', 100), ('s4-e7n30', 30)):
            with self.subTest(name=name):
                cad = self.open()
                cad.entities = tuple(e for e in cad.entities if not temporary(e))
                cad.set_group_scale(7, scale, keep_real_size=True)
                sample = self.open(name)
                self.compare(cad, sample, 7, skip=temporary)
                # Jw_cad は仮点を動かさなかった（決まりにはしていない。151-s5 で確かめる）。
                self.assertEqual([dict(e.geometry) for e in sample.entities if temporary(e)],
                                 [dict(e.geometry) for e in self.open().entities if temporary(e)])
                flat = [e for e in sample.entities if e.attributes['layer_group'] == 7 and e.entity_type in ('ARC', 'CIRCLE')]
                self.assertEqual(sorted(e.geometry['flatness'] for e in flat), [0.5, 0.6])

    def test_text_size_samples_match_jwcad(self):
        for name, group, options in (('s4-x3n30', 3, {}), ('s4-x4n30', 4, {}), ('s4-q1n30', 1, {'scale_point_markers': True})):
            with self.subTest(name=name):
                cad = self.open()
                cad.set_group_scale(group, 30, keep_real_size=True, scale_text_size=True, **options)
                self.compare(cad, self.open(name), group)

    def test_jwcad_normalized_angles_above_180(self):
        sample = self.open('s4-x3n30')
        angles = sorted(round(e.geometry['angle'], 9) for e in sample.entities
                        if e.entity_type == 'TEXT' and e.geometry['content'] in ('角330', '角200'))
        self.assertEqual(angles, [-160.0, -30.0])

    def test_dimensions_and_temporary_points_match_jwcad(self):
        # 151-s5 で決まりにした寸法図形と仮点を、151-s4 の見本でも確かめる（寸法図形は最後の桁の差だけ）。
        for name, group, scale, options in (('s4-k5', 5, 100, {}), ('s4-k5n30', 5, 30, {}),
                                            ('s4-k5xn30', 5, 30, {'scale_text_size': True}),
                                            ('s4-e7', 7, 100, {}), ('s4-e7n30', 7, 30, {})):
            with self.subTest(name=name):
                cad = self.open()
                cad.set_group_scale(group, scale, keep_real_size=True, **options)
                compare_with_sample(self, cad, self.open(name), group)

    def test_temporary_points_with_point_markers_stay_refused(self):
        cad = self.open()
        entities, header = cad.entities, json.dumps(cad.header, default=str)
        with self.assertRaises(ValueError) as caught:
            cad.set_group_scale(7, 100, keep_real_size=True, scale_point_markers=True)
        self.assertIn('点マーカサイズ変更のときの仮点', str(caught.exception))
        self.assertIs(cad.entities, entities)
        self.assertEqual(json.dumps(cad.header, default=str), header)

    def test_jwcad_dimension_observations(self):
        # 151-s4 の見本で見えたこと（151-s5 で、置き直しの決まりにした）。
        w0 = [e for e in self.open().entities if e.entity_type == 'DIMENSION'][0].geometry
        for name, scale, text_size in (('s4-k5', 100, False), ('s4-k5n30', 30, False), ('s4-k5xn30', 30, True)):
            with self.subTest(name=name):
                f = 50 / scale
                d = [e for e in self.open(name).entities if e.entity_type == 'DIMENSION'][0].geometry
                for key in ('start_x', 'start_y', 'end_x', 'end_y'):
                    self.assertAlmostEqual(d['line'][key], w0['line'][key] * f, delta=self.TOLERANCE)
                text, line = d['text'], d['line']
                self.assertEqual(text['content'], w0['text']['content'])
                self.assertAlmostEqual(text['start_y'] - line['start_y'], w0['text']['start_y'] - w0['line']['start_y'],
                                       delta=self.TOLERANCE)  # 文字は、寸法線から元と同じ紙面の間あき
                self.assertAlmostEqual((text['start_x'] + text['end_x']) / 2, (line['start_x'] + line['end_x']) / 2,
                                       delta=self.TOLERANCE)  # 横は寸法線のまん中
                self.assertAlmostEqual(text['size_x'], w0['text']['size_x'] * (f if text_size else 1), delta=self.TOLERANCE)


class JwcadSampleTests151s5(unittest.TestCase):
    """#151（151-s5）：d6 は、s4-w0 に jwwkit で、群 0 に寸法図形の下書きの線 4 本、群 2 に仮点 3 個、群 7 に傾き 45°・
    扁平率 1.5 のだ円の弧を足した合成の図面。s5-w0 は、Jw_cad 10.03.6 で d6 の群 5 に寸法図形を 4 つ（縦、30° の斜め、
    補助線の長さが違うもの、値が下側）書き足して保存したもの。s5-k5・s5-k5n30・s5-k5xn30 は群 5、s5-e7・s5-e7n30 は群 7、
    s5-t2・s5-t2pn30 は群 2 を、実寸固定で変えた見本（k5xn30 は文字サイズ変更あり、t2pn30 は点マーカサイズ変更ありの記録だが、
    チェックを写しで確かめられなかったので比べない）。"""

    def open(self, name='s5-w0'):
        return CadDocument.open(FIXTURES / f'{name}.jww')

    def test_jwcad_kept_the_synthetic_values(self):
        d6, w0 = CadDocument.open(FIXTURES / 'd6.jww'), self.open()
        key = lambda e: (e.entity_type, dict(e.attributes), dict(e.geometry))
        self.assertEqual([key(e) for e in w0.entities[:len(d6.entities)]], [key(e) for e in d6.entities])
        self.assertEqual(len(d6.entities), 89)
        self.assertEqual(sum(e.entity_type == 'DIMENSION' for e in w0.entities), 5)

    def test_samples_match_jwcad(self):
        for name, group, scale, options in (('s5-k5', 5, 100, {}), ('s5-k5n30', 5, 30, {}),
                                            ('s5-k5xn30', 5, 30, {'scale_text_size': True}),
                                            ('s5-e7', 7, 100, {}), ('s5-e7n30', 7, 30, {}), ('s5-t2', 2, 100, {})):
            with self.subTest(name=name):
                cad = self.open()
                cad.set_group_scale(group, scale, keep_real_size=True, **options)
                compare_with_sample(self, cad, self.open(name), group)

    def test_jwcad_did_not_move_temporary_points(self):
        w0 = self.open()
        for name in ('s5-e7', 's5-e7n30', 's5-t2', 's5-t2pn30'):
            with self.subTest(name=name):
                points = lambda doc: [dict(e.geometry) for e in doc.entities
                                      if e.entity_type == 'POINT' and e.geometry['is_temporary']]
                self.assertEqual(points(self.open(name)), points(w0))
                self.assertEqual(len(points(w0)), 5)

    def test_dimension_text_keeps_its_gap(self):
        # 値の文字と寸法線との間あき（直角な成分）は、0.2 も -3（値が下側）も、縮尺を変えても同じ。
        def gaps(doc):
            out = []
            for e in doc.entities:
                if e.entity_type == 'DIMENSION':
                    line, text = e.geometry['line'], e.geometry['text']
                    middle_x, middle_y = (line['start_x'] + line['end_x']) / 2, (line['start_y'] + line['end_y']) / 2
                    angle = math.radians(text['angle'])
                    out.append(-(text['start_x'] - middle_x) * math.sin(angle) + (text['start_y'] - middle_y) * math.cos(angle))
            return out
        expected = gaps(self.open())
        self.assertEqual([round(g, 9) for g in expected], [0.2, 0.2, 0.2, 0.2, -3.0])
        for name in ('s5-k5', 's5-k5n30', 's5-k5xn30'):
            with self.subTest(name=name):
                for ours, theirs in zip(gaps(self.open(name)), expected):
                    self.assertAlmostEqual(ours, theirs, delta=TOLERANCE_FOR_SAMPLES)

    def test_text_size_refuses_dimension_text_with_spacing(self):
        # 見本の値の文字の字間は 0 だけだったので、文字サイズ変更のときだけ、字間のある値の文字の寸法図形を拒否する。
        cad = self.open()
        index = [i for i, e in enumerate(cad.entities) if e.entity_type == 'DIMENSION'][0]
        geometry = cad.entities[index].geometry
        entities = list(cad.entities)
        entities[index] = replace(entities[index], geometry={**geometry, 'text': {**geometry['text'], 'spacing': 0.5}})
        cad.entities = tuple(entities)
        kept, header = cad.entities, json.dumps(cad.header, default=str)
        with self.assertRaises(ValueError) as caught:
            cad.set_group_scale(5, 30, keep_real_size=True, scale_text_size=True)
        self.assertIn('文字サイズ変更のときの、値の文字の字間が 0 でない寸法図形', str(caught.exception))
        self.assertIs(cad.entities, kept)
        self.assertEqual(json.dumps(cad.header, default=str), header)
        cad.set_group_scale(5, 30, keep_real_size=True)  # 文字サイズ変更なしなら、字間は変えないので受け付ける
        self.assertEqual(cad.get_group_scale(5), 30)

    def test_keeps_the_original_records(self):
        # 寸法図形は線と文字が入れ子なので、換算の前に取っておいた要素が変わらないことを確かめる。
        cad = self.open()
        before = [copy.deepcopy(dict(e.geometry)) for e in cad.entities]
        kept = cad.entities
        cad.set_group_scale(5, 30, keep_real_size=True, scale_text_size=True)
        self.assertEqual([dict(e.geometry) for e in kept], before)

    def test_matches_the_142_sample(self):
        # #142 の 142-s3 の見本（k142-w0 の群 5 を 1/100 にした k142-r5）とも、最後の桁まで同じ。
        cad = CadDocument.open(FIXTURES / 'k142-w0.jww')
        cad.set_group_scale(5, 100, keep_real_size=True)
        compare_with_sample(self, cad, CadDocument.open(FIXTURES / 'k142-r5.jww'), 5)


# 寸法図形の値の文字は、Jw_cad と最後の桁が違うことがある（151-s5 で、位置は最大 1e-13、角度は最大 4.5e-13 度）。
TOLERANCE_FOR_SAMPLES = 1e-12


def compare_with_sample(test, cad, sample, group):
    """変えた群の寸法図形の値の文字の浮動小数だけは最後の桁の差（TOLERANCE_FOR_SAMPLES）まで、ほかは最後の桁まで比べる。"""
    test.assertEqual(cad.get_group_scale(group), sample.get_group_scale(group))
    test.assertEqual(len(cad.entities), len(sample.entities))
    for o, t in zip(cad.entities, sample.entities):
        test.assertEqual((o.entity_type, dict(o.attributes)), (t.entity_type, dict(t.attributes)))
        if o.attributes['layer_group'] != group or o.entity_type != 'DIMENSION':
            test.assertEqual(dict(o.geometry), dict(t.geometry), msg=o.entity_type)
            continue
        ours, theirs = dict(o.geometry), dict(t.geometry)
        test.assertEqual(set(ours), set(theirs))
        for key in theirs:
            if key != 'text':
                test.assertEqual(ours[key], theirs[key], msg=key)
        test.assertEqual(set(ours['text']), set(theirs['text']))
        for key, value in theirs['text'].items():
            if isinstance(value, float):
                test.assertAlmostEqual(ours['text'][key], value, delta=TOLERANCE_FOR_SAMPLES, msg=key)
            else:
                test.assertEqual(ours['text'][key], value, msg=key)
    test.assertEqual([(d.number, [dict(e.geometry) for e in d.entities]) for d in cad.block_definitions],
                     [(d.number, [dict(e.geometry) for e in d.entities]) for d in sample.block_definitions])


if __name__ == '__main__':
    unittest.main()

