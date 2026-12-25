import QtQuick

// A named choice. A few short options stand side by side; more of them unfold when it is pressed.
Item {
    id: root
    property string text
    property var options: []
    property var value
    property bool locked: reason !== ""  // it can't be used right now
    property string reason  // and this is why
    signal chosen(var value)

    readonly property bool few: options.length < 5 && side.natural <= width
    readonly property bool besides: few && measure.advanceWidth + 16 + side.natural <= width && !reason
    readonly property var now: options.find(o => o.value === value) || ({ label: "Choose" })
    property bool open: false
    onOpenChanged: if (open) Qt.callLater(Stage.reveal, root)

    implicitHeight: besides ? 38 : few ? name.height + 44 : Math.max(32, name.height + 8) + (open ? list.implicitHeight + 8 : 0)

    TextMetrics { id: measure; font.family: Look.plain; font.pixelSize: 13; text: root.text }
    Named {
        id: name
        y: root.besides ? (38 - height) / 2 : root.few ? 4 : Math.max(4, (32 - height) / 2)
        width: root.few ? (root.besides ? measure.advanceWidth + 4 : parent.width) : parent.width - current.width - 10
        text: root.text
        reason: root.reason
        dim: root.locked
    }
    Choice {
        id: side
        nested: true
        visible: root.few
        anchors.right: parent.right
        y: root.besides ? 3 : name.height + 8
        width: root.besides ? natural : parent.width
        implicitHeight: 32
        name: root.text
        options: root.options
        value: root.value
        usable: !root.locked
        onChosen: value => root.chosen(value)
    }
    Rectangle {
        id: current
        visible: !root.few
        anchors.right: parent.right
        y: 2
        width: Math.min(root.width - Math.min(measure.advanceWidth, root.width * 0.4) - 12, label.implicitWidth + 36)
        height: 28
        radius: 14
        color: press.containsMouse ? Look.raised : Look.well
        border.width: 1
        border.color: Look.edge
        opacity: root.locked ? Look.dim : 1
        activeFocusOnTab: visible
        Accessible.role: Accessible.ComboBox
        Accessible.name: root.text + ": " + root.now.label
        Accessible.onPressAction: flip()
        function flip() {
            if (!root.locked)
                root.open = !root.open;
        }
        function move(way) {
            const to = Math.max(0, Math.min(root.options.length - 1, root.options.indexOf(root.now) + way));
            if (!root.locked && root.options[to] !== root.now)
                root.chosen(root.options[to].value);
        }
        Keys.onSpacePressed: flip()
        Keys.onReturnPressed: flip()
        Keys.onEnterPressed: flip()
        Keys.onLeftPressed: move(-1)
        Keys.onRightPressed: move(1)
        Keys.onEscapePressed: event => { event.accepted = root.open; root.open = false; }
        Words {
            id: label
            x: 12
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - 34
            text: root.now.label
            font.weight: Font.DemiBold
        }
        Glyph {
            anchors.right: parent.right
            anchors.rightMargin: 8
            anchors.verticalCenter: parent.verticalCenter
            width: 12
            height: 12
            name: "more"
            rotation: root.open ? 270 : 90
            Behavior on rotation { NumberAnimation { duration: Look.ms(160); easing.type: Easing.OutCubic } }
        }
        MouseArea { id: press; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: current.flip() }
        Focus { on: current }
    }
    Flow {
        id: list
        visible: !root.few && root.open
        y: Math.max(32, name.height + 8) + 2
        width: parent.width
        spacing: 5
        Repeater {
            model: root.few ? [] : root.options
            PushButton {
                required property var modelData
                text: modelData.label
                chosen: modelData.value === root.value
                onPressed: root.chosen(modelData.value)
            }
        }
    }
}
