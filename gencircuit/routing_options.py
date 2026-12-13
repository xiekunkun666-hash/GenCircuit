from .validation import ProjectError


PAIR_TOOL = 'route-diff'
STRETCH_TOOL = 'stretch'
TUNE_TOOLS = ('tune', 'tune-diff')
ROUTE_TOOLS = ('route', STRETCH_TOOL, PAIR_TOOL)
TOOLS = (*ROUTE_TOOLS, *TUNE_TOOLS)
ANGLES = (45, 90, 0)
MODES = {'push': '推挤', 'block': '阻挡', 'walk': '环绕', 'ignore': '忽略'}
DEFAULT_MODE = 'block'
CORNERS = {'miter': '线条 45°', 'square': '线条 90°', 'round': '圆弧 90°'}
DEFAULT_TUNE = {'corner': 'round', 'both_sides': False, 'spacing': 0.3, 'amplitude': 0.5}
PAIR_FIELDS = (('pair', 'layer', 'start', 'steps'), ('end', 'angle', 'reverse', 'width', 'gap', 'mode', 'remove_loop'))
SINGLE_FIELDS = (('net', 'layer', 'start', 'steps'), ('width', 'angle', 'reverse', 'mode', 'remove_loop'))
STRETCH_FIELDS = (('track', 'offset'), ('segment', 'vertex', 'mate', 'angle', 'mode'))
TUNE_FIELDS = (('track', 'segment', 'range', 'side'), ('mate', 'add', *DEFAULT_TUNE))
MAX_STEPS = 128


def angle_choice(angle):
    if type(angle) is not int or angle not in ANGLES:
        raise ProjectError('布线角度必须是 45、90 或 0')
    return angle


def choice(value, options, field):
    if not isinstance(value, str) or value not in options:
        raise ProjectError(f'未知的{field}：{value}')
    return value
