from dataclasses import dataclass, field

from .routing_geometry import length
from .routing_options import DEFAULT_MODE


@dataclass
class Plan:
    tracks: list
    vias: list
    removals: list
    attachments: dict = field(default_factory=dict)
    mode: str = DEFAULT_MODE
    pair_gap: float = 0
    pair_nets: frozenset = frozenset()
    cuts: dict = field(default_factory=dict)
    removed_vias: list = field(default_factory=list)
    removed_sections: list = field(default_factory=list)
    details: dict = field(default_factory=dict)

    def has_edits(self):
        return bool(self.tracks or self.vias or self.cuts or self.removed_vias)

    def changes(self):
        return {'removed_tracks': [identity for identity, paths in self.cuts.items() if not paths],
                'trimmed_tracks': {identity: paths for identity, paths in self.cuts.items() if paths},
                'removed_vias': self.removed_vias, **self.details}

    def preview_lengths(self, totals, original):
        return {net: (totals.get(net, 0), totals.get(net, 0) + amount)
                for net, amount in self.additions(original).items()}

    def additions(self, original):
        result = {}
        for track in self.tracks:
            net = track['net']
            result[net] = result.get(net, 0) + length(track['points'])
            if track.get('id') in original:
                result[net] -= length(original[track['id']]['points'])
        for identity, paths in self.cuts.items():
            track = original[identity]
            net = track['net']
            result[net] = result.get(net, 0) + sum(map(length, paths)) - length(track['points'])
        return result
