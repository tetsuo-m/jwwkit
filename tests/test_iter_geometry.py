"""#163: iter_geometry and ReadView.entity_reader give the same results as entity_geometry and
ReadView.entity, reuse one unpacking, and keep every result detached."""
import dataclasses
import json
import unittest
from pathlib import Path

from jwwkit import CadDocument
from jwwkit.line_document import Line
from jwwkit.geometry_view import entity_geometry, iter_geometry
from jwwkit.read_view import create_read_view, _definition_map, _follow, _integer, _item, _path, _unpack

HERE = Path(__file__).resolve().parent / "fixtures"
FILES = [HERE / "group_scale_real" / "v0.jww",            # nested blocks
         HERE / "group_scale_real" / "s5-w0.jww",         # dimensions, blocks, text
         HERE / "jwcad_saved" / "jwcad10036_save_v700.jww",
         HERE / "jwcad_saved" / "jwcad10036_save_v230.jww"]  # an old version


def spoil(value):
    """Change every list and dict inside a result in place."""
    if isinstance(value, dict):
        for key in list(value):
            spoil(value[key])
            value[key] = "spoiled"
        value["spoiled"] = True
    elif isinstance(value, list):
        for item in value:
            spoil(item)
        value.append("spoiled")


def child_paths(view):
    """Every child path the view's entity() accepts: dimension parts and block children, nested."""
    found = []

    def walk(index, path, record, definitions, depth):
        if record["type"] == "DIMENSION":
            for field in ("line", "text"):
                found.append((index, path + [field]))
        elif record["type"] == "BLOCK" and depth < 8 and record["def_number"] in definitions:
            for j, child in enumerate(definitions[record["def_number"]]["entities"]):
                found.append((index, path + ["definition", j]))
                walk(index, path + ["definition", j], child, definitions, depth + 1)

    definitions = {d["number"]: d for d in (json.loads(x) for x in view._definitions)}
    for i, blob in enumerate(view._records):
        walk(i, [], json.loads(blob), definitions, 0)
    return found


def old_entity(view, element_index, *, child_path=None):
    """ReadView.entity as it was before #163 (unpacking everything for each call)."""
    index = _integer(element_index, len(view._records), 'view element index')
    path = _path([] if child_path is None else child_path)
    root = _unpack(view._records[index]); persisted = _unpack(view._persisted[index]) if view._persisted[index] is not None else None
    record, trace = _follow(root, path, _definition_map(_unpack(x) for x in view._definitions)) if path else (root, [])
    if path and persisted is not None:
        try: persisted, _ = _follow(persisted, path, _definition_map(_unpack(x) for x in view._origin_definitions))
        except ValueError: persisted = None
    reference = dict(reference_schema=1, scope='view', view_id=view.view_id, element_index=index, child_path=path)
    return _item(record, persisted, reference, _unpack(view._header), root.get('base', {}).get('layer_group'), trace,
                 'same_source_path_not_identity' if path else 'source_record' if view._indices[index] is not None else 'new_record')


def views():
    for path in FILES:
        doc = CadDocument.open(path)
        yield path.name, create_read_view(doc)
    doc = CadDocument.open(FILES[0])  # an edited model: a new record and a changed one
    doc.add_line((0, 0), (10, 5))
    doc.move_entity(0, (1, 2))
    yield "edited", create_read_view(doc)
    doc = CadDocument.open(FILES[0])  # a new block placement (child paths with no persisted value), and a new definition
    blocks = [i for i, e in enumerate(doc.entities) if e.entity_type.upper() == "BLOCK"]
    doc.copy_entities(blocks[:1], (5, 5))
    definition = doc.add_block_definition("t163", [Line((0, 0), (2, 1))])
    doc.place_block(definition.number, (3, 3))
    yield "new blocks", create_read_view(doc)


