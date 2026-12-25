import QtQuick

// A short message with one thing to do about it.
Rectangle {
    id: root
    property string text
    property alias action: button.text
    property alias strong: button.strong
    property real least: 0  // height to keep even if the message is short
    signal acted
    readonly property bool acts: action !== ""  // not whether the button shows: heights must not change with the page

    implicitHeight: Math.max(least, words.implicitHeight + 22, root.acts ? button.height + 18 : 0)
    radius: 16
    color: Look.well
    Accessible.role: Accessible.AlertMessage
    Accessible.name: text

    Words {
        id: words
        x: 14
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width - 28 - (root.acts ? button.width + 7 : 0)
        text: root.text
        wrapMode: Text.Wrap
        maximumLineCount: 5
    }
    PushButton {
        id: button
        visible: root.acts
        anchors.right: parent.right
        anchors.rightMargin: 11
        anchors.verticalCenter: parent.verticalCenter
        onPressed: root.acted()
    }
}
