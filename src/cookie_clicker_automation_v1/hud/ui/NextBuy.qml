import QtQuick

// What the bot is saving for, or why it isn't buying.
Rectangle {
    id: root
    readonly property var next: Bot.status.next || null
    readonly property bool off: Bot.settings.buying === "off"
    readonly property bool asking: !off && !!next && next.ask === true

    implicitHeight: column.implicitHeight + 22
    radius: 16
    color: Look.well
    Accessible.role: Accessible.StaticText
    Accessible.name: [title.text, price.text, reason.text].filter(Boolean).join(", ")

    Column {
        id: column
        x: 14
        y: 11
        width: parent.width - 28
        spacing: 6

        Item {
            width: parent.width
            height: 18
            Words {
                id: title
                width: parent.width - price.width - 8
                font.pixelSize: 14
                font.weight: Font.DemiBold
                text: root.off ? "Buying is off" : root.next ? root.next.name : "Working out what to buy"
            }
            Words {
                id: price
                anchors.right: parent.right
                font.pixelSize: 14
                steady: true
                text: !root.off && root.next ? root.next.price_text : ""
            }
        }
        Rectangle {
            opacity: root.off || !root.next ? 0.4 : 1
            width: parent.width
            height: 6
            radius: 3
            color: Look.track
            Rectangle {
                visible: !root.off && !!root.next
                width: Math.max(6, parent.width * Math.max(0, Math.min(1, root.next ? root.next.progress : 0)))
                height: 6
                radius: 3
                color: Look.now.hot
            }
        }
        // The buttons sit beside the reason, so the panel doesn't jump when they appear.
        Item {
            width: parent.width
            implicitHeight: 30  // two lines, so that the panel keeps its height
            Words {
                id: reason
                width: parent.width - (root.asking ? answers.width + 10 : 0)
                wrapMode: Text.Wrap
                maximumLineCount: 2
                quiet: true
                font.pixelSize: 12
                text: root.off ? "You choose everything yourself." : root.next ? root.next.detail : "This takes a moment after the game saves."
            }
            Row {
                id: answers
                visible: root.asking
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                PushButton { text: "Skip"; Accessible.name: "Skip " + root.next?.name; onPressed: Bot.send({ do: "skip", name: root.next.name }) }
                PushButton { text: "Buy"; Accessible.name: "Buy " + root.next?.name; strong: true; onPressed: Bot.send({ do: "buy", name: root.next.name }) }
            }
        }
    }
}
