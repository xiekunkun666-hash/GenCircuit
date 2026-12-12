from . import references, schematic
from .validation import ProjectError, array, lookup, unique


FIELDS = {'symbol': '器件', 'value': '数值 / 型号', 'footprint': '封装'}


def grouping(raw):
    fields = tuple(array(raw, 'BOM 分组字段'))
    for key in fields:
        lookup(key, FIELDS, 'BOM 分组字段')
    unique(fields, 'BOM 分组字段')
    if not fields:
        raise ProjectError('BOM 分组至少选一个字段')
    return fields


def key_for(part, fields):
    return tuple(part[field] for field in fields)


def grouped_rows(document, group_by=None):
    parts = sorted(schematic.all_parts(document['schematic']), key=lambda item: item['ref'])
    groups = {}
    for part in parts:
        key = (part['ref'],) if group_by is None else key_for(part, group_by)
        groups.setdefault(key, []).append(part)
    return [{'references': ', '.join(references.display(part) for part in members), 'quantity': len(members),
             **{key: ' / '.join(dict.fromkeys(part[key] for part in members)) for key in FIELDS}}
            for members in groups.values()]
