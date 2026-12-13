from PySide6.QtGui import QQuaternion


def zoom_value(value, delta):
    return max(0.15, min(48.0, value * 1.2 ** max(-8, min(8, delta / 120))))


def rotation_for(name):
    if name == 'top':
        return QQuaternion()
    if name == 'bottom':
        return QQuaternion.fromAxisAndAngle(0, 1, 0, 180)
    if name == 'iso':
        return QQuaternion.fromAxisAndAngle(1, 0, 0, -38) * QQuaternion.fromAxisAndAngle(0, 0, 1, -18)
    azimuth = {'front': 0, 'right': -90, 'back': 180, 'left': 90}[name]
    return QQuaternion.fromAxisAndAngle(1, 0, 0, -90) * QQuaternion.fromAxisAndAngle(0, 0, 1, azimuth)
