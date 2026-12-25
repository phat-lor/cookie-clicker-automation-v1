import QtQuick

// One-off actions side by side. One that can't be done now takes a line of its own, with the reason.
Flow {
    id: root
    required property var features
    property bool told: false
    spacing: 6
    topPadding: 4
    bottomPadding: 6

    Repeater {
        model: root.features
        Item {
            id: cell
            required property var modelData
            readonly property bool wild: modelData.tier === "blatant"
            readonly property string why: Bot.reasons[modelData.id] || ""
            readonly property string reason: root.told ? "" : why
            // Known without asking the game
            readonly property string barred: !Bot.inside ? "The game isn't connected."
                : wild && !Bot.blatant ? "Switch on blatant mode first." : ""

            function go() {
                Stage.expectAnswer();
                Bot.act(modelData);
            }

            width: reason ? root.width : button.width
            height: reason ? button.height + because.implicitHeight + 3 : button.height
            PushButton {
                id: button
                width: Math.min(root.width, implicitWidth)
                text: cell.modelData.label
                usable: !cell.why && !cell.barred
                Hint { text: [cell.modelData.help, cell.barred].filter(Boolean).join(" ") }
                onPressed: {
                    if (cell.modelData.confirm)
                        Stage.ask(cell.modelData.confirm, cell.modelData.label, cell.go, cell.wild);
                    else
                        cell.go();
                }
            }
            Words {
                id: because
                visible: cell.reason !== ""
                x: 12
                y: button.height + 3
                width: parent.width - 12
                text: cell.reason
                wrapMode: Text.Wrap
                maximumLineCount: 2
                quiet: true
                font.pixelSize: 12
            }
        }
    }
}
