from collections import defaultdict
from hashlib import sha256
import re

from .geometry import distance
from .validation import ProjectError, array, identifier, mapping, number, title, unique


POWER_STYLES = {'vcc': ('VCC', 'VCC'), '5v': ('+5V', '+5V'), 'gnd': ('地', 'GND'),
                'agnd': ('模拟地', 'AGND'), 'pe': ('保护地', 'PE')}
WIRE_MODES = {'strict': '严谨模式', 'flexible': '灵活模式'}
PAIR_FIELDS = ('name', 'positive', 'negative')
WIDTH_FIELDS = ('track_width', 'route_width', 'max_track_width')
SUFFIX = re.compile(r'(.+?)(_P|_N|[+-])\Z')


def caption(value):
    return '' if value == '' else title(value, '差分对标识名称', 64)


def pair_key(prefix, value):
    return prefix + sha256(value.encode('utf-8')).hexdigest()[:24]


def widths(data):
    mapping(data, '线宽规则', WIDTH_FIELDS)
    limits = {key: number(data[key], '线宽 (mm)', 0.01, 20) for key in WIDTH_FIELDS}
    if not limits['track_width'] <= limits['route_width'] <= limits['max_track_width']:
        raise ProjectError('线宽必须满足：最小值 ≤ 默认值 ≤ 最大值')
    return limits


def split_net(name):
    if not name or not (match := SUFFIX.fullmatch(name)):
        return None
    base, suffix = match.groups()
    return base, 'letter' if suffix.startswith('_') else 'sign', 'positive' if suffix in ('_P', '+') else 'negative'


def infer_pairs(names):
    candidates = defaultdict(dict)
    for name in sorted(set(names)):
        if parsed := split_net(name):
            base, style, polarity = parsed
            candidates[base, style][polarity] = name
    return [{'id': pair_key('Auto', f'{style}:{base}'), 'name': base.removeprefix('N$').split('/', 1)[-1][:64].strip() if base.startswith('N$') else base[:64].strip(),
             **members} for (base, style), members in sorted(candidates.items()) if len(members) == 2]


def pair_record(item, *, allow_source=False):
    mapping(item, '差分对', ('id', *PAIR_FIELDS), ('source', 'origin') if allow_source else ())
    result = {'id': identifier(item['id'], '差分对 ID'), 'name': title(item['name'], '差分对名称', 64),
              **{field: title(item[field], '差分对网络') for field in PAIR_FIELDS[1:]}}
    if re.fullmatch(r'Auto[0-9a-f]{24}', result['id']):
        raise ProjectError('Auto 前缀的自动差分对 ID 不能用于手工差分对')
    if result['positive'] == result['negative']:
        raise ProjectError('差分对的正、负网络不能相同')
    if 'source' in item:
        if item['source'] != 'schematic':
            raise ProjectError('差分对来源无效')
        result['source'] = 'schematic'
    if 'origin' in item:
        if 'source' not in item or item['origin'] not in ('manual', 'marker'):
            raise ProjectError('原理图差分对类型无效')
        result['origin'] = item['origin']
    return result


def pair_nets(item):
    return {item['positive'], item['negative']}


def validate_pairs(items, names=None, *, allow_source=False):
    for item in array(items, '差分对列表'):
        if pair_record(item, allow_source=allow_source) != item:
            raise ProjectError('差分对名称或网络名首尾不能有空格')
        if names is not None and (missing := pair_nets(item) - names):
            raise ProjectError(f'差分对 {item["name"]} 找不到网络 {"、".join(sorted(missing))}')
    unique([item['id'] for item in items], '差分对 ID')


def lengths(layout):
    totals = defaultdict(float)
    for track in layout['tracks']:
        totals[track['net']] += sum(distance(first, last) for first, last in zip(track['points'], track['points'][1:]))
    return totals


def pair_rows(section, names, generated=(), *, pcb=False):
    cumulative = lengths(section) if pcb else {}
    rows = []
    for pair, source in [*((pair, pair.get('source', 'manual')) for pair in section.get('diff_pairs', [])),
                         *((pair, 'marker') for pair in generated)]:
        positive, negative = (cumulative.get(pair[key], 0.0) for key in ('positive', 'negative'))
        rows.append({**pair, 'source': source, 'available': pair_nets(pair) <= names,
                     'positiveLength': f'{positive:.3f} mm', 'negativeLength': f'{negative:.3f} mm',
                     'delta': f'{abs(positive - negative):.3f} mm'})
    return sorted(rows, key=lambda pair: (pair['name'].casefold(), pair['source'] == 'manual', pair['id']))
