from PySide6.QtCore import Property, Signal, Slot

from . import measurement


class CanvasMeasurement:
    measurementChanged = Signal()
    measurementOptionsChanged = Signal()
    measurementAnchorsChanged = Signal()

    def _init_measurement(self):
        self._measure = measurement.Session()
        self._measure_view = {'stage': 0, 'count': 0, 'result': {}, 'display': {}, 'conversion': ''}
        self._measure_anchors = []
        self._measure_geometry = None
        self._measure_index = None

    @Property('QVariantMap', notify=measurementOptionsChanged)
    def measurementOptions(self):
        return dict(self._measure.options)

    @Property('QVariantMap', notify=measurementChanged)
    def measurementInfo(self):
        return self._measure_view

    @Property('QVariantList', notify=measurementAnchorsChanged)
    def measurementAnchors(self):
        return self._measure_anchors

    @Slot(str, bool)
    def setMeasurementOption(self, key, enabled):
        session = self._measure
        if key not in session.options or session.options[key] == enabled:
            return
        session.options[key] = enabled
        if key == 'retain' and not enabled:
            session.clear()
        self.measurementOptionsChanged.emit()
        self.redraw()

    @Slot()
    def clearMeasurements(self):
        self._measure.clear()
        self.redraw()

    @Slot(int, int)
    def chooseMeasurementAnchor(self, endpoint, index):
        if self._editor.tool == 'measure' and self._measure.choose(endpoint, index):
            self._log_measurement('测量更新')
            self.redraw()

    def _log_measurement(self, label):
        selected = self._measure.points()
        if len(selected) == 2:
            values = measurement.display(measurement.report(*selected, self._editor.units))
            self._editor._announce(f'{label} · {values["distance"]}   ΔX {values["dx"]}   ΔY {values["dy"]}   ∠ {values["angle"]}')

    def _measurement_candidates(self, at):
        editor = self._editor
        snapped = self._snapped(at)
        if not self._measure.options['preferObjects']:
            return (measurement.Candidate(measurement.coordinate(snapped), '网格点'),)
        current = editor.doc['pcb'], editor.catalog
        if self._measure_geometry is None or any(old is not new for old, new in zip(self._measure_geometry, current)):
            self._measure_index = measurement.SnapIndex(*current)
            self._measure_geometry = current
        return self._measure_index.candidates(at, snapped, min(2.0, 8 / self.viewport()[0]), editor.shown_layers, editor.active_layer)

    def _measurement_overlay(self, active, cursor):
        session = self._measure
        points = session.points() if active else ()
        hover = self._measurement_candidates(cursor)[0] if active and cursor is not None and len(points) < 2 else None
        end = points[1] if len(points) == 2 else hover.at if hover and points else None
        unit = self._editor.units
        result = measurement.report(points[0], end, unit) if end is not None else {}
        readings = measurement.display(result) if result else {}
        conversion = ''
        if result and session.options['showConversion']:
            other = 'mil' if unit == 'mm' else 'mm'
            conversion = measurement.display(measurement.report(points[0], end, other))['distance']
        view = {'stage': len(points), 'count': len(session.history) + int(len(points) == 2), 'result': result,
                'display': readings, 'conversion': conversion}
        if view != self._measure_view:
            self._measure_view = view
            self.measurementChanged.emit()
        anchors = [{'choices': [choice.label for choice in choices], 'index': index}
                   for choices, index in session.picks] if active else []
        if anchors != self._measure_anchors:
            self._measure_anchors = anchors
            self.measurementAnchorsChanged.emit()
        return {'history': tuple(session.history), 'points': points, 'hover': hover.at if hover else None,
                'unit': unit, 'display': readings, 'conversion': conversion, 'show_angle': session.options['showAngle']}
