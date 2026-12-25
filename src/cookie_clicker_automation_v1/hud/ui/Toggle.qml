import QtQuick

// A labelled on/off switch, bound to one of the bot's settings or to `on` and `flipped`.
Item {
    id: root
    property string text
    property alias loud: words.loud  // a name that leads the ones below it
    property string setting
    property bool on: Bot.settings[setting] === true
    property bool locked: reason !== ""  // it can't be used right now
    property string reason  // and this is why
    property string note  // a few more words about what it does
    property color accent: Look.now.hot
    signal flipped(bool on)

    function flip() {
        if (locked)
            return;
        if (setting)
            Bot.set(setting, !on);
        else
            flipped(!on);
    }

    implicitHeight: Math.max(32, words.implicitHeight + 10)
    activeFocusOnTab: true
    Accessible.role: Accessible.CheckBox
    Accessible.name: text
    Accessible.description: reason || note
    Accessible.checked: on
    Accessible.onPressAction: flip()
    Keys.onSpacePressed: flip()
    Keys.onReturnPressed: flip()
    Keys.onEnterPressed: flip()
    Focus { on: root }

    Named {
        id: words
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width - 54
        text: root.text
        reason: root.reason || root.note
        dim: root.locked
    }
    Rectangle {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        width: 44
        height: 24
        radius: 12
        opacity: root.locked ? Look.dim : 1
        color: root.on ? root.accent : Look.track
        border.width: 1
        border.color: Look.edge
        Behavior on color { ColorAnimation { duration: Look.ms(140) } }
        Rectangle {
            x: root.on ? parent.width - width - 2 : 2
            y: 2
            width: 25
            height: 20
            radius: 10
            color: "#ffffff"
            Behavior on x { NumberAnimation { duration: Look.ms(200); easing.type: Easing.OutBack; easing.overshoot: 0.9 } }
        }
    }
    MouseArea {
        anchors.fill: parent
        cursorShape: root.locked ? Qt.ArrowCursor : Qt.PointingHandCursor
        onClicked: root.flip()
    }
}
