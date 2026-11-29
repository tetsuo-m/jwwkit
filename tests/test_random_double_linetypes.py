"""#68: Jw_cad's random lines (11-15) and double-length lines (16-19) on v700 lines, arcs and circles of the drawing.

The samples in tests/fixtures/sxf_linetypes were drawn by the owner in Jw_cad 10.03.6 (see its README).
"""
import copy
import hashlib
import shutil
import unittest
from pathlib import Path

from jwwkit import CadDocument
from jwwkit.model.editing import entity_record
from test_v600_schema700 import TempDirTestCase, fixture

FIXTURES = Path(__file__).resolve().parent / 'fixtures' / 'sxf_linetypes'
SHA256 = {
    'sxf_random.jww': '75a8844a8090eacb3cdf41b37fd221e804b1f3a656ec86fe3e07720f52943a56',
    'sxf_random_enko.jww': '2566d0feac2b6b56f0198d8d81c73e65a9ede0e302e158caa8015889bb628283',
    'sxf_zenbu2.jww': '75b1b0d6aebf9bb5c67c9b8f4683e513516560adfd654aab2a82264f35462a9b',
    'sxf_random_gun2_sou1.jww': 'a36c0bfcb522ba3b7851179a7cb68bb472d31ecdd88d489e687a2d4002fa2241',
    'sxf_random_enko_gun2_sou1.jww': 'a6f6759d1a2a282ea7a7f73f3b4c3074e8bf98369eaf3026f3db304c7974fa40',
}
EXTENDED = list(range(11, 20))
NOT_DEFINED = 'Linetype is not defined in this drawing'


def styles(doc):
    return [(e.entity_type, entity_record(e)['base']['pen_style']) for e in doc.entities]


