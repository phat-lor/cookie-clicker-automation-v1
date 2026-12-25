import QtQuick
import QtQuick.Shapes

// Cookies per second over the last hour, one point a minute, drawn from zero.
Rectangle {
    id: root
    property var values: []
    property string latest
    readonly property bool enough: values.length > 2
    readonly property var points: spread(values.map(Number), chart.width - 8, chart.height - 6)
    readonly property string line: smooth(points)
    readonly property var tip: points[points.length - 1] || ({ x: 0, y: 0 })

    function spread(list, width, height) {
        if (list.length < 3)
            return [];
        const top = Math.max(...list, 1e-9);
        return list.map((v, i) => ({ x: i * width / (list.length - 1), y: 4 + (height - 4) * (1 - Math.max(0, v) / top) }));
    }

    // Curves through every point without ever swinging past one.
    function smooth(p) {
        if (!p.length)
            return "";
        const slope = [], bend = [];
        for (let i = 0; i < p.length - 1; i++)
            slope.push((p[i + 1].y - p[i].y) / (p[i + 1].x - p[i].x));
        for (let i = 0; i < p.length; i++) {
            const a = slope[i - 1] ?? slope[0], b = slope[i] ?? slope[slope.length - 1];
            bend.push(a * b <= 0 ? 0 : 2 * a * b / (a + b));
        }
        let path = `M ${p[0].x} ${p[0].y}`;
        for (let i = 1; i < p.length; i++) {
            const third = (p[i].x - p[i - 1].x) / 3;
            path += ` C ${p[i - 1].x + third} ${p[i - 1].y + bend[i - 1] * third} ${p[i].x - third} ${p[i].y - bend[i] * third} ${p[i].x} ${p[i].y}`;
        }
        return path;
    }

    implicitHeight: 128
    radius: 16
    color: Look.well
    Accessible.role: Accessible.Chart
    Accessible.name: "Cookies per second, now " + latest

    Words { x: 14; y: 10; text: "Cookies per second"; quiet: true; font.pixelSize: 12 }
    Words { anchors.right: parent.right; anchors.rightMargin: 14; y: 9; text: root.latest; font.weight: Font.DemiBold }

    Item {
        id: chart
        x: 14
        y: 34
        width: parent.width - 28
        height: 62
        Rectangle { y: parent.height - 1; width: parent.width; height: 1; color: Look.track }
        Shape {
            anchors.fill: parent
            visible: root.enough
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: "transparent"
                strokeWidth: -1
                fillColor: Qt.alpha(Look.now.hot, 0.16)
                PathSvg {
                    path: root.enough ? root.line + ` L ${root.tip.x} ${chart.height - 1} L 0 ${chart.height - 1} Z` : ""
                }
            }
            ShapePath {
                strokeColor: Look.now.hot
                strokeWidth: 2
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                fillColor: "transparent"
                PathSvg { path: root.line }
            }
        }
        Rectangle {
            visible: root.enough
            x: root.tip.x - 4
            y: root.tip.y - 4
            width: 8
            height: 8
            radius: 4
            color: Look.now.ink
        }
        Words {
            visible: !root.enough
            anchors.fill: parent
            anchors.bottomMargin: 8
            verticalAlignment: Text.AlignBottom
            wrapMode: Text.Wrap
            quiet: true
            font.pixelSize: 12
            text: "The line appears after a few minutes of play."
        }
    }
    Words { visible: root.enough; x: 14; y: 102; quiet: true; font.pixelSize: 11; text: root.values.length + " min ago" }
    Words { visible: root.enough; anchors.right: parent.right; anchors.rightMargin: 14; y: 102; quiet: true; font.pixelSize: 11; text: "Now" }
}
