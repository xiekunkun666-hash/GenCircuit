from .geometry import distance


class SketchRouteCanvas:
    def __init__(self, canvas, tool):
        self.canvas, self.tool = canvas, tool

    def press(self, x, y, button):
        canvas = self.canvas
        if not self.tool.active or canvas.workbench.view != 'pcb' or button not in (1, 2):
            return False
        if button == 2:
            if self.tool.phase == 'guide':
                self.tool.finish()
            else:
                self.tool.end()
            canvas._reset_press()
        else:
            action = 'sketch-select' if self.tool.phase == 'select' else 'sketch-point'
            canvas._press = (action, (x, y))
        canvas.redraw()
        return True

    def release(self, pressed, x, y):
        if not pressed or not self.tool.active:
            return False
        action, start = pressed[:2]
        canvas = self.canvas
        if action == 'sketch-select':
            if distance(start, (x, y)) > 5:
                left, top = canvas.world(start)
                right, bottom = canvas.world((x, y))
                self.tool.selectBox(min(left, right), min(top, bottom), max(left, right), max(top, bottom))
            else:
                canvas.workbench._announce('请拖动鼠标框选一条或多条飞线', True)
            return True
        if action == 'sketch-point':
            self.tool.addGuidePoint(*canvas._snapped(canvas.world((x, y))))
            return True
        return False

    def marquee(self, cursor):
        canvas = self.canvas
        if not canvas._press or canvas._press[0] != 'sketch-select' or not canvas._cursor:
            return None
        start = canvas._press[1]
        if distance(start, canvas._cursor) <= 5:
            return None
        left, top = canvas.world(start)
        right, bottom = cursor
        return ([min(left, right), min(top, bottom), max(left, right), max(top, bottom)],
                canvas._cursor[0] < start[0])

    def overlay(self, cursor):
        return self.tool.overlay(cursor)
