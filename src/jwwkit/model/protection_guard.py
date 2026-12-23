"""Entity edits and the protection marks of groups and layers (#146, stage 1).

Jw_cad's protection marks: "/" (1) stops editing the contents, "x" (2) also fixes the display state.
An entity edit that would change, remove or add an entity on a protected group or layer is refused
unless the call passes allow_protected=True. The marks themselves never change.

The check compares the entities on protected groups/layers before and after the edit, so every
method is covered the same way (moving an entity onto a protected layer adds one there, deleting one
removes one). On refusal the document is put back exactly as it was before the call.
"""
import copy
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
    """(place, saved form) of the entities on protected groups/layers.

    A dimension is judged by its own (outer) group and layer, the ones its attributes hold; the group and layer
    of its inner parts are not looked at (Jw_cad's own rule for them is not known yet)."""
    from jwwkit.writer.preserved import entity_record
    found = []
    for entity in entities:
        where = mark(entity.attributes['layer_group'], entity.attributes['layer'])
        if where:
            # The saved form tells 0.0 from -0.0 and 1 from 1.0, which == on the model would not.
            found.append((where, repr(entity_record(entity))))
    return found


def refusal(before, after):
    """Name a protected group/layer whose entities differ, or None when nothing protected changed."""
    if before == after:
        return None
    from collections import Counter
    left = Counter(before)
    left.subtract(after)
    added = [item for item in after if left[item] < 0]
    gone = [item for item in before if left[item] > 0]
    if added or gone:
        return (added or gone)[0][0]
    return before[0][0]  # the same entities in another order


def message(where):
    name, value = where
    return (f'{name} is protected with {MARKS[value]}: the edit would change its entities. '
            'Pass allow_protected=True to edit entities on protected groups/layers (the marks stay).')


# The fields an edit may change. The source snapshot (_source_*, _readonly_state) is never changed by an edit
# and can be very large, so it is not copied (#146: copying it made each call take seconds on a big drawing).
EDITED_FIELDS = ('entities', 'block_definitions', 'header', '_group_scale_edits', '_state_edits', '_protect_edits', '_write_moves',
                 '_name_edits', '_new_block_records', '_image_edits', '_imported_group')


SNAPSHOT_TYPES = (tuple, dict, list, bool, int, float, str, type(None))


def _snapshot(document):
    """Keep each edited field and a copy of its contents (dicts and lists are copied, the rest is immutable)."""
    state = {}
    for name in EDITED_FIELDS:
        value = getattr(document, name)
        if not isinstance(value, SNAPSHOT_TYPES):
            raise TypeError(f'Cannot keep the field {name} of type {type(value).__name__} to put it back')
        state[name] = (value, copy.deepcopy(value) if isinstance(value, (dict, list)) else value)
    return state


def _restore(document, state):
    """Put every field back, keeping the same dict/list objects (filled again with the kept contents)."""
    for name, (original, kept) in state.items():
        if isinstance(original, dict):
            original.clear()
            original.update(kept)
        elif isinstance(original, list):
            original[:] = kept
        setattr(document, name, original)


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
        protection_of(self.header)  # an unknown protection value is refused, also with allow_protected=True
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
            check_change(mark, state['entities'][0], self.entities)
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
