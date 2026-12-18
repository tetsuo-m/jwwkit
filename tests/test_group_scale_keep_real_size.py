"""#142: set_group_scale(keep_real_size=True) は、Jw_cad の「実寸固定」と同じ決まりで紙面の値を換算する。

決まりは Jw_cad 10.03.6 の見本（1/50 から 1/100・1/30・1/20）で、最後の桁まで確かめたもの。
倍率は「元の分母 / 新しい分母」を先に計算して、そのまま掛ける。
"""
import json, tempfile, unittest
from dataclasses import replace
from pathlib import Path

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
        self.assertRefused(cad, 3, '角度のある文字 1 個')
        cad = self.open()
        index = [i for i, e in enumerate(cad.entities) if e.entity_type == 'ARC'][0]
        entities = list(cad.entities)
        entities[index] = replace(entities[index], geometry={**entities[index].geometry, 'flatness': 0.5})
        cad.entities = tuple(entities)
        self.assertRefused(cad, 1, 'だ円の弧 1 個')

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


if __name__ == '__main__':
    unittest.main()
