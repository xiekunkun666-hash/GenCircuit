import math
import re


IDENTIFIER = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,31}\Z')


class ProjectError(ValueError):
    pass


def title(value, field, max_length=120):
    if not isinstance(value, str) or not value.strip() or len(value) > max_length or any(not character.isprintable() for character in value):
        raise ProjectError(f'{field}必须是 1–{max_length} 个可显示字符')
    return value.strip()


def mapping(value, field, required, optional=()):
    if not isinstance(value, dict):
        raise ProjectError(f'{field}必须是对象')
    missing = set(required) - value.keys()
    unexpected = value.keys() - set(required) - set(optional)
    if missing:
        raise ProjectError(f'{field}缺少字段：{", ".join(sorted(missing))}')
    if unexpected:
        raise ProjectError(f'{field}包含未知字段：{", ".join(sorted(map(str, unexpected)))}')
    return value


def array(value, field, length=None):
    if not isinstance(value, (list, tuple)) or (length is not None and len(value) != length):
        raise ProjectError(f'{field}必须是数组' if length is None else f'{field}必须是 {length} 项的数组')
    return value


def number(value, field, minimum=-100000, maximum=100000):
    if type(value) not in (int, float) or not minimum <= value <= maximum or not math.isfinite(value):
        raise ProjectError(f'{field}必须在 {minimum:g} 到 {maximum:g} 之间')
    return value


def point(value, field):
    return [round(number(component, field), 6) for component in array(value, field, 2)]


def angle(value):
    if type(value) is not int or value not in (0, 90, 180, 270):
        raise ProjectError('旋转只能为 0、90、180 或 270 度')
    return value


def identifier(value, field):
    if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
        raise ProjectError(f'{field}须以英文字母开头，只能含字母、数字、横线或下划线（最长 32 位）')
    return value


def lookup(value, items, field):
    if not isinstance(value, str) or value not in items:
        raise ProjectError(f'未知的{field}：{value}')
    return items[value]


def unique(items, field):
    if len(set(items)) != len(items):
        raise ProjectError(f'{field}不能重复')
