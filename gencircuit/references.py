import re
from uuid import NAMESPACE_URL, uuid5

from .validation import ProjectError, identifier


PENDING = 'ref_pending'
UID = 'uid'
COUNTER = 'next_component'
COMPONENT_FIELDS = ('symbol', 'footprint', 'value')
SERIAL = re.compile(r'C([1-9][0-9]{0,11})\Z')
PAGE_PREFIX = re.compile(r'^P[1-9][0-9]*_(?=[A-Za-z])')
SUFFIX = re.compile(r'[0-9]+\Z')


def display(item):
    return item[PENDING] + '?' if PENDING in item else item['ref']


def new_uid(diagram):
    serial = diagram[COUNTER]
    diagram[COUNTER] += 1
    return f'C{serial}'


def legacy_uid(ref):
    return 'C' + uuid5(NAMESPACE_URL, f'gencircuit:component:{ref}').hex[:31]


def next_serial(identities):
    return 1 + max((int(match[1]) for identity in identities if isinstance(identity, str) and (match := SERIAL.fullmatch(identity))), default=0)


def component(item):
    return {key: item[key] for key in ('ref', PENDING, *COMPONENT_FIELDS) if key in item}


def synchronized(parts, placements):
    return {item[UID]: component(item) for item in parts} == {item[UID]: component(item) for item in placements}


def prefix(item, template=''):
    if PENDING in item:
        return item[PENDING]
    ref = PAGE_PREFIX.sub('', item['ref'], count=1)
    if template and ref.startswith(template) and ref[len(template):].isdigit():
        return template
    return SUFFIX.sub('', ref)


def validate_pending(item):
    if PENDING in item:
        identifier(item[PENDING], '待分配位号前缀')


def require_assigned(items):
    pending = sum(PENDING in item for item in items)
    if pending:
        raise ProjectError(f'还有 {pending} 个元件未分配位号，请先分配再导出')


def occupied(diagram, layout):
    return {*(item['ref'] for sheet in diagram['sheets'] for item in sheet['parts']),
            *(item['ref'] for item in layout['placements']),
            *(ref for net in layout['nets'] for ref, _ in net['pins'])}


def renamed_key(key, names):
    kind, identity = key
    if kind in ('part', 'placement'):
        return kind, names.get(identity, identity)
    if kind in ('noconnect', 'pin', 'pad'):
        ref, _, pin = identity.partition('.')
        return kind, f'{names.get(ref, ref)}.{pin}'
    return kind, identity
