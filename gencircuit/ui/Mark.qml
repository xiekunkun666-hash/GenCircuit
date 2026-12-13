import QtQuick

Canvas {
    id: icon
    property string glyph: "file"
    property color ink: "#bed0e2"
    implicitWidth: 18
    implicitHeight: 18
    onGlyphChanged: requestPaint()
    onInkChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onAvailableChanged: if (available) requestPaint()
    onVisibleChanged: if (visible) requestPaint()
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        ctx.clearRect(0, 0, width, height)
        ctx.scale(width / 20, height / 20)
        ctx.strokeStyle = ink
        ctx.fillStyle = ink
        ctx.lineWidth = 1.45
        ctx.lineCap = "round"
        ctx.lineJoin = "round"
        function trace(points, closed) {
            ctx.beginPath()
            ctx.moveTo(points[0][0], points[0][1])
            for (let index = 1; index < points.length; ++index)
                ctx.lineTo(points[index][0], points[index][1])
            if (closed) ctx.closePath()
            ctx.stroke()
        }
        function ring(x, y, radius) {
            ctx.beginPath()
            ctx.arc(x, y, radius, 0, Math.PI * 2)
            ctx.stroke()
        }
        function rectangle(x, y, width, height) { ctx.strokeRect(x, y, width, height) }
        switch (glyph) {
        case "brand":
            trace([[16,5],[6,5],[4,7],[4,14],[6,16],[14,16],[16,14],[16,11],[10,11]], false)
            ring(16,5,1.2); ring(10,11,1.1); break
        case "windowMinimize": trace([[4,10],[16,10]], false); break
        case "windowMaximize": rectangle(4,4,12,12); break
        case "windowRestore":
            trace([[7,5],[7,2.5],[17.5,2.5],[17.5,13],[15,13]], false); rectangle(3,7,10.5,10.5); break
        case "new":
            trace([[13,17],[5,17],[5,3],[11,3],[15,7],[15,9]], false)
            trace([[11,3],[11,7],[15,7]], false)
            trace([[11,14],[17,14]], false); trace([[14,11],[14,17]], false); break
        case "open":
            trace([[3,15],[3,5],[8,5],[10,7],[16,7],[16,9]], false)
            trace([[3,16],[6,9],[18,9],[15,16],[3,16]], false); break
        case "save":
            trace([[4,3],[14,3],[17,6],[17,17],[3,17],[3,3]], true)
            rectangle(6,3,6,5); rectangle(6,12,8,5); break
        case "copy":
            trace([[6,13],[3,13],[3,3],[13,3],[13,6]], false); rectangle(7,7,10,10); break
        case "paste":
            trace([[6,4],[4,4],[4,17],[16,17],[16,4],[14,4]], false)
            rectangle(7,2,6,4); trace([[7,10],[13,10]], false); trace([[7,13],[11,13]], false); break
        case "cut":
            ring(6,14,2.5); ring(14,14,2.5); trace([[7.5,12],[15,3]], false); trace([[12.5,12],[5,3]], false); break
        case "selectAll":
            ctx.setLineDash([2,2]); rectangle(3,3,14,14); ctx.setLineDash([]); rectangle(7,7,6,6); break
        case "undo":
            trace([[7,5],[3,9],[7,13]], false)
            ctx.beginPath(); ctx.moveTo(3,9); ctx.lineTo(12,9); ctx.quadraticCurveTo(16,9,16,13); ctx.lineTo(16,16); ctx.stroke(); break
        case "redo":
            trace([[13,5],[17,9],[13,13]], false)
            ctx.beginPath(); ctx.moveTo(17,9); ctx.lineTo(8,9); ctx.quadraticCurveTo(4,9,4,13); ctx.lineTo(4,16); ctx.stroke(); break
        case "array":
            rectangle(3.5,3.5,4.2,4.2); rectangle(12.3,3.5,4.2,4.2)
            rectangle(3.5,12.3,4.2,4.2); rectangle(12.3,12.3,4.2,4.2); break
        case "select": trace([[5,3],[16,10],[11,11],[9,16],[5,3]], false); break
        case "pan":
            trace([[10,2],[10,18]], false); trace([[2,10],[18,10]], false)
            trace([[7,5],[10,2],[13,5]], false); trace([[7,15],[10,18],[13,15]], false)
            trace([[5,7],[2,10],[5,13]], false); trace([[15,7],[18,10],[15,13]], false); break
        case "part":
            rectangle(6,6,8,8)
            for (let index of [7,10,13]) {
                trace([[index,3],[index,6]], false); trace([[index,14],[index,17]], false)
                trace([[3,index],[6,index]], false); trace([[14,index],[17,index]], false)
            } break
        case "wire":
            ring(4,15,1.6); ring(16,5,1.6); trace([[5.6,15],[10,15],[10,5],[14.4,5]], false); break
        case "bus":
            ctx.lineWidth = 2.3; trace([[4,3],[4,17]], false); ctx.lineWidth = 1.3
            trace([[4,6],[8,4],[17,4]], false); trace([[4,11],[8,9],[17,9]], false); trace([[4,16],[8,14],[17,14]], false); break
        case "busentry":
            trace([[3,5],[10,5],[15,10],[15,16]], false); ring(15,16,1.2); break
        case "label":
            rectangle(3,3.5,14,11.5); trace([[7.2,12],[7.2,6.5],[12.8,12],[12.8,6.5]], false); trace([[10,15],[10,18]], false); break
        case "port":
            trace([[2,10],[6,10]], false); trace([[6,5],[13,5],[18,10],[13,15],[6,15]], true); trace([[9,7],[9,13]], false); break
        case "connector":
            trace([[2.5,5.5],[7,10],[2.5,14.5]], false); trace([[7,5.5],[11.5,10],[7,14.5]], false); trace([[11.5,10],[17.5,10]], false); break
        case "link":
            trace([[8,13],[5,15],[3,13],[3,10],[8,5],[11,5],[13,7]], false)
            trace([[12,7],[15,5],[17,7],[17,10],[12,15],[9,15],[7,13]], false)
            trace([[7,13],[13,7]], false); break
        case "noconnect": trace([[5,5],[15,15]], false); trace([[15,5],[5,15]], false); break
        case "short":
            trace([[2,10],[18,10]], false); ctx.beginPath(); ctx.moveTo(5,10); ctx.lineTo(10,7); ctx.lineTo(15,10); ctx.lineTo(10,13); ctx.closePath(); ctx.fill(); break
        case "power-vcc":
        case "power-5v":
            trace([[3,9],[17,9]], false); trace([[10,9],[10,17]], false)
            ctx.lineWidth = 1; ctx.font = "bold 6px sans-serif"; ctx.textAlign = "center"
            ctx.fillText(glyph === "power-vcc" ? "VCC" : "+5V", 10, 7); break
        case "power-gnd":
        case "power-pe":
            trace([[10,3],[10,10]], false); trace([[5,10],[15,10]], false)
            trace([[7,13],[13,13]], false); trace([[9,16],[11,16]], false)
            if (glyph === "power-pe") ring(10,10,8.5)
            break
        case "power-agnd":
            trace([[10,3],[10,9]], false); trace([[3,9],[17,9],[10,17]], true); break
        case "diffmarker":
            trace([[2,7],[6,7],[9,4.5],[12,4.5],[15,7],[18,7]], false)
            trace([[2,12],[6,12],[9,15],[12,15],[15,12],[18,12]], false); break
        case "netclass":
            trace([[3,16],[3,5],[8,5],[10,7],[17,7],[17,16]], true)
            trace([[6,12],[14,12]], false); ring(10,12,1.2); break
        case "lengthgroup":
            trace([[2,10],[5,10],[5,5],[9,5],[9,15],[13,15],[13,10],[18,10]], false)
            ring(2,10,1); ring(18,10,1); break
        case "probe":
            ring(4, 16.5, 1.6)
            trace([[5,15],[8,10],[10.2,4.8],[12.6,5.9],[10.3,11.5],[8,12],[5,15]], false)
            ctx.beginPath(); ctx.moveTo(12.2,5.7); ctx.bezierCurveTo(14,1,17,3,16.4,7); ctx.quadraticCurveTo(16,10,18,11); ctx.stroke(); break
        case "mask":
            rectangle(2.5, 3.5, 15, 13)
            trace([[5,9],[7.4,6],[9.8,9]], true); break
        case "shield":
            rectangle(4, 4, 12, 12)
            trace([[5,11],[11,5]], false); trace([[6,15],[15,6]], false)
            trace([[10,15],[15,10]], false); trace([[7,5],[15,13]], false); trace([[5,8],[12,15]], false); break
        case "junction":
            trace([[6,3],[6,17]], false); trace([[6,10],[17,10]], false); ctx.beginPath(); ctx.arc(6,10,2.1,0,Math.PI*2); ctx.fill(); break
        case "block":
            rectangle(5,3,10,14); trace([[5,7],[15,7]], false); trace([[2,11],[5,11]], false); trace([[15,14],[18,14]], false); break
        case "text":
            trace([[4,6],[4,3],[16,3],[16,6]], false); trace([[10,3],[10,17]], false); trace([[7,17],[13,17]], false); break
        case "route":
            ring(4,15,1.8); ring(16,5,1.8); trace([[6,15],[8,15],[13,9],[13,5],[14.4,5]], false); break
        case "stretchRoute":
            trace([[2,15],[5,15],[9,11],[13,11],[17,15],[19,15]], false)
            trace([[11,8],[11,2]], false); trace([[8,5],[11,2],[14,5]], false); break
        case "diffRoute":
            ring(3.7,7,1.25); ring(3.7,13,1.25)
            trace([[5,7],[8,7],[12,3.5],[17,3.5]], false)
            trace([[5,13],[10,13],[14,9.5],[17,9.5]], false); break
        case "tuneLength":
            trace([[2,14],[5,14],[5,6],[9,6],[9,14],[12,14],[12,6],[16,6],[16,14],[18,14]], false); break
        case "tunePair":
            trace([[2,9],[5,9],[5,3],[15,3],[15,9],[18,9]], false)
            trace([[2,16],[8,16],[8,7],[12,7],[12,16],[18,16]], false); break
        case "via": ring(10,10,6.5); ring(10,10,2.2); break
        case "terminal": ring(5,10,2.4); trace([[7.5,10],[17,10]], false); break
        case "pad": trace([[6,3],[14,3],[17,6],[17,14],[14,17],[6,17],[3,14],[3,6]], true); ring(10,10,2.5); break
        case "shapedpad":
            trace([[3,4],[12,4],[17,9],[11,9],[11,16],[3,16]], true)
            ring(7,10,1.45); break
        case "line": trace([[4,16],[16,4]], false); break
        case "polyline": trace([[3,15],[8,7],[12,11],[17,4]], false); break
        case "arc":
            ctx.beginPath(); ctx.moveTo(3,16); ctx.quadraticCurveTo(14,17,17,4); ctx.stroke(); break
        case "bezier":
            ctx.beginPath(); ctx.moveTo(3,15); ctx.bezierCurveTo(6,1,14,19,17,5); ctx.stroke()
            ring(3,15,0.9); ring(17,5,0.9); break
        case "rect": rectangle(3,4,14,12); break
        case "circle": ring(10,10,6.5); break
        case "ellipse":
            ctx.save(); ctx.translate(10,10); ctx.scale(1.4,0.8); ring(0,0,5); ctx.restore(); break
        case "outline": rectangle(4,4,12,12); rectangle(2.5,2.5,3,3); rectangle(14.5,14.5,3,3); break
        case "cutout": rectangle(3,3,14,14); ring(10,10,3.5); break
        case "pour":
            trace([[3,3],[14,3],[17,6],[17,17],[3,17]], true)
            trace([[5,12],[12,5]], false); trace([[6,15],[15,6]], false); trace([[10,15],[15,10]], false); break
        case "keepout":
            rectangle(3,3,14,14); ring(10,10,4.1); trace([[7,13],[13,7]], false); break
        case "schematic":
            trace([[4,3],[13,3],[17,7],[17,17],[4,17]], true)
            trace([[7,12],[10,12],[10,8],[14,8]], false); ring(7,12,0.85); ring(14,8,0.85); break
        case "pcb":
            rectangle(3,4,14,12); ring(7,12,1.3); ring(13,8,1.3); trace([[8,11],[10,9],[12,9]], false); break
        case "cube":
            trace([[10,2.5],[17,6.5],[17,14],[10,18],[3,14],[3,6.5]], true)
            trace([[3,6.5],[10,10.5],[17,6.5]], false); trace([[10,10.5],[10,18]], false); break
        case "image":
            rectangle(2.5,4,15,12); ring(7,8,1.2); trace([[3,14],[7,11],[10,13],[14,8],[17,11]], false); break
        case "table":
            rectangle(2.5,3.5,15,13); trace([[2.5,8],[17.5,8]], false); trace([[2.5,12],[17.5,12]], false)
            trace([[7.5,8],[7.5,16.5]], false); trace([[12.5,8],[12.5,16.5]], false); break
        case "table-above": case "table-below": case "table-left": case "table-right":
        case "table-deleteRows": case "table-deleteColumns": {
            const vertical = ["table-left", "table-right", "table-deleteColumns"].includes(glyph)
            ctx.translate(10,10); if (vertical) ctx.rotate(-Math.PI / 2); ctx.translate(-10,-10)
            const remove = glyph.startsWith("table-delete")
            const before = ["table-above", "table-right"].includes(glyph)
            const top = remove ? 4 : before ? 8 : 2
            rectangle(3,top,14,10); trace([[3,top+5],[17,top+5]], false); trace([[10,top],[10,top+10]], false)
            if (remove) { trace([[6.5,2],[13.5,17]], false); trace([[13.5,2],[6.5,17]], false) }
            else {
                const mid = before ? 4 : 16
                ctx.lineWidth = 1.65; trace([[7,mid],[13,mid]], false); trace([[10,mid-2.4],[10,mid+2.4]], false)
            }
            break
        }
        case "table-merge": case "table-split":
            rectangle(2.5,4,15,12); trace([[2.5,10],[17.5,10]], false)
            trace([[10,10],[10,16]], false)
            if (glyph === "table-split") { ctx.setLineDash([1.5,2]); trace([[10,4],[10,10]], false); ctx.setLineDash([]) }
            else { trace([[5,7],[8,7]], false); trace([[12,7],[15,7]], false) }
            break
        case "table-border": rectangle(3,3,14,14); trace([[3,10],[17,10]], false); trace([[10,3],[10,17]], false); break
        case "table-vertical":
            trace([[3,3],[17,3]], false); trace([[10,7],[10,17]], false); trace([[6.5,9.5],[10,6],[13.5,9.5]], false); break
        case "table-horizontal":
            trace([[3,4],[17,4]], false); trace([[6,8],[14,8]], false); trace([[3,12],[17,12]], false); trace([[6,16],[14,16]], false); break
        case "grid":
            for (let row of [4,10,16]) for (let column of [4,10,16]) ctx.fillRect(column - 1,row - 1,2,2)
            break
        case "fit":
            trace([[3,8],[3,3],[8,3]], false); trace([[12,3],[17,3],[17,8]], false)
            trace([[17,12],[17,17],[12,17]], false); trace([[8,17],[3,17],[3,12]], false)
            rectangle(7,7,6,6); break
        case "fitSelection":
            rectangle(6,6,8,8)
            trace([[2,6],[2,2],[6,2]], false); trace([[14,2],[18,2],[18,6]], false)
            trace([[18,14],[18,18],[14,18]], false); trace([[6,18],[2,18],[2,14]], false); break
        case "zoomArea":
            ctx.setLineDash([2,2]); rectangle(3,3,13,13); ctx.setLineDash([])
            ring(12,12,3.3); trace([[14.5,14.5],[18,18]], false); break
        case "sync":
            trace([[4,8],[4,6],[16,6],[13,3]], false); trace([[16,6],[13,9]], false)
            trace([[16,12],[16,14],[4,14],[7,17]], false); trace([[4,14],[7,11]], false); break
        case "check":
            trace([[10,2.5],[16.5,5],[16,12],[10,17.5],[4,12],[3.5,5]], true); trace([[7,10],[9,12],[13,7.5]], false); break
        case "tick": trace([[4.5,10],[8,13.5],[15.5,6]], false); break
        case "export":
            trace([[4,10],[4,16],[16,16],[16,10]], false); trace([[10,3],[10,12]], false); trace([[7,9],[10,12],[13,9]], false); break
        case "tree":
            rectangle(3,3,5,4); rectangle(12,8,5,4); rectangle(12,14,5,4)
            trace([[5.5,7],[5.5,16],[12,16]], false); trace([[5.5,10],[12,10]], false); break
        case "search": ring(8.5,8.5,4.5); trace([[12,12],[17,17]], false); break
        case "jump":
            ring(10,10,5.2); ring(10,10,1); trace([[10,2],[10,5]], false); trace([[10,15],[10,18]], false)
            trace([[2,10],[5,10]], false); trace([[15,10],[18,10]], false); break
        case "previous": trace([[12.5,5],[7.5,10],[12.5,15]], false); break
        case "next": trace([[7.5,5],[12.5,10],[7.5,15]], false); break
        case "designators":
            trace([[3,4],[3,12],[4.5,15],[7.5,15],[9,12],[9,4]], false)
            trace([[12,7],[14,5],[17,5],[18,7],[18,9],[15,11],[15,12.5]], false); ring(15,15.6,0.5); break
        case "find":
            trace([[2,4],[17,4]], false); trace([[2,8],[10,8]], false); trace([[2,12],[7,12]], false); trace([[2,16],[7,16]], false)
            ring(12.5,12.5,3.4); trace([[15,15],[18,18]], false); break
        case "similar":
            trace([[7,15],[3,15],[3,3],[13,3]], false); trace([[7,11],[7,6],[16,6]], false)
            ring(12.5,12.5,3.4); trace([[15,15],[18,18]], false); break
        case "zoomIn": ring(8.5,8.5,5.5); trace([[12.5,12.5],[18,18]], false); trace([[5.5,8.5],[11.5,8.5]], false); trace([[8.5,5.5],[8.5,11.5]], false); break
        case "zoomOut": ring(8.5,8.5,5.5); trace([[12.5,12.5],[18,18]], false); trace([[5.5,8.5],[11.5,8.5]], false); break
        case "filter": trace([[3,4],[17,4],[12,10],[12,16],[8,17],[8,10]], true); break
        case "ruler":
            rectangle(2,6,16,8); for (let point of [5,8,11,14]) trace([[point,6],[point,point === 11 ? 11 : 9]], false); break
        case "measure":
            trace([[4,16],[16,4]], false); trace([[3,12],[8,17]], false); trace([[12,3],[17,8]], false)
            trace([[6,14],[4,14],[4,16],[6,16]], false); trace([[14,6],[16,6],[16,4],[14,4]], false); break
        case "align":
            trace([[3,3],[3,17]], false); rectangle(6,4,11,4); rectangle(6,12,7,4); break
        case "distribute":
            trace([[2,4],[2,16]], false); trace([[18,4],[18,16]], false)
            rectangle(5,6,3,8); rectangle(12,6,3,8); break
        case "region":
            ctx.setLineDash([2,2]); rectangle(2.5,3.5,15,13); ctx.setLineDash([])
            rectangle(5.5,6.5,4,6); rectangle(12,6.5,2.8,3.8); break
        case "rules":
            trace([[3,5],[17,5]], false); trace([[3,10],[17,10]], false); trace([[3,15],[17,15]], false)
            ring(7,5,1.5); ring(13,10,1.5); ring(8,15,1.5); break
        case "settings": {
            const points = []
            for (let step = 0; step < 32; ++step) {
                const angle = (step + 0.5) * Math.PI / 16
                const radius = step % 4 < 2 ? 8 : 6.3
                points.push([10 + radius * Math.cos(angle), 10 + radius * Math.sin(angle)])
            }
            trace(points, true); ring(10,10,2.8); break
        }
        case "more": for (let point of [4,10,16]) ring(point,10,0.8); break
        case "divider": trace([[10,3],[10,17]], false); break
        case "spacing":
            trace([[3,5],[3,15]], false); trace([[17,5],[17,15]], false)
            trace([[6,10],[14,10]], false); trace([[8,8],[6,10],[8,12]], false); trace([[12,8],[14,10],[12,12]], false); break
        case "pin": trace([[6,3],[14,3],[13,6],[16,12],[4,12],[7,6]], true); trace([[10,12],[10,18]], false); break
        case "rotate":
            ctx.beginPath(); ctx.arc(10,10,6,Math.PI * -0.85,Math.PI * 0.7); ctx.stroke(); trace([[5,3],[4,8],[9,7]], false); break
        case "flip":
            trace([[10,3],[10,17]], false)
            trace([[3,15],[3,8],[7,15]], true); trace([[17,15],[17,8],[13,15]], true); break
        case "flipView":
            trace([[4,13],[7,7],[13,7],[16,13],[4,13]], true)
            trace([[3,15],[17,15]], false); trace([[8,4],[13,4],[15,6]], false); break
        case "cpl":
            trace([[5,3],[13,3],[17,7],[17,17],[5,17]], true); trace([[13,3],[13,7],[17,7]], false)
            trace([[7,14],[14,14],[14,9]], false); ring(10.5,11,1.2); break
        case "bom": rectangle(4,3,12,14); trace([[7,7],[13,7]], false); trace([[7,10],[13,10]], false); trace([[7,13],[13,13]], false); break
        case "gerber":
            trace([[4,3],[12,3],[16,7],[16,17],[4,17]], true); trace([[12,3],[12,7],[16,7]], false)
            trace([[12.5,10],[8,10],[8,14],[12.5,14],[12.5,12],[11,12]], false); break
        case "pdf":
            trace([[4,3],[12,3],[16,7],[16,17],[4,17]], true); trace([[12,3],[12,7],[16,7]], false)
            trace([[6,13],[9,11],[10,8.5],[11,11],[14,13],[6,13]], false); break
        case "layers":
            trace([[2,7],[10,3],[18,7],[10,11]], true)
            trace([[2,10],[10,14],[18,10]], false); trace([[2,13],[10,17],[18,13]], false); break
        case "eye":
            ctx.beginPath(); ctx.moveTo(2,10); ctx.quadraticCurveTo(10,1,18,10); ctx.quadraticCurveTo(10,19,2,10); ctx.stroke(); ring(10,10,2.1); break
        case "hidden": trace([[3,10],[7,13],[13,13],[17,10]], false); trace([[5,16],[15,4]], false); break
        case "close": trace([[5,5],[15,15]], false); trace([[15,5],[5,15]], false); break
        case "trash":
            trace([[3.5,5.5],[16.5,5.5]], false); trace([[7.5,5.5],[8,3],[12,3],[12.5,5.5]], false)
            trace([[5.5,6],[6.5,17],[13.5,17],[14.5,6]], false)
            trace([[8.5,8],[8.8,14.5]], false); trace([[11.5,8],[11.2,14.5]], false); break
        case "plus": trace([[4,10],[16,10]], false); trace([[10,4],[10,16]], false); break
        case "minus": trace([[4,10],[16,10]], false); break
        case "arrow": trace([[7,5],[12,10],[7,15]], false); break
        case "moveRight": trace([[3,10],[16,10]], false); trace([[11,5],[16,10],[11,15]], false); break
        case "moveLeft": trace([[4,10],[17,10]], false); trace([[9,5],[4,10],[9,15]], false); break
        case "down": trace([[5,8],[10,13],[15,8]], false); break
        case "tabPrev": trace([[12,5],[7,10],[12,15]], false); break
        case "tabNext": trace([[8,5],[13,10],[8,15]], false); break
        case "up": trace([[5,12],[10,7],[15,12]], false); break
        default: rectangle(5,3,10,14); trace([[8,8],[12,8]], false); trace([[8,12],[12,12]], false)
        }
    }
}
