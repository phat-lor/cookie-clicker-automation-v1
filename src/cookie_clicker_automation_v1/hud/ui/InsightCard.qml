import QtQuick

// One fact about the game: its name, its value, and how far along it is or how long it still takes.
// Pressing it pins it to the main page, or takes it off again.
Rectangle {
    id: root
    required property string cardId
    property bool indented: false  // others in the group have a sign in front
    readonly property var card: Bot.cards[cardId] || ({ label: "", value: "" })
    readonly property color tone: Look.tone(card.tone)
    readonly property bool bar: card.progress != null
    readonly property bool counts: card.until != null
    readonly property bool pinned: Stage.pins.includes(cardId)
    readonly property bool full: !pinned && Stage.pins.length >= Stage.mostPins
    // Name and value share a line if both fit. The time always follows the value, because they read as one.
    readonly property real told: value.implicitWidth + (counts ? clock.implicitWidth + 7 : 0)
    readonly property bool oneLine: name.x + name.implicitWidth + 20 + told <= width - 28

    function press() {
        if (!full)
            Stage.pin(cardId);
    }

    height: (oneLine ? 20 : 22 + value.implicitHeight) + (bar ? 7 : 0) + 12
    radius: 9
    color: area.containsMouse ? Look.film(0.05) : "transparent"
    activeFocusOnTab: true
    Accessible.role: Accessible.CheckBox
    Accessible.name: [card.label, card.value, clock.text].filter(Boolean).join(", ")
    Accessible.description: (card.help || "") + (pinned ? " Pinned to the Play page." : "")
    Accessible.checked: pinned
    Accessible.onPressAction: press()
    Keys.onSpacePressed: press()
    Keys.onReturnPressed: press()
    Keys.onEnterPressed: press()
    Hint { text: root.card.help || ""; over: area.containsMouse }
    Focus { on: root; anchors.margins: -1 }

    Glyph {
        visible: !!root.card.tone
        x: 14
        y: 9
        width: 13
        height: 13
        name: root.card.tone || ""
        color: root.tone
        pen: 1.8
    }
    Words {
        id: name
        x: root.indented ? 33 : 14
        y: 7
        width: Math.min(implicitWidth, root.width - x - 34)
        text: root.card.label || ""
        quiet: true
    }
    Glyph {
        visible: root.pinned || area.containsMouse || root.activeFocus
        x: name.x + name.width + 4
        y: 8
        width: 14
        height: 14
        name: "pin"
        color: Look.now.ink
        opacity: root.pinned ? 1 : root.full ? 0.25 : 0.55
        pen: root.pinned ? 2 : 1.4
    }
    Words {
        id: value
        x: root.oneLine ? root.width - 14 - root.told : name.x
        y: root.oneLine ? 7 : 25
        width: Math.min(implicitWidth, root.width - x - 14 - (root.counts ? clock.width + 7 : 0))
        text: String(root.card.value ?? "")
        wrapMode: root.oneLine ? Text.NoWrap : Text.Wrap
        maximumLineCount: 2
        steady: true
        font.weight: Font.DemiBold
    }
    Words {
        id: clock
        visible: root.counts
        x: value.x + value.width + 7
        y: value.y
        steady: true
        color: root.card.tone ? root.tone : Look.now.soft
        text: root.counts ? Bot.clock(root.card) : ""
    }
    Rectangle {
        visible: root.bar
        x: name.x
        y: root.height - 9
        width: root.width - x - 14
        height: 3
        radius: 1.5
        color: Look.track
        Rectangle {
            width: Math.max(3, parent.width * Math.max(0, Math.min(1, root.card.progress || 0)))
            height: 3
            radius: 1.5
            color: root.card.tone ? root.tone : Look.now.hot
        }
    }
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: root.full ? Qt.ArrowCursor : Qt.PointingHandCursor
        onClicked: root.press()
    }
}
