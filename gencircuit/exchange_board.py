from collections import defaultdict

from . import board, netgroups, profile, project, references
from .references import PENDING, UID
from .validation import ProjectError, unique


def with_designator(item, source):
    item['ref'] = source['ref']
    if PENDING in source:
        item[PENDING] = source[PENDING]
    else:
        item.pop(PENDING, None)


def to_board(transfer, keys, update_track_nets):
    active = dict(transfer.places)
    add, removed = [], set()
    pins = dict(transfer.from_board)
    for kind, identity, *terminal in keys:
        if kind == 'add':
            add.append(transfer.parts[identity])
        elif kind == 'remove':
            del active[identity]
            removed.add(identity)
        elif kind == 'net':
            pin = (identity, terminal[0])
            if pin in transfer.from_schematic:
                pins[pin] = transfer.from_schematic[pin]
            else:
                pins.pop(pin, None)
        elif kind == 'ref':
            with_designator(active[identity], transfer.parts[identity])
        elif kind == 'device':
            part = transfer.parts[identity]
            active[identity].update(symbol=part['symbol'], footprint=part['footprint'])
        elif kind == 'value':
            active[identity]['value'] = transfer.parts[identity]['value']
        elif kind == 'side':
            active[identity]['side'] = transfer.parts[identity][netgroups.SIDE_FIELD]
    pins = {key: name for key, name in pins.items() if key[0] not in removed}
    if add:
        transfer.place_new(active, add)
    unique([place['ref'] for place in active.values()], '导入后的 PCB 位号（请勾选相关改号或移除项）')
    refs = {place['ref']: identity for identity, place in active.items()}
    groups = defaultdict(list)
    for (identity, pad), name in pins.items():
        ref = active[identity]['ref'] if identity in active else identity.removeprefix('?')
        if refs.get(ref, identity) != identity:
            raise ProjectError(f'{ref} 仍有旧焊盘网络，请同时勾选旧网络的移除项')
        groups[name].append([ref, pad])
    nets = [{'name': name, 'pins': sorted(members)} for name, members in sorted(groups.items())]
    renames, merges = transfer.net_name_changes(pins)
    project.reassign_net_references(transfer.layout, renames, nets, update_copper=update_track_nets, merges=merges)
    transfer.layout.update(placements=list(active.values()), nets=nets)
    transfer.apply_rules(keys)


def place_new(layout, catalog, active, add):
    layers = board.copper_layers(layout)
    occupied = [board.footprint_bounds(place, catalog, layers) for place in active.values()]
    occupied.extend(board.independent_pad_bounds(layout))
    outer = profile.Boundary(layout['outline'])
    cutouts = [profile.Boundary(cutout['shape']) for cutout in layout['cutouts']]
    keepouts = board.Keepouts(layout, catalog)
    for part in add:
        side = part.get(netgroups.SIDE_FIELD, 'top')
        at = project.arrange(part['footprint'], layout, occupied, outer, cutouts, keepouts, catalog, side=side)
        place = {UID: part[UID], **references.component(part), 'at': at, 'rotation': 0, 'side': side}
        active[part[UID]] = place
        occupied.append(board.footprint_bounds(place, catalog, layers))
