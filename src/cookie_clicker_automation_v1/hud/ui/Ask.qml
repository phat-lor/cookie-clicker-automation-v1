import QtQuick

// A question over the whole panel. Nothing happens until it is answered, and Escape means no.
FocusScope {
    id: root
    readonly property bool open: Stage.question !== null
    property var question: ({ text: "", yes: "", wild: false })  // stays while it fades
    property Item before: null  // where the keyboard was
    property real corner: 28

    visible: opacity > 0
    opacity: open ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Look.ms(140) } }
    onOpenChanged: {
        if (open) {
            question = Stage.question;
            before = Window.activeFocusItem;
            // Someone at the keyboard lands on the safe answer.
            (before && before.activeFocusOnTab ? no : root).forceActiveFocus();
        } else if (before) {
            before.forceActiveFocus();
        }
    }
    Accessible.role: Accessible.Dialog
    Accessible.name: question.text
    Keys.onEscapePressed: Stage.reply(false)

    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        radius: root.corner - 1
        color: Qt.alpha(Look.now.tint, 0.8)
    }
    MouseArea { anchors.fill: parent; hoverEnabled: true; onWheel: wheel => wheel.accepted = true }

    Rectangle {
        anchors.centerIn: parent
        width: parent.width - 40
        height: column.implicitHeight + 36
        radius: 22
        scale: root.open ? 1 : 0.96
        Behavior on scale { NumberAnimation { duration: Look.ms(180); easing.type: Easing.OutCubic } }
        color: Look.raised
        border.width: root.question.wild ? 1.5 : 1
        border.color: root.question.wild ? Look.wild : Look.film(0.34)
        Column {
            id: column
            x: 18
            y: 18
            width: parent.width - 36
            spacing: 16
            Words {
                width: parent.width
                text: root.question.text
                wrapMode: Text.Wrap
                font.pixelSize: 15
                lineHeight: 1.12
            }
            Flow {
                width: parent.width
                spacing: 8
                layoutDirection: Qt.RightToLeft
                PushButton {
                    text: root.question.yes
                    strong: true
                    accent: root.question.wild ? Look.wild : Look.now.hot
                    accentInk: root.question.wild ? Look.wildInk : Look.now.onHot
                    onPressed: Stage.reply(true)
                }
                PushButton { id: no; text: "Cancel"; onPressed: Stage.reply(false) }
            }
        }
    }
}
