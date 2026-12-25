import QtQuick

Rectangle {
    id: root
    property string text
    property string glyph  // a drawing in front of the words
    property bool strong: false
    property bool chosen: false
    property bool usable: true
    property int size: 13  // of the letters
    property bool roomy: size > 12
    property color accent: Look.now.hot
    property color accentInk: Look.now.onHot
    signal pressed

    function press() {
        if (usable)
            pressed();
    }

    implicitWidth: row.implicitWidth + (roomy ? 24 : 20)
    implicitHeight: 28
    radius: height / 2
    color: strong ? accent : chosen || (area.containsMouse && usable) ? Look.raised : Look.well
    opacity: usable ? 1 : Look.dim
    scale: area.pressed && usable ? 0.95 : 1
    border.width: strong ? 0 : chosen ? 1.5 : 1
    border.color: chosen ? Look.film(0.6) : Look.edge
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: text
    Accessible.onPressAction: press()
    Keys.onSpacePressed: press()
    Keys.onReturnPressed: press()
    Keys.onEnterPressed: press()
    Behavior on scale { NumberAnimation { duration: Look.ms(110); easing.type: Easing.OutCubic } }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 5
        Glyph {
            visible: root.glyph !== ""
            anchors.verticalCenter: parent.verticalCenter
            name: root.glyph
            width: 14
            height: 14
            color: words.color
        }
        Words {
            id: words
            text: root.text
            color: root.strong ? root.accentInk : Look.now.ink
            font.pixelSize: root.size
            font.weight: Font.DemiBold
            elide: Text.ElideNone
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: root.usable ? Qt.PointingHandCursor : Qt.ArrowCursor
        onClicked: root.press()
    }
    Focus { on: root }
}
