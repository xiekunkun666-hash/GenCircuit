from collections import defaultdict

from . import board, netgroups, network_marks, project
from .validation import ProjectError


def compare_rules(transfer, names):
    def summary(pair):
        return f'+ {pair["positive"]}  /  − {pair["negative"]}' if pair else ''

    local_ids = {pair['id'] for pair in transfer.layout.get('diff_pairs', []) if 'source' not in pair}
    for identity in sorted(transfer.from_pairs.keys() | transfer.to_pairs.keys()):
        old, new = transfer.from_pairs.get(identity), transfer.to_pairs.get(identity)
        if old == new:
            continue
        pair = new or old
        missing = network_marks.pair_nets(new) - names if new else set()
        reason = ('目标板有相同 ID 的手工差分对' if identity in local_ids else
                  f'找不到网络 {"、".join(sorted(missing))}' if missing else '')
        origin = {'marker': '标识生成', 'manual': '手工定义'}.get(pair.get('origin'), '原理图')
        change = '同步' if old and new else '添加' if new else '移除'
        transfer.add(('diffpair', identity), pair['name'], summary(old), summary(new),
                     detail=f'{change} / {origin}', reason=reason, focus={})
    transfer.compare_groups(names)
    if widths := transfer.diagram.get('pcb_widths'):
        previous = transfer.layout['rules']
        if any(previous.get(key) != value for key, value in widths.items()):
            def width_text(settings):
                return ' / '.join(f'{settings[key]:g}' if key in settings else '—' for key in network_marks.WIDTH_FIELDS) + ' mm'

            adjusted = {key[1] for key, row in transfer.rows.items() if key[0] == 'netclass' and row['allowed']}
            desired = transfer.to_groups['netclass']
            remaining = [group for group in transfer.layout['net_classes'] if group['id'] not in adjusted]
            remaining.extend(desired[identity] for identity in adjusted if identity in desired)
            conflict = next((group['name'] for group in remaining if group['track_width'] > widths['max_track_width']), '')
            reason = f'PCB 网络类 {conflict} 的最小线宽超过新的最大线宽' if conflict else ''
            transfer.add(('width', 'routing'), '导线线宽', width_text(previous), width_text(widths),
                         detail='最小 / 默认 / 最大', reason=reason, focus={})


def compare_groups(transfer, names):
    renames, merges = project.allowed_net_changes(transfer.layout, *transfer.net_name_changes(transfer.from_schematic))
    maximum = transfer.layout['rules'].get('max_track_width', 20)
    proposed_maximum = transfer.diagram.get('pcb_widths', {}).get('max_track_width', maximum)
    if any('source' not in group and group['track_width'] > proposed_maximum for group in transfer.layout['net_classes']):
        proposed_maximum = maximum
    forward_names = set(transfer.from_schematic.values())
    for kind, (field, label, *_) in netgroups.KINDS.items():
        stored = transfer.layout.get(field, ())
        old = {group['id']: {**group, 'nets': sorted(group['nets'])} for group in stored if 'source' in group}
        desired = [netgroups.transfer(group, kind, transfer.schematic_names, transfer.aliases) for group in transfer.diagram.get(field, ())]
        new = transfer.to_groups[kind] = {group['id']: group for group in desired}
        manual = [group for group in netgroups.remapped(stored, sorted(names), renames, merges) if 'source' not in group]
        claimed = netgroups.owners(manual)
        local_ids = {group['id'] for group in manual}
        local_names = {group['name'].casefold() for group in manual}
        incoming = defaultdict(list)
        for group in desired:
            for net in group['nets']:
                incoming[net].append(group['name'])
        for identity in sorted(old.keys() | new.keys()):
            before, after = old.get(identity), new.get(identity)
            if before == after:
                continue
            group = after or before
            reason = ''
            if after:
                if missing := set(after['nets']) - forward_names:
                    reason = f'找不到可转到 PCB 的网络 {"、".join(sorted(missing))}'
                elif identity in local_ids or after['name'].casefold() in local_names:
                    reason = f'目标板有重名或相同 ID 的手工{label}'
                elif occupied := next((net for net in after['nets'] if net in claimed), ''):
                    reason = f'{occupied} 已加入 PCB 手工{label} {claimed[occupied]["name"]}'
                elif repeated := next((net for net in after['nets'] if len(incoming[net]) > 1), ''):
                    reason = f'{repeated} 合并后同时属于原理图分组 {"、".join(incoming[repeated])}'
                elif kind == 'netclass' and after['track_width'] > max(maximum, proposed_maximum):
                    reason = '网络类的最小线宽超过 PCB 最大线宽'
            change = '更新' if before and after else '添加' if after else '移除'
            transfer.add((kind, identity), group['name'], netgroups.summary(before, kind), netgroups.summary(after, kind),
                         detail=f'{change}{label}', reason=reason, focus={})


def apply_rules(transfer, keys):
    changed = {identity for kind, identity, *_ in keys if kind == 'diffpair'}
    names = board.net_names(transfer.layout)
    if changed:
        selected = [transfer.to_pairs[key] for key in sorted(changed) if key in transfer.to_pairs]
        for pair in selected:
            if missing := network_marks.pair_nets(pair) - names:
                raise ProjectError(f'请同时勾选差分对 {pair["name"]} 的网络变更：{"、".join(sorted(missing))}')
        transfer.layout['diff_pairs'] = [pair for pair in transfer.layout.get('diff_pairs', []) if pair['id'] not in changed] + selected
    if ('width', 'routing') in keys:
        transfer.layout['rules'].update(transfer.diagram['pcb_widths'])
    maximum = transfer.layout['rules'].get('max_track_width', 20)
    for kind, (field, label, *_) in netgroups.KINDS.items():
        changed = {identity for row_kind, identity, *_ in keys if row_kind == kind}
        if not changed:
            continue
        incoming = transfer.to_groups[kind]
        selected = [incoming[key] for key in sorted(changed) if key in incoming]
        for group in selected:
            if missing := set(group['nets']) - names:
                raise ProjectError(f'请同时勾选{label} {group["name"]} 的网络变更：{"、".join(sorted(missing))}')
        groups = [group for group in transfer.layout.get(field, ()) if group['id'] not in changed] + selected
        try:
            netgroups.validate(groups, kind, names=names, max_width=maximum, allow_source=True)
        except ProjectError as error:
            raise ProjectError(f'{error}，请同时勾选相关规则变更或调整 PCB 分组') from error
        transfer.layout[field] = groups