class IterGeometryTests(unittest.TestCase):
    def test_same_as_entity_geometry(self):
        for name, view in views():
            for options in ({}, dict(units="paper"), dict(basis="persisted"), dict(text_mode="frame", fields=["bbox"])):
                with self.subTest(file=name, options=options):
                    expected = [entity_geometry(view, i, **options) for i in range(view.entity_count)]
                    got = list(iter_geometry(view, **options))
                    self.assertEqual(got, expected)
                    self.assertEqual([json.dumps(g) for g in got], [json.dumps(e) for e in expected])
                    picked = list(range(view.entity_count))[::-3]
                    self.assertEqual(list(iter_geometry(view, picked, **options)), [expected[i] for i in picked])
                    self.assertEqual(list(iter_geometry(view, [], **options)), [])
                    self.assertEqual(list(iter_geometry(view, tuple(picked), **options)), [expected[i] for i in picked])
                    self.assertEqual(list(iter_geometry(view, range(1, view.entity_count, 2), **options)),
                                     expected[1::2])
                    self.assertEqual(list(iter_geometry(view, [0, 0], **options)), [expected[0], expected[0]])

    def test_limits_are_per_root(self):
        # a reused context must not carry counts from one root to the next
        for name, view in views():
            for limits in (dict(max_segments=3), dict(max_children=2), dict(max_depth=1)):
                with self.subTest(file=name, limits=limits):
                    expected = [entity_geometry(view, i, limits=limits) for i in range(view.entity_count)]
                    self.assertEqual(list(iter_geometry(view, limits=limits)), expected)
                    if name == "v0.jww" and "max_segments" in limits:
                        kinds = {e["kind"] for e in expected}
                        self.assertGreater(len(kinds), 1, kinds)  # some roots hit the limit, some do not

    def test_undetermined_results_count_one_each(self):
        doc = CadDocument.open(FILES[0])
        doc.add_line((0, 0), (10, 5))
        view = create_read_view(doc)
        results = list(iter_geometry(view, basis="persisted"))
        self.assertEqual(len(results), view.entity_count)
        self.assertEqual(results[-1]["kind"], "undetermined")
        self.assertEqual(results[-1], entity_geometry(view, view.entity_count - 1, basis="persisted"))

    def test_arguments_are_checked_when_called(self):
        view = create_read_view(CadDocument.open(FILES[0]))
        for indexes in ([view.entity_count], [-1], [0, "1"], [True], 3, "0"):
            with self.subTest(indexes=indexes), self.assertRaises(ValueError):
                iter_geometry(view, indexes)
        with self.assertRaises(ValueError):
            iter_geometry(view, units="mm")
        with self.assertRaises(TypeError):
            iter_geometry(object())

    def test_results_are_detached(self):
        for name, view in views():
            with self.subTest(file=name):
                expected = [entity_geometry(view, i) for i in range(view.entity_count)]
                results = iter_geometry(view)
                for i, result in enumerate(results):
                    self.assertEqual(result, expected[i])
                    spoil(result)  # must not change the next results
                self.assertEqual(list(iter_geometry(view)), expected)


class EntityReaderTests(unittest.TestCase):
    def test_same_as_entity(self):
        for name, view in views():
            paths = child_paths(view)
            if name == "v0.jww":
                self.assertTrue(any(path.count("definition") >= 2 for _, path in paths))  # nested block children
            if name == "s5-w0.jww":
                self.assertTrue(any(path[-1] in ("line", "text") for _, path in paths))  # dimension parts
            if name == "new blocks":
                self.assertTrue(any(view._persisted[i] is None for i, _ in paths))  # children of new roots
            reader = view.entity_reader()
            with self.subTest(file=name):
                for i in range(view.entity_count):
                    self.assertEqual(reader.entity(i), old_entity(view, i))
                    self.assertEqual(view.entity(i), old_entity(view, i))
                for i, path in paths:
                    want = old_entity(view, i, child_path=path)
                    self.assertEqual(reader.entity(i, child_path=path), want, (i, path))
                    # the same key order too (json.dumps of the results is the same)
                    self.assertEqual(json.dumps(reader.entity(i, child_path=path)), json.dumps(want), (i, path))
                    self.assertEqual(view.entity(i, child_path=path), want, (i, path))

    def test_results_are_detached(self):
        for name, view in views():
            paths = child_paths(view) + [(i, []) for i in range(view.entity_count)]
            expected = [view.entity(i, child_path=path) for i, path in paths]
            reader = view.entity_reader()
            with self.subTest(file=name):
                for (i, path), want in zip(paths, expected):
                    item = reader.entity(i, child_path=path)
                    self.assertEqual(item, want)
                    spoil(item)
                for (i, path), want in zip(paths, expected):
                    self.assertEqual(reader.entity(i, child_path=path), want)

    def test_broken_origin_definitions_give_no_persisted_value(self):
        # before #163, entity() caught a failure to map the origin definitions and gave no persisted value
        view = create_read_view(CadDocument.open(FILES[0]))
        broken = dataclasses.replace(view, _origin_definitions=view._origin_definitions + view._origin_definitions[:1])
        paths = [(i, p) for i, p in child_paths(broken) if broken._persisted[i] is not None]
        self.assertTrue(paths)
        reader = broken.entity_reader()
        for i, path in paths[:20]:
            want = old_entity(broken, i, child_path=path)
            self.assertIsNone(want["storage"]["persisted_record"])
            self.assertEqual(reader.entity(i, child_path=path), want)
            self.assertEqual(broken.entity(i, child_path=path), want)

    def test_errors_are_the_same(self):
        view = create_read_view(CadDocument.open(FILES[0]))
        reader = view.entity_reader()
        for index, path in ((view.entity_count, None), (0, ["definition"]), (0, ["nothing", 1]), (0, "x")):
            with self.subTest(index=index, path=path):
                with self.assertRaises(ValueError) as a:
                    old_entity(view, index, child_path=path)
                with self.assertRaises(ValueError) as b:
                    reader.entity(index, child_path=path)
                self.assertEqual(str(a.exception), str(b.exception))


if __name__ == "__main__":
    unittest.main()
