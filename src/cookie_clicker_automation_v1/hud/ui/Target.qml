import QtQuick

// One thing the bot can click for you: picture, name, tally. Press to switch it on or off.
Rectangle {
    id: root
    property string text
    property string full: text  // the whole name, for screen readers
    property string setting
    property string kind
    property alias picture: art.source
    property alias part: art.sourceClipRect
    readonly property bool on: Bot.settings[setting] === true
    readonly property int tally: Bot.status.counts[kind] || 0
    function flip() { Bot.set(setting, !on); }

    implicitHeight: 46
    radius: 14
    color: on ? Look.raised : area.containsMouse ? Look.well : "transparent"
    border.width: 1
    border.color: Look.edge
    activeFocusOnTab: true
    Accessible.role: Accessible.CheckBox
    Accessible.name: full
    Accessible.checked: on
    Accessible.onPressAction: flip()
    Keys.onSpacePressed: flip()
    Keys.onReturnPressed: flip()
    Focus { on: root }

    Image {
        id: art
        x: 5
        anchors.verticalCenter: parent.verticalCenter
        width: 26
        height: 26
        fillMode: Image.PreserveAspectFit
        smooth: true
        mipmap: true
        opacity: root.on ? 1 : 0.4
    }
    Words {
        x: 34
        y: 7
        font.pixelSize: 12
        width: parent.width - 36
        text: root.text
        quiet: !root.on
    }
    Words {
        x: 34
        y: 24
        width: parent.width - 36
        text: !root.on ? "Off" : root.tally ? root.tally.toLocaleString(Qt.locale("en_US"), "f", 0) : "On"
        quiet: !root.on
        font.pixelSize: 11
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: root.flip()
    }
}
