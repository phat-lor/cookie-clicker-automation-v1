import QtQuick

// A pinned insight card as one line on the main page. Pressing it opens the insight page.
Item {
    id: root
    required property string cardId
    readonly property var card: Bot.cards[cardId] || ({ label: "", value: "" })
    readonly property color tone: Look.tone(card.tone)
    readonly property bool counts: card.until != null

    implicitHeight: 17
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: [card.label, card.value, clock.text].filter(Boolean).join(", ")
    Accessible.onPressAction: Stage.go("insight")
    Keys.onSpacePressed: Stage.go("insight")
    Keys.onReturnPressed: Stage.go("insight")
    Keys.onEnterPressed: Stage.go("insight")
    Focus { on: root; anchors.margins: -2; radius: 7 }

    Glyph {
        y: 2
        width: 12
        height: 12
        name: root.card.tone || "pin"
        color: root.card.tone ? root.tone : Look.now.soft
        pen: 1.7
    }
    Words {
        x: 18
        width: Math.min(implicitWidth, value.x - x - 8)
        text: root.card.label || ""
        font.pixelSize: 12
        quiet: !area.containsMouse
    }
    Words {
        id: value
        x: root.width - width - (root.counts ? clock.width + 6 : 0)
        width: Math.min(implicitWidth, root.width * 0.62)
        text: String(root.card.value ?? "")
        font.pixelSize: 12
        font.weight: Font.DemiBold
        steady: true
    }
    Words {
        id: clock
        visible: root.counts
        anchors.right: parent.right
        text: root.counts ? Bot.clock(root.card) : ""
        color: root.card.tone ? root.tone : Look.now.soft
        font.pixelSize: 12
        steady: true
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: Stage.go("insight")
    }
}
