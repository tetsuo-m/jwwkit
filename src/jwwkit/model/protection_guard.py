"""Entity edits and the protection marks of groups and layers (#146, stage 1).

Jw_cad's protection marks: "/" (1) stops editing the contents, "x" (2) also fixes the display state.
An entity edit that would change, remove or add an entity on a protected group or layer is refused
unless the call passes allow_protected=True. The marks themselves never change.

The check compares the entities on protected groups/layers before and after the edit, so every
method is covered the same way (moving an entity onto a protected layer adds one there, deleting one
removes one). On refusal the document is put back exactly as it was before the call.
"""
import copy
import dataclasses
import functools
import inspect

MARKS = {1: '"/" (1)', 2: '"x" (2)'}


def allow_value(value):
    if type(value) is not bool:
        raise TypeError('allow_protected must be True or False')
    return value


def protection_of(header):
    """Return a function giving the protection of (group, layer), or None when it is free to edit.

    The marks are read once here, so the function keeps the marks of the moment it was made."""
    table = {}
    for group, record in enumerate(header['layer_groups']):
        for layer, item in enumerate(record['layers']):
            if record['protect'] not in (0, 1, 2) or item['protect'] not in (0, 1, 2):
                raise ValueError('Unknown protection value on the group/layer')
            if record['protect']:
                table[group, layer] = (f'Group {group:X}', record['protect'])
            elif item['protect']:
                table[group, layer] = (f'Layer {group:X}-{layer:X}', item['protect'])
    return lambda group, layer: table.get((group, layer))


def any_protection(header):
    return any(g['protect'] or any(l['protect'] for l in g['layers']) for g in header['layer_groups'])


def protected_entities(entities, mark):
    return [(mark(e.attributes['layer_group'], e.attributes['layer']), e) for e in entities
            if mark(e.attributes['layer_group'], e.attributes['layer'])]


def refusal(before, after):
    """Name the first protected group/layer whose entities differ, or None when nothing protected changed."""
    for (where_b, eb), (where_a, ea) in zip(before, after):
        if (where_b, eb) != (where_a, ea):
            return where_b
    if len(before) != len(after):
        return (before[len(after)] if len(before) > len(after) else after[len(before)])[0]
    return None


def message(where):
    name, value = where
    return (f'{name} is protected with {MARKS[value]}: the edit would change its entities. '
            'Pass allow_protected=True to edit entities on protected groups/layers (the marks stay).')


# The fields an edit may change. The source snapshot (_source_*, _readonly_state) is never changed by an edit
# and can be very large, so it is not copied (#146: copying it made each call take seconds on a big drawing).
EDITED_FIELDS = ('entities', 'block_definitions', 'header', '_group_scale_edits', '_state_edits', '_write_moves',
                 '_name_edits', '_new_block_records', '_image_edits', '_imported_group')


def _snapshot(document):
    state = {}
    for name in EDITED_FIELDS:
        value = getattr(document, name)
        state[name] = copy.deepcopy(value) if isinstance(value, (dict, list)) else value
    return state


def _restore(document, state):
    for name, value in state.items():
        setattr(document, name, value)


def check_change(mark, before_entities, after_entities):
    """Raise when after_entities differ from before_entities on a protected group/layer (mark: protection_of before)."""
    # Only the part between the unchanged ends can differ (the entities are frozen, so an unchanged one is the
    # same object): compare that part, so a small edit of a big drawing stays quick.
    start, limit = 0, min(len(before_entities), len(after_entities))
    while start < limit and before_entities[start] is after_entities[start]:
        start += 1
    end = 0
    while end < limit - start and before_entities[-1 - end] is after_entities[-1 - end]:
        end += 1
    before_part = before_entities[start:len(before_entities) - end]
    after_part = after_entities[start:len(after_entities) - end]
    where = refusal(protected_entities(before_part, mark), protected_entities(after_part, mark))
    if where is not None:
        raise ValueError(message(where))


def guarded(method):
    """Add allow_protected=False to an entity-editing method of CadDocument and refuse protected edits."""
    @functools.wraps(method)
    def wrapper(self, *args, allow_protected=False, **kwargs):
        allow_protected = allow_value(allow_protected)
        if allow_protected or getattr(self, '_protection_checking', False):
            # An outer guarded call checks (or allowed) the whole edit.
            if not allow_protected:
                return method(self, *args, **kwargs)
            previous = getattr(self, '_protection_checking', False)
            object.__setattr__(self, '_protection_checking', True)
            try:
                return method(self, *args, **kwargs)
            finally:
                object.__setattr__(self, '_protection_checking', previous)
        if not any_protection(self.header):
            return method(self, *args, **kwargs)
        mark = protection_of(self.header)
        state = _snapshot(self)
        object.__setattr__(self, '_protection_checking', True)
        try:
            result = method(self, *args, **kwargs)
            check_change(mark, state['entities'], self.entities)
        except BaseException:
            _restore(self, state)
            raise
        finally:
            object.__setattr__(self, '_protection_checking', False)
        return result
    signature = inspect.signature(method)
    parameters = list(signature.parameters.values())
    at = next((i for i, p in enumerate(parameters) if p.kind is p.VAR_KEYWORD), len(parameters))
    parameters.insert(at, inspect.Parameter('allow_protected', inspect.Parameter.KEYWORD_ONLY, default=False))
    wrapper.__signature__ = signature.replace(parameters=parameters)
    return wrapper
