from .project import apply, blank


def led_demo():
    return apply(blank('LED 指示板'), [
        {'op': 'part.add', 'ref': 'J1', 'symbol': 'header2', 'value': '5V IN', 'at': [-170, 0]},
        {'op': 'part.add', 'ref': 'R1', 'symbol': 'resistor', 'value': '330R', 'at': [-30, -50]},
        {'op': 'part.add', 'ref': 'D1', 'symbol': 'led', 'value': 'POWER', 'at': [130, -50]},
        {'op': 'wire.add', 'points': [{'pin': ['J1', '1']}, [-130, -50], {'pin': ['R1', '1']}]},
        {'op': 'wire.add', 'points': [{'pin': ['R1', '2']}, {'pin': ['D1', '2']}]},
        {'op': 'wire.add', 'points': [{'pin': ['J1', '2']}, [-130, 80], [170, 80], {'pin': ['D1', '1']}]},
        {'op': 'label.add', 'name': 'VCC', 'anchor': [-130, -50]},
        {'op': 'label.add', 'name': 'LED_A', 'anchor': [42, -50]},
        {'op': 'label.add', 'name': 'GND', 'anchor': [35, 80]},
        {'op': 'pcb.outline', 'outline': [0, 0, 45, 28]},
        {'op': 'pcb.sync'},
        {'op': 'pcb.place', 'ref': 'J1', 'at': [7, 13]},
        {'op': 'pcb.place', 'ref': 'R1', 'at': [19, 11.73]},
        {'op': 'pcb.place', 'ref': 'D1', 'at': [35, 11.73], 'rotation': 180},
        {'op': 'track.add', 'layer': 'F.Cu', 'net': 'VCC', 'width': 0.5,
         'points': [[7, 11.73], [9, 11.73], [11, 9.73], [13.19, 9.73], [15.19, 11.73]]},
        {'op': 'track.add', 'layer': 'F.Cu', 'net': 'LED_A', 'width': 0.5,
         'points': [[22.81, 11.73], [27, 11.73], [29, 13.73], [31.73, 13.73], [33.73, 11.73]]},
        {'op': 'track.add', 'layer': 'B.Cu', 'net': 'GND', 'width': 0.5,
         'points': [[36.27, 11.73], [38, 13.46], [38, 18], [35, 21], [11, 21], [7, 17], [7, 14.27]]},
    ])
