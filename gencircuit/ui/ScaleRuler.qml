import QtQuick

Canvas {
    id: ruler
    required property var viewport
    property bool vertical: false
    Theme { id: tones }
    onViewportChanged: requestPaint()
    onVisibleChanged: if (visible) requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.fillStyle = tones.panelTop
        ctx.fillRect(0, 0, width, height)
        ctx.fillStyle = tones.stroke
        if (vertical) ctx.fillRect(width - 1, 0, 1, height)
        else ctx.fillRect(0, height - 1, width, 1)
        if (!viewport || !(viewport.scale > 0)) return
        const span = vertical ? height : width
        const origin = vertical ? viewport.y : viewport.x
        const direction = vertical ? 1 : (viewport.xDirection || 1)
        const minimum = (vertical ? 49 : 69) / viewport.scale
        const power = 10 ** Math.floor(Math.log10(minimum))
        const step = [1, 2, 5, 10].map(base => power * base).find(value => value >= minimum - 1e-9)
        const spacing = step * viewport.scale / 5
        const first = Math.ceil(-origin / spacing)
        const last = Math.floor((span - origin) / spacing)
        const digits = Math.max(0, Math.min(8, -Math.floor(Math.log10(step) + 1e-9)))
        ctx.font = "10px sans-serif"
        for (let tick = first; tick <= last; ++tick) {
            const at = Math.round(origin + tick * spacing)
            const major = tick % 5 === 0
            const size = major ? 7 : 4
            ctx.fillStyle = tones.soft
            if (vertical) ctx.fillRect(width - size, at, size, 1)
            else ctx.fillRect(at, height - size, 1, size)
            if (!major) continue
            const label = (direction * tick * step / 5).toFixed(digits)
            ctx.fillStyle = tones.muted
            if (vertical) {
                ctx.save()
                ctx.translate(11, at + 4)
                ctx.rotate(-Math.PI / 2)
                ctx.fillText(label, 0, 0)
                ctx.restore()
            } else ctx.fillText(label, at + 3, 10)
        }
    }
}
