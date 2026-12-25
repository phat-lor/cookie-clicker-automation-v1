import QtQuick

// Restore points: copies of the game to go back to.
Column {
    id: root
    spacing: 6
    leftPadding: 14
    rightPadding: 14
    bottomPadding: 10
    readonly property real room: width - 28

    PushButton {
        text: keeping.running ? "Storing" : "Store a restore point"
        usable: Bot.inside
        onPressed: {
            keeping.restart();
            Stage.expectAnswer();
            Bot.send({ do: "vault", what: "keep" });
        }
        Hint { text: Bot.inside ? "Stores your game as it is now, to go back to later. There is room for eight, and your own stay the longest." : "The game isn't connected." }
        Timer { id: keeping; interval: 1500 }
    }
    Words {
        visible: Bot.vault.length === 0
        width: root.room
        text: "None yet. Store one before you try something bold."
        wrapMode: Text.Wrap
        quiet: true
        font.pixelSize: 12
    }
    Words {
        visible: Bot.sandbox && Bot.vault.length > 0
        width: root.room
        text: "You are on a copy now, so going back only changes the copy."
        wrapMode: Text.Wrap
        font.pixelSize: 12
    }
    Repeater {
        model: Bot.vault
        Item {
            id: point
            required property var modelData
            readonly property string cookies: modelData.cookies_text ? modelData.cookies_text + " cookies" : ""
            readonly property string when: modelData.time_text.charAt(0).toLowerCase() + modelData.time_text.slice(1)
            readonly property string name: modelData.label || "Restore point"
            width: root.room
            height: 36
            Words {
                y: 2
                width: parent.width - back.width - 10
                text: point.name
            }
            Words {
                y: 19
                width: parent.width - back.width - 10
                text: [point.modelData.time_text, point.modelData.cookies_text].filter(Boolean).join(", ")
                quiet: true
                font.pixelSize: 12
            }
            PushButton {
                id: back
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: "Go back"
                usable: Bot.inside
                Accessible.name: "Go back to " + point.name
                onPressed: Stage.ask("Go back to “" + point.name + "”? It is from " + point.when
                                     + (point.cookies ? ", with " + point.cookies : "") + ". Your game as it is now is stored first.",
                                     "Go back", () => {
                    Stage.expectAnswer();
                    Bot.send({ do: "vault", what: "restore", id: point.modelData.id });
                })
            }
        }
    }
}
