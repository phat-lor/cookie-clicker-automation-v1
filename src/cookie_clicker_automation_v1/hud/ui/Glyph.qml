import QtQuick
import QtQuick.Shapes

// One of the line drawings in Look.
Item {
    id: root
    property string name
    property color color: Look.now.ink
    property real pen: 1.5
    readonly property var drawing: Look.glyphs[name] || ({ line: "" })
    implicitWidth: 20
    implicitHeight: 20

    Shape {
        width: 20
        height: 20
        scale: root.width / 20
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: root.color
            strokeWidth: root.pen * 20 / Math.max(1, root.width)
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: root.drawing.line }
        }
        ShapePath {
            strokeColor: root.drawing.dots ? root.color : "transparent"
            strokeWidth: 2
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathSvg { path: root.drawing.dots || "" }
        }
    }
}
