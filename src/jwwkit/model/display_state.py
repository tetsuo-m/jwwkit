"""Observed header display states; writing selections are read-only here."""
import copy
from jwwkit.writer.header import group_index

NAMES={0:'hidden',1:'display_only',2:'editable',3:'writing'}

def state_value(value):
    if type(value) is str:
        reverse={name:raw for raw,name in NAMES.items()}
        if value not in reverse:raise ValueError('Unknown display state name')
        return reverse[value]
    if type(value) is not int or value not in NAMES:
        raise ValueError('Display state must be hidden/display_only/editable/writing or integer 0..3')
    return value

def describe(raw):
    raw=state_value(raw)
    return dict(raw_value=raw,state=NAMES[raw],visible=raw!=0,editable=raw in (2,3),selected_for_writing=raw==3)

def get_state(document,layer_group,layer=None):
    g=group_index(layer_group);group=document.header['layer_groups'][g]
    if layer is None:return describe(group['state'])
    l=group_index(layer);result=describe(group['layers'][l]['state'])
    parent=describe(group['state'])
    result.update(effective_visible=parent['visible'] and result['visible'],
        effective_editable=parent['editable'] and result['editable'])
    return result

def _stage(document):
    """A copy whose header and edit records can change without touching the document (#121)."""
    staged=copy.copy(document);staged.header=copy.deepcopy(document.header)
    staged._state_edits=dict(document._state_edits)
    staged._protect_edits=dict(document._protect_edits)
    return staged

def _commit(document,staged):
    """Check the staged document the way save does, once, then keep its header and edit records."""
    from jwwkit.writer.preserved import _document_bytes
    _document_bytes(staged)
    document.header=staged.header;document._state_edits=staged._state_edits
    document._write_moves=staged._write_moves;document._protect_edits=staged._protect_edits

# Protection values seen in Jw_cad samples (#138): 1 is "/" (the state can still be changed on the screen),
# 2 is "x" (Jw_cad changes the state only after the mark is taken off). Taking a mark off, changing the state
# and putting the mark back changed only the state field in every sample.
PROTECT_VALUES=(0,1,2)

def allow_value(value):
    if type(value) is not bool:raise TypeError('allow_protected must be True or False')
    return value

def _check_protection(group,record,layer,allow_protected):
    """Refuse a display change the protection marks forbid (#138); the marks themselves never change."""
    for item in (group,) if layer is None else (group,record):
        if item['protect'] not in PROTECT_VALUES:
            raise ValueError(f"Unknown protection value {item['protect']} on the group/layer")
    if allow_protected:return
    if layer is not None and group['protect']:
        raise ValueError('Layer of a protected group (1 or 2): pass allow_protected=True to change its display state')
    if record['protect']==2:
        raise ValueError('Group/layer protected with "x" (2): pass allow_protected=True to change its display state')

def _apply_state(staged,g,l,value,allow_protected=False):
    """One display-state change on the staged copy, with the checks of set_state; False if nothing changes."""
    group=staged.header['layer_groups'][g]
    record=group if l is None else group['layers'][l]
    old=state_value(record['state'])
    if old==value:return False
    if old==3 or value==3:
        raise ValueError('Writing-group/layer selection cannot be changed by display-state API')
    _check_protection(group,record,l,allow_protected)
    staged._state_edits[g,l]=value
    record['state']=value
    return True

def set_state(document,layer_group,state,layer=None,allow_protected=False):
    g=group_index(layer_group);l=None if layer is None else group_index(layer)
    value=state_value(state);allow_protected=allow_value(allow_protected)
    staged=_stage(document)
    if _apply_state(staged,g,l,value,allow_protected):_commit(document,staged)

# Plan actions that apply_in_order takes (#121), with the keywords of the CadDocument methods.
ACTIONS={'set_group_state':('layer_group','state'),'set_layer_state':('layer_group','layer','state'),
         'set_write_target':('layer_group','layer')}
OPTIONAL={'set_group_state':('allow_protected',),'set_layer_state':('allow_protected',),'set_write_target':()}

def batchable(op,kwargs):
    """Whether a plan action is one apply_in_order takes: one of ACTIONS with its keywords (#121, #138)."""
    return op in ACTIONS and set(ACTIONS[op])<=set(kwargs)<=set(ACTIONS[op])|set(OPTIONAL[op])

