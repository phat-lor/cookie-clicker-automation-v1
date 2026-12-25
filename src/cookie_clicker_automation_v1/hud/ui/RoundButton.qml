import QtQuick

// A small drawing to press. Its name appears beside it while it is pointed at or focused.
Rectangle {
    id: root
    property string text
    property string glyph
    signal pressed

    implicitWidth: 26
    implicitHeight: 26
    radius: height / 2
    color: area.containsMouse ? Look.raised : "transparent"
    scale: area.pressed ? 0.92 : 1
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: pressed()
    Keys.onSpacePressed: pressed()
    Keys.onReturnPressed: pressed()
    Keys.onEnterPressed: pressed()
    readonly property bool named: area.containsMouse || activeFocus
    Behavior on scale { NumberAnimation { duration: Look.ms(110); easing.type: Easing.OutCubic } }

    Glyph {
        anchors.centerIn: parent
        width: 16
        height: 16
        name: root.glyph
        color: area.containsMouse ? Look.now.ink : Look.now.soft
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.pressed()
    }
    Focus { on: root }
}