class RandomDoubleLinetypeTests(TempDirTestCase):
    def test_fixtures_are_the_reviewed_samples(self):
        for name, digest in SHA256.items():
            self.assertEqual(hashlib.sha256((FIXTURES / name).read_bytes()).hexdigest(), digest, name)

    def test_the_samples_hold_11_to_19_on_lines_arcs_and_circles(self):
        self.assertEqual(styles(CadDocument.open(FIXTURES / 'sxf_random.jww')), [('LINE', n) for n in EXTENDED])
        enko = styles(CadDocument.open(FIXTURES / 'sxf_random_enko.jww'))
        for kind in ('ARC', 'CIRCLE'):
            self.assertEqual(sorted(n for k, n in enko if k == kind), EXTENDED)

    def test_edits_of_the_drawn_elements_are_accepted_and_saved(self):
        edits = dict(layer=lambda d, i: d.set_entity_attributes(i, layer=3),
                     color=lambda d, i: d.set_entity_attributes(i, color=5),
                     linetype=lambda d, i: d.set_entity_attributes(i, linetype=19 if entity_record(d.entities[i])['base']['pen_style'] != 19 else 11),
                     move=lambda d, i: d.move_entities([i], (10, 5)),
                     copy=lambda d, i: d.copy_entities([i], (10, 5)))
        for name in ('sxf_random.jww', 'sxf_random_enko.jww'):
            for edit, operation in edits.items():
                with self.subTest(sample=name, edit=edit):
                    doc = CadDocument.open(FIXTURES / name)
                    count = len(doc.entities)
                    for i in range(count):
                        operation(doc, i)
                    path = self.folder / f'{edit}_{name}'
                    doc.save(path)
                    before = [entity_record(e) for e in CadDocument.open(FIXTURES / name).entities]
                    after = [entity_record(e) for e in CadDocument.open(path).entities]
                    self.assertEqual(len(after), 2 * count if edit == 'copy' else count)
                    self.assertTrue(all(11 <= a['base']['pen_style'] <= 19 for a in after))
                    for a, b in zip(after, before):
                        if edit == 'layer':
                            self.assertEqual(a['base']['layer'], 3)
                        elif edit == 'color':
                            self.assertEqual(a['base']['pen_color'], 5)
                        elif edit == 'linetype':
                            self.assertNotEqual(a['base']['pen_style'], b['base']['pen_style'])
                        elif edit == 'move':
                            key = 'start_x' if a['type'] == 'LINE' else 'center_x'
                            self.assertAlmostEqual(a[key], b[key] + 10)
                        else:
                            self.assertEqual(a, b)   # copy: the originals stay

    def test_back_to_the_drawn_linetypes_gives_the_sample_bytes(self):
        for name in ('sxf_random.jww', 'sxf_random_enko.jww'):
            with self.subTest(sample=name):
                doc = CadDocument.open(FIXTURES / name)
                drawn = [s for _, s in styles(doc)]
                for i in range(len(doc.entities)):
                    doc.set_entity_attributes(i, linetype=1)
                doc.save(self.folder / f'solid_{name}')
                doc = CadDocument.open(self.folder / f'solid_{name}')
                self.assertEqual({s for _, s in styles(doc)}, {1})
                for i, s in enumerate(drawn):
                    doc.set_entity_attributes(i, linetype=s)
                doc.save(self.folder / f'back_{name}')
                self.assertEqual((self.folder / f'back_{name}').read_bytes(), (FIXTURES / name).read_bytes())

    def test_new_elements_store_the_number_jwcad_stores(self):
        doc = CadDocument.open(FIXTURES / 'sxf_zenbu2.jww')
        for n in EXTENDED:
            doc.add_line((0, n), (10, n), linetype=n)
            doc.add_circle((20, n), 1, linetype=n)
            doc.add_arc((30, n), 1, 0.0, 1.0, linetype=n)
        doc.save(self.folder / 'added.jww')
        added = styles(CadDocument.open(self.folder / 'added.jww'))[31:]
        drawn = styles(CadDocument.open(FIXTURES / 'sxf_random.jww')) + styles(CadDocument.open(FIXTURES / 'sxf_random_enko.jww'))
        self.assertEqual(sorted(added), sorted(drawn))

    def test_a_new_drawing_from_the_template_takes_them_too(self):
        from jwwkit.line_document import JwwDocument
        built = JwwDocument()
        for n in EXTENDED:
            built.add_line((0, n), (10, n), linetype=n)
        built.save(self.folder / 'template.jww')
        self.assertEqual(styles(CadDocument.open(self.folder / 'template.jww')), [('LINE', n) for n in EXTENDED])

    def test_a_search_may_name_them(self):
        doc = CadDocument.open(FIXTURES / 'sxf_random_enko.jww')
        for n in EXTENDED:
            found = doc.find_entities(linetype=n)
            self.assertEqual(sorted(doc.entities[i].entity_type for i in found), ['ARC', 'CIRCLE'])
        # Reading only: any drawing, any version may be searched; the query condition too.
        self.assertEqual(tuple(CadDocument.open(fixture(600)).find_entities(linetype=18)), ())
        from jwwkit.model.query import find
        self.assertEqual(sorted(find(doc, linetype=[11, 19])), sorted(doc.find_entities(linetype=11) + doc.find_entities(linetype=19)))
        for value in (10, 20):
            with self.assertRaisesRegex(ValueError, NOT_DEFINED + f': {value}'):
                doc.find_entities(linetype=value)

    def test_outside_the_range_they_stay_refused(self):
        from jwwkit.line_document import Line
        doc = CadDocument.open(FIXTURES / 'sxf_random.jww')
        cases = dict(
            block=lambda d: d.add_block_definition('記号A', [Line((0, 0), (10, 0), linetype=11)]),
            into_block=lambda d: d.replace_entities_with_block([0], '置換A', base_point=(0, 0)),
            solid=lambda d: d.add_solid([(0, 0), (1, 0), (1, 1), (0, 1)], linetype=11),
            zero=lambda d: d.set_entity_attributes(0, linetype=0),
            ten=lambda d: d.set_entity_attributes(0, linetype=10),
            ten_added=lambda d: d.add_line((0, 0), (1, 0), linetype=10),
            ten_circle=lambda d: d.add_circle((0, 0), 1, linetype=10),
            twenty=lambda d: d.set_entity_attributes(0, linetype=20),
        )
        for name, operation in cases.items():
            with self.subTest(case=name):
                doc = CadDocument.open(FIXTURES / 'sxf_random.jww')
                before = [entity_record(e) for e in doc.entities]
                with self.assertRaisesRegex(ValueError, NOT_DEFINED):
                    operation(doc)
                self.assertEqual([entity_record(e) for e in doc.entities], before)
        # Unnamed rows of the drawing's SXF linetype table stay refused; named ones are accepted as before.
        doc = CadDocument.open(FIXTURES / 'sxf_zenbu2.jww')
        doc.set_entity_attributes(0, linetype=46)
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 47'):
            doc.set_entity_attributes(0, linetype=47)

    def test_dimensions_and_v600_stay_refused(self):
        dims = Path(__file__).resolve().parent / 'fixtures' / 'jwcad_dimensions' / 'd1.jww'
        doc = CadDocument.open(dims)
        index = next(i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION')
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 11'):
            doc.set_entity_attributes(index, linetype=11)
        v600 = CadDocument.open(fixture(600))
        line = next(i for i, e in enumerate(v600.entities) if e.entity_type == 'LINE')
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 11'):
            v600.set_entity_attributes(line, linetype=11)
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 18'):
            v600.add_line((0, 0), (1, 0), linetype=18)

    def test_the_save_checks_the_same_way(self):
        """A stored record changed beside the edit API: 11-19 are kept out of the save only where they are accepted."""
        from dataclasses import replace
        from jwwkit.model.common_entities import model_entity
        v600 = CadDocument.open(fixture(600))
        line = next(i for i, e in enumerate(v600.entities) if e.entity_type == 'LINE')
        record = entity_record(v600.entities[line]); record['base']['pen_style'] = 11
        updated = model_entity(record)
        entities = list(v600.entities)
        entities[line] = replace(entities[line], attributes=updated.attributes, geometry=updated.geometry)
        v600.entities = tuple(entities)
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 11'):
            v600.save(self.folder / 'v600.jww')
        self.assertFalse((self.folder / 'v600.jww').exists())

    def test_a_reused_block_definition_keeps_its_children_checked(self):
        """Making a block that reuses a same-name definition: its children are checked as children of a block."""
        from dataclasses import replace
        doc = CadDocument.open(FIXTURES / 'sxf_random.jww')
        doc.add_line((0, 0), (10, 0), linetype=2)
        doc.replace_entities_with_block([len(doc.entities) - 1], '記号A', base_point=(0, 0))
        definition = next(d for d in doc.block_definitions if d.name_info.display_name == '記号A')
        child = definition.entities[0]
        changed = replace(child, attributes=dict(child.attributes, pen_style=11))   # as if read from a drawing
        doc.block_definitions = tuple(replace(d, entities=(changed,)) if d.number == definition.number else d
                                      for d in doc.block_definitions)
        doc.add_line((0, 0), (10, 0), linetype=11)
        before = [entity_record(e) for e in doc.entities]
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 11'):
            doc.replace_entities_with_block([len(doc.entities) - 1], '記号A', base_point=(0, 0))
        self.assertEqual([entity_record(e) for e in doc.entities], before)

    def test_template_drawings_take_them_only_where_they_are_accepted(self):
        from jwwkit.line_document import JwwDocument, Line, Text
        from jwwkit.model.point import Point
        built = JwwDocument()
        built.add_circle((0, 0), 1, linetype=12)
        built.add_arc((0, 0), 1, 0.0, 1.0, linetype=18)
        built.save(self.folder / 'template_arcs.jww')
        self.assertEqual(styles(CadDocument.open(self.folder / 'template_arcs.jww')), [('CIRCLE', 12), ('ARC', 18)])
        cases = dict(
            block=lambda d: d.add_block_definition('記号B', [Line((0, 0), (10, 0), linetype=11)]),
            dimension=lambda d: d.add_dimension(Line((0, 10), (4, 10), linetype=11, flag=8192),
                                                Text((1, 11), (2, 11), '400', text_type=3, flag=16400),
                                                aux_lines=[Line((0, 0), (0, 0)) for _ in range(2)],
                                                aux_points=[Point((0, 0)) for _ in range(4)]),
            solid=lambda d: d.add_solid([(0, 0), (1, 0), (1, 1), (0, 1)], linetype=11),
            ten=lambda d: d.add_line((0, 0), (1, 0), linetype=10),
        )
        for name, operation in cases.items():
            with self.subTest(case=name):
                with self.assertRaisesRegex(ValueError, NOT_DEFINED):
                    operation(JwwDocument())
        # Copying a drawing into the template writes the template's header: the definitions would not be kept.
        source = JwwDocument()
        source.add_line((0, 0), (10, 0), linetype=11)
        source.save(self.folder / 'source.jww')
        for name, operation in (('open', lambda: JwwDocument.open(self.folder / 'source.jww')),
                                ('from_cad_document', lambda: JwwDocument.from_cad_document(CadDocument.open(self.folder / 'source.jww')))):
            with self.subTest(copy=name):
                with self.assertRaisesRegex(ValueError, 'Random/double-length'):
                    operation()

    def test_other_kinds_and_places_stay_refused(self):
        doc = CadDocument.open(FIXTURES / 'sxf_random.jww')
        doc.add_text((0, 0), content='A', size_x=3, size_y=3)
        doc.add_point((0, 0))
        for kind in ('TEXT', 'POINT'):
            index = next(i for i, e in enumerate(doc.entities) if e.entity_type == kind)
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError, '線種変更は未対応'):
                    doc.set_entity_attributes(index, linetype=11)
        dims = Path(__file__).resolve().parent / 'fixtures' / 'jwcad_dimensions' / 'd1.jww'
        doc = CadDocument.open(dims)
        v600 = CadDocument.open(fixture(600))
        for name, operation in (('circle', lambda d: d.add_circle((0, 0), 1, linetype=11)),
                                ('arc', lambda d: d.add_arc((0, 0), 1, 0.0, 1.0, linetype=19))):
            with self.subTest(v600=name):
                with self.assertRaisesRegex(ValueError, NOT_DEFINED):
                    operation(v600)
        # A dimension part changed beside the edit API is refused at the save (v700).
        from dataclasses import replace
        from jwwkit.model.common_entities import model_entity
        index = next(i for i, e in enumerate(doc.entities) if e.entity_type == 'DIMENSION')
        record = entity_record(doc.entities[index]); record['line']['base']['pen_style'] = 11
        updated = model_entity(record)
        entities = list(doc.entities)
        entities[index] = replace(entities[index], attributes=updated.attributes, geometry=updated.geometry)
        doc.entities = tuple(entities)
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 11'):
            doc.save(self.folder / 'dimension_part.jww')

    def test_group_import_takes_them_under_the_settings_policy(self):
        """import_group treats 11-19 as any other linetype: the header settings follow settings_policy (#68)."""
        from jwwkit.edit_result import write_edit_plan, execute_plan_result
        from jwwkit.model.group_import import global_settings_bytes
        for name in ('sxf_random.jww', 'sxf_random_enko.jww'):
            shutil.copyfile(FIXTURES / name, self.folder / ('source_' + name))
            source = CadDocument.open(self.folder / ('source_' + name))
            group = source.entities[0].attributes['layer_group']
            drawn = [entity_record(e) for e in source.entities if e.attributes['layer_group'] == group]
            self.assertTrue(all(11 <= r['base']['pen_style'] <= 19 for r in drawn))

            def imported(doc, count):
                return [(r['type'], r['base']['pen_style']) for r in map(entity_record, doc.entities[count:])]
            expected = [(r['type'], r['base']['pen_style']) for r in drawn]
            # strict: between copies of the same drawing (the same header settings), they are imported as they are.
            with self.subTest(name=name, policy='strict'):
                shutil.copyfile(FIXTURES / name, self.folder / ('copy_' + name))
                destination = CadDocument.open(self.folder / ('copy_' + name))
                count = len(destination.entities)
                destination.import_group(self.folder / ('source_' + name), group, group)
                self.assertEqual(imported(destination, count), expected)
                destination.save(self.folder / ('strict_' + name))
                self.assertEqual(imported(CadDocument.open(self.folder / ('strict_' + name)), count), expected)
            # strict: to a drawing whose settings differ, refused for the settings, as before.
            with self.subTest(name=name, policy='strict, other drawing'):
                other = CadDocument.open(FIXTURES / 'sxf_zenbu2.jww')
                before = [entity_record(e) for e in other.entities]
                with self.assertRaisesRegex(ValueError, 'Unparsed drawing-wide settings differ'):
                    other.import_group(self.folder / ('source_' + name), group, group)
                self.assertEqual([entity_record(e) for e in other.entities], before)
            # destination: imported, the destination's settings kept byte for byte, and the warning given.
            with self.subTest(name=name, policy='destination'):
                target = self.folder / ('target_' + name)
                shutil.copyfile(FIXTURES / 'sxf_zenbu2.jww', target)
                destination = CadDocument.open(target)
                count = len(destination.entities)
                settings = global_settings_bytes(destination)
                output, plan = self.folder / ('destination_' + name), self.folder / ('plan_' + name + '.json')
                action = dict(op='import_group', kwargs=dict(path=str(self.folder / ('source_' + name)), source_group=group,
                                                             target_group=group, settings_policy='destination'))
                planned = write_edit_plan(destination, [], [action], output, plan)
                self.assertEqual(planned['status'], 'planned', planned.get('rejections'))
                done = execute_plan_result(plan, approved_sha256=planned['plan']['sha256'])
                self.assertIn('DESTINATION_RENDERING_SETTINGS', [w['code'] for w in done['warnings']])
                again = CadDocument.open(output)
                self.assertEqual(imported(again, count), expected)
                self.assertEqual(global_settings_bytes(again), settings)

    def test_strict_import_refuses_a_drawing_whose_random_double_definitions_alone_differ(self):
        """The reason import_group takes 11-19: strict already refuses headers whose definitions differ (#68)."""
        import ezjww
        source = self.folder / 'source.jww'
        shutil.copyfile(FIXTURES / 'sxf_random.jww', source)
        group = CadDocument.open(source).entities[0].attributes['layer_group']
        data = (FIXTURES / 'sxf_random.jww').read_bytes()
        drawn = ezjww.read_header(str(FIXTURES / 'sxf_random.jww'))['line_types']
        # The first, a middle and the last byte of the random/double-length line definitions of this sample.
        for offset in (4472, 4544, 4635):
            with self.subTest(offset=offset):
                changed = bytearray(data); changed[offset] ^= 1
                target = self.folder / f'definitions_{offset}.jww'
                target.write_bytes(bytes(changed))
                read = ezjww.read_header(str(target))['line_types']
                self.assertTrue(any(read[k] != drawn[k] for k in ('random', 'double_length')))
                self.assertEqual(read['standard'], drawn['standard'])
                destination = CadDocument.open(target)
                before = [entity_record(e) for e in destination.entities]
                with self.assertRaisesRegex(ValueError, 'Unparsed drawing-wide settings differ'):
                    destination.import_group(source, group, group)
                self.assertEqual([entity_record(e) for e in destination.entities], before)
                self.assertEqual(target.read_bytes(), bytes(changed))

    def test_import_refuses_them_in_a_definition_it_would_create(self):
        """A block definition import_group creates in the destination is checked as a block: 11-19 refused there."""
        from unittest import mock
        import jwwkit.model.preflight as preflight
        source = self.folder / 'block_source.jww'
        # Build, with jwwkit, a source whose definition has a child of linetype 11 (no public sample has one): the
        # check is widened only while the source is built. Its bytes are not compared with a drawing from Jw_cad.
        def widened(document, kind, *, version=None, nested=False):
            return kind in preflight.EXTENDED_KINDS
        with mock.patch.object(preflight, 'extended_linetypes', widened):
            built = CadDocument.open(FIXTURES / 'sxf_random.jww')
            built.replace_entities_with_block([0], 'KIGOU', base_point=(0, 0))
            built.save(source)
        reopened = CadDocument.open(source)
        children = [entity_record(c)['base']['pen_style'] for d in reopened.block_definitions
                    if d.name_info.display_name == 'KIGOU' for c in d.entities]
        self.assertEqual(children, [11])
        group = reopened.entities[0].attributes['layer_group']
        target = self.folder / 'block_destination.jww'
        shutil.copyfile(FIXTURES / 'sxf_random.jww', target)
        destination = CadDocument.open(target)
        before = ([entity_record(e) for e in destination.entities], len(destination.block_definitions))
        with self.assertRaisesRegex(ValueError, NOT_DEFINED + ': 11'):
            destination.import_group(source, group, group)
        self.assertEqual(([entity_record(e) for e in destination.entities], len(destination.block_definitions)), before)

    def test_a_hatch_takes_them(self):
        from jwwkit.line_document import JwwDocument
        built = JwwDocument()
        lines = built.add_rectangle_hatch((0, 0, 100, 50), linetype=11)
        self.assertGreater(len(lines), 1)
        built.save(self.folder / 'hatch.jww')
        again = styles(CadDocument.open(self.folder / 'hatch.jww'))
        self.assertEqual(again, [('LINE', 11)] * len(lines))

    def test_the_drawing_comparison_takes_them_in_the_same_range(self):
        """#80: compare_drawings takes 11-19 where #68 accepts them (before #80 they were reported unsupported)."""
        from dataclasses import replace
        from unittest import mock
        from jwwkit.drawing_comparison import compare_drawings, _rows, _scope
        from jwwkit.model.common_entities import model_entity
        import jwwkit.model.preflight as preflight
        for name in ('sxf_random.jww', 'sxf_random_enko.jww'):
            with self.subTest(name=name):
                result = compare_drawings(FIXTURES / name, FIXTURES / name)
                self.assertTrue(result['complete'])
                self.assertEqual(result['summary']['unchanged'], len(CadDocument.open(FIXTURES / name).entities))

        def unsupported(doc):
            return [(r['type'], r['reason']) for r in _rows(doc, _scope(None), 'real', (0, 0, 0)) if r['status'] != 'supported']

        def with_record(doc, index, change):
            record = entity_record(doc.entities[index]); change(record)
            updated = model_entity(record)
            entities = list(doc.entities)
            entities[index] = replace(entities[index], attributes=updated.attributes, geometry=updated.geometry)
            doc.entities = tuple(entities)
            return doc
        # Out of the range, as before: v600, a dimension part, a block child.
        v600 = CadDocument.open(fixture(600))
        line = next(i for i, e in enumerate(v600.entities) if e.entity_type == 'LINE')
        v600 = with_record(v600, line, lambda r: r['base'].__setitem__('pen_style', 11))
        self.assertIn(('LINE', 'Unverified standard line style number'), unsupported(v600))
        dims = CadDocument.open(Path(__file__).resolve().parent / 'fixtures' / 'jwcad_dimensions' / 'd1.jww')
        index = next(i for i, e in enumerate(dims.entities) if e.entity_type == 'DIMENSION')
        dims = with_record(dims, index, lambda r: r['line']['base'].__setitem__('pen_style', 11))
        self.assertEqual(unsupported(dims)[0][0], 'DIMENSION')
        self.assertIn('Unverified standard line style number', unsupported(dims)[0][1])

        def widened(document, kind, *, version=None, nested=False):
            return kind in preflight.EXTENDED_KINDS
        with mock.patch.object(preflight, 'extended_linetypes', widened):
            built = CadDocument.open(FIXTURES / 'sxf_random.jww')
            built.replace_entities_with_block([0], 'KIGOU', base_point=(0, 0))
            built.save(self.folder / 'block.jww')
        block = CadDocument.open(self.folder / 'block.jww')
        self.assertEqual([t for t, _ in unsupported(block)], ['BLOCK'])
        self.assertIn('Unverified standard line style number', unsupported(block)[0][1])
        # A solid with 11-19 (not in the range): unsupported.
        solid = CadDocument.open(FIXTURES / 'sxf_random.jww')
        solid.add_solid([(0, 0), (1, 0), (1, 1), (0, 1)])
        solid = with_record(solid, len(solid.entities) - 1, lambda r: r['base'].__setitem__('pen_style', 11))
        self.assertEqual(unsupported(solid), [('SOLID', 'Unverified standard line style number')])

    def test_the_jwcad_samples_moved_only_group_and_layer(self):
        """The two samples Jw_cad moved (to group 2, layer 1, see the README): what Jw_cad changed."""
        import ezjww
        from test_jwcad_dimensions import tops

        def flat(value, path=''):
            if isinstance(value, dict):
                for k, v in value.items():
                    yield from flat(v, f'{path}.{k}')
            elif isinstance(value, list):
                for n, v in enumerate(value):
                    yield from flat(v, f'{path}[{n}]')
            else:
                yield path, value
        for name in ('sxf_random', 'sxf_random_enko'):
            with self.subTest(name=name):
                before, after = FIXTURES / f'{name}.jww', FIXTURES / f'{name}_gun2_sou1.jww'
                a, b = dict(flat(ezjww.read_header(str(before)))), dict(flat(ezjww.read_header(str(after))))
                self.assertEqual({k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}, {
                    '.write_layer_group', '.layer_groups[0].write_layer', '.layer_groups[2].write_layer',
                    '.layer_groups[0].state', '.layer_groups[2].state',
                    '.layer_groups[0].layers[0].state', '.layer_groups[0].layers[1].state',
                    '.layer_groups[2].layers[0].state', '.layer_groups[2].layers[1].state'})
                self.assertEqual((b['.write_layer_group'], b['.layer_groups[2].write_layer']), (2, 1))
                _, old = tops(before.read_bytes()); _, new = tops(after.read_bytes())
                self.assertEqual(len(old), len(new))
                for (_, x), (_, y) in zip(old, new):
                    self.assertEqual((y['base']['layer_group'], y['base']['layer']), (2, 1))
                    expected = copy.deepcopy(x)
                    expected['base'].update(layer_group=2, layer=1)
                    if x['type'] != 'TEXT':
                        expected['base']['flag'] |= 2
                    self.assertEqual(y, expected)

    def test_the_layer_tidy_moves_them_like_jwcad(self):
        """#80: tidying the drawing after the sample Jw_cad moved (group 2, layer 1) gives Jw_cad's bytes except
        the header (jwwkit does not touch it), Jw_cad's flag 2 and the group/layer of the six setting texts."""
        import struct
        from jwwkit import layer_tidy
        from jwwkit.safe_edit import execute_plan
        from test_jwcad_dimensions import tops
        for name in ('sxf_random', 'sxf_random_enko'):
            with self.subTest(name=name):
                sample = FIXTURES / f'{name}_gun2_sou1.jww'
                target = self.folder / f'target_{name}.jww'
                shutil.copyfile(FIXTURES / f'{name}.jww', target)
                out, plan = self.folder / f'tidied_{name}.jww', self.folder / f'plan_{name}.json'
                receipt = layer_tidy.write_plan(sample, target, out, plan)
                self.assertEqual(receipt['review']['left_alone'], [])
                execute_plan(receipt['plan']['path'], approved_sha256=receipt['plan']['sha256'])
                got, src, want = out.read_bytes(), target.read_bytes(), sample.read_bytes()
                self.assertEqual(len(got), len(want))
                rec, records = tops(got)
                end = rec['header_end']
                self.assertEqual(got[:end], src[:end])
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
                        self.assertEqual((r['base']['layer_group'], r['base']['layer']), (2, 1))
                        flag, = struct.unpack_from('<H', got, offset + 13)
                        self.assertEqual(struct.unpack_from('<H', want, offset + 13)[0], flag | 2)


if __name__ == '__main__':
    unittest.main()
