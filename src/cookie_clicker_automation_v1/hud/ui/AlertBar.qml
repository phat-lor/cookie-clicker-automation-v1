import QtQuick

// The latest alert, in full, above the tabs. It covers the help line or the events, so nothing else has to move.
Rectangle {
    id: root
    property bool usable: true
    property string text  // the last one stays while the bar fades
    implicitHeight: Math.max(55, words.implicitHeight + 18)
    radius: 18
    color: Qt.alpha(Look.now.hot, Look.now.dark ? 0.24 : 0.36)
    border.width: 1
    border.color: Qt.alpha(Look.now.hot, 0.85)
    visible: opacity > 0 && usable
    opacity: Stage.alert ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Look.ms(160) } }
    Accessible.role: Accessible.AlertMessage
    Accessible.name: text
    Connections {
        target: Stage
        function onAlertChanged() { if (Stage.alert) root.text = Stage.alert; }
    }

    Glyph {
        x: 12
        anchors.verticalCenter: parent.verticalCenter
        width: 17
        height: 17
        name: "bell"
        pen: 1.7
    }
    Words {
        id: words
        x: 37
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width - x - 38
        text: root.text
        wrapMode: Text.Wrap
        font.weight: Font.DemiBold
    }
    RoundButton {
        anchors.right: parent.right
        anchors.rightMargin: 7
        anchors.verticalCenter: parent.verticalCenter
        text: "Put away"
        glyph: "close"
        onPressed: Stage.putAway()
    }
}