def _change(op,kwargs):
    """Normalise one action the way its CadDocument method does, before anything is staged."""
    if op=='set_write_target':return op,(group_index(kwargs['layer_group']),group_index(kwargs['layer']))
    g=group_index(kwargs['layer_group'])
    # set_layer_state passes its layer to set_state, where None means the group (kept as it was)
    l=group_index(kwargs['layer']) if op=='set_layer_state' and kwargs['layer'] is not None else None
    return op,(g,l,state_value(kwargs['state']),allow_value(kwargs.get('allow_protected',False)))

def apply_in_order(document,actions):
    """Apply display-state and write-target actions in the given order on one staged copy and check it once.

    Each action is refused exactly as its CadDocument method refuses it (the same checks, run on the staged
    copy after the earlier actions); if any is refused, or the final check fails, the document is unchanged.
    After each change the drawing-wide checks of the save (diagnostics, metadata, the header) run too, as the
    single method's save check would, so a drawing-wide refusal comes at the same change with the same message.
    Writing the elements, the costly part of the check, runs once at the end, on the final state only: an
    intermediate state is never saved (save checks the final state too), and a run that writes the elements
    only at an intermediate state is not refused for it (documented in docs/api_list.md).
    actions: (op, kwargs) pairs, op one of ACTIONS, kwargs with that method's keywords.
    """
    from jwwkit.model.write_target import _apply_move
    from jwwkit.writer.preserved import _document_bytes,_document_checks
    document._require_editable()
    staged=_stage(document);changed=False
    for op,kwargs in actions:
        op,args=_change(op,kwargs)
        if _apply_move(staged,*args) if op=='set_write_target' else _apply_state(staged,*args):
            changed=True
            if _document_checks(staged) is None:
                _document_bytes(staged)   # the read-only save path refuses edits now, as a single call would
    if changed:_commit(document,staged)

def set_display_states(document,write_target=None,groups=None,layers=None,allow_protected=False):
    """CadDocument.set_display_states: the write target first, then groups, then layers (#121).

    allow_protected applies to every group and layer of the call (#138); the write target is not affected."""
    allow_protected=allow_value(allow_protected)
    if write_target is not None and (type(write_target) is not tuple or len(write_target)!=2):
        raise TypeError('write_target must be a (layer_group, layer) tuple')
    for name,value in (('groups',groups),('layers',layers)):
        if value is not None and not isinstance(value,dict):
            raise TypeError(f'{name} must be a dict')
    actions=[]
    if write_target is not None:
        actions.append(('set_write_target',dict(layer_group=write_target[0],layer=write_target[1])))
    for g,state in (groups or {}).items():
        actions.append(('set_group_state',dict(layer_group=g,state=state,allow_protected=allow_protected)))
    for key,state in (layers or {}).items():
        if type(key) is not tuple or len(key)!=2:
            raise TypeError('layers keys must be (layer_group, layer) tuples')
        actions.append(('set_layer_state',dict(layer_group=key[0],layer=key[1],state=state,allow_protected=allow_protected)))
    apply_in_order(document,actions)

def protection_value(value):
    """The protection mark to set (#146): 0 none, 1 "/", 2 "x"; the only values seen in Jw_cad samples."""
    if type(value) is not int or value not in PROTECT_VALUES:
        raise ValueError('Protection must be the integer 0 (none), 1 ("/") or 2 ("x")')
    return value

def set_protection(document,layer_group,protection,layer=None):
    """Set the protection mark of a group or layer, changing only that field (#146, sample 146-h1).

    Setting or taking off a mark needs no allow_protected (the marks are what allow_protected is about).
    A mark is not put on the writing group/layer (state 3, the drawing's write group, or the write layer of any
    group): Jw_cad did not make a protected layer the write target in 146-h1, and no sample has a mark on the
    writing group/layer. Taking a mark off one is allowed (only the protection field changes).
    Versions: as set_group_state (v600 and v700; older versions are read-only)."""
    document._require_editable()
    g=group_index(layer_group);l=None if layer is None else group_index(layer)
    value=protection_value(protection)
    staged=_stage(document);group=staged.header['layer_groups'][g]
    record=group if l is None else group['layers'][l]
    if record['protect'] not in PROTECT_VALUES:
        raise ValueError(f"Unknown protection value {record['protect']} on the group/layer")
    if record['protect']==value:return
    # The writing group/layer: state 3, the drawing's write group, and the write layer of each group (#146).
    writing=record['state']==3 or (g==staged.header['write_layer_group'] if l is None else l==group['write_layer'])
    if value and writing:
        raise ValueError('The writing group/layer cannot be protected: no Jw_cad sample has a mark on it. '
                         'For the write layer of a group, first move that group\'s writing to another layer')
    record['protect']=value;staged._protect_edits[g,l]=value
    _commit(document,staged)
