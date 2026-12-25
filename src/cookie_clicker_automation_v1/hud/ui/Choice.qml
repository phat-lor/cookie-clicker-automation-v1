import QtQuick

// One of a few options, side by side. `options` is a list of { value, label }.
Rectangle {
    id: root
    property var options: []
    property var value
    property string name  // for screen readers
    property bool usable: true
    property bool nested: false  // it lies on a control already, so it only gets an outline
    readonly property int at: options.findIndex(o => o.value === value)
    signal chosen(var value)

    // The width at which every label fits
    readonly property real natural: 6 + options.length * Math.max(...options.map(o => meter.advanceWidth(o.label)), 0) + options.length * 18
    FontMetrics { id: meter; font.family: Look.plain; font.pixelSize: 13; font.weight: Font.DemiBold }

    function pick(value) {
        if (usable && value !== root.value)
            chosen(value);
    }
    function move(way) {
        const to = Math.max(0, Math.min(options.length - 1, at + way));
        if (options.length)
            pick(options[to].value);
    }

    implicitWidth: natural
    implicitHeight: 34
    radius: height / 2
    color: nested ? "transparent" : Look.well
    border.width: nested ? 1 : 0
    border.color: Look.edge
    opacity: usable ? 1 : Look.dim
    activeFocusOnTab: true
    Accessible.role: Accessible.ComboBox
    Accessible.name: name + ": " + (at >= 0 ? options[at].label : "your own mix")
    Keys.onLeftPressed: move(-1)
    Keys.onRightPressed: move(1)
    Focus { on: root }

    // The chosen option is a drop of glass that slides between places. With nothing chosen it fades where it was.
    Rectangle {
        id: drop
        property int last: 0
        readonly property int place: root.at >= 0 ? root.at : last
        onPlaceChanged: last = place
        opacity: root.at >= 0 ? 1 : 0
        visible: opacity > 0
        x: 3 + place * width
        y: 3
        width: (root.width - 6) / Math.max(1, root.options.length)
        height: root.height - 6
        radius: height / 2
        color: Look.raised
        border.width: 1
        border.color: Look.film(0.34)
        Behavior on opacity { NumberAnimation { duration: Look.ms(160) } }
        Behavior on x {
            enabled: drop.visible
            NumberAnimation { duration: Look.ms(220); easing.type: Easing.OutBack; easing.overshoot: 0.8 }
        }
    }
    Row {
        anchors.fill: parent
        anchors.margins: 3
        Repeater {
            model: root.options
            Item {
                id: option
                required property var modelData
                required property int index
                width: parent.width / root.options.length
                height: parent.height
                Words {
                    anchors.centerIn: parent
                    width: Math.min(implicitWidth, parent.width - 6)
                    text: option.modelData.label
                    quiet: option.index !== root.at && !area.containsMouse
                    font.weight: option.index === root.at ? Font.DemiBold : Font.Medium
                }
                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: root.usable ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: root.pick(option.modelData.value)
                }
            }
        }
    }
}
