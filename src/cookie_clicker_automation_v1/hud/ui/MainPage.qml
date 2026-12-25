import QtQuick

// The calm page: pace, what is being saved for, what gets clicked, and what happened lately.
Column {
    id: root
    signal shrink
    spacing: 12

    readonly property var presets: [
        { value: "cozy", label: "Cozy", rate: 5, buying: "ask" },
        { value: "balanced", label: "Balanced", rate: 10, buying: "auto" },
        { value: "full", label: "Fast", rate: 40, buying: "auto" }
    ]
    readonly property var reminder: Bot.status.reminder || null
    readonly property bool outdated: Bot.status.outdated === true && !Bot.gone
    readonly property bool noted: outdated || reminder !== null  // also while another page shows, which has the same height
    readonly property string pinned: Stage.pins.filter(id => Bot.cards[id]).join("\n")  // those that are there right now

    Item {
        width: parent.width
        height: dial.height
        Dial { id: dial }
        Column {
            x: dial.width + 14
            width: parent.width - x
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: 4
            spacing: 3
            Text {
                textFormat: Text.PlainText
                width: parent.width
                text: Bot.headline
                Accessible.role: Accessible.Heading
                Accessible.name: text
                color: Look.now.ink
                font.family: Look.plain
                font.weight: Font.Bold
                font.pixelSize: 26
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: 16
            }
            Words {
                width: parent.width
                wrapMode: Text.Wrap
                steady: true
                Accessible.role: Accessible.StaticText
                Accessible.name: text
                text: {
                    switch (Bot.status.state) {
                    case "paused": return "Press the cookie to start.";
                    case "yielding": return "It carries on when you stop using the mouse.";
                    case "no window": return "Waiting for Cookie Clicker.";
                    case "no cookie": return "The big cookie is hidden.";
                    case "ascending": return "It carries on once you're back.";
                    case "asleep": return "Press “Click here” in the game to wake it up.";
                    case "veil": return "It won't click while your Shimmering veil is on.";
                    case "neverclick": return "A few clicks would cost you Neverclick in this run.";
                    default:
                        if (Bot.settings.big_cookie === false)
                            return "Not clicking the big cookie.";
                        return dial.pace + (dial.pace === 1 ? " click a second" : " clicks a second");
                    }
                }
            }
            Words {
                width: parent.width
                quiet: true
                steady: true
                visible: Bot.status.bank != null
                id: bank
                readonly property string amount: Bot.status.bank_text || "0"
                Accessible.role: Accessible.StaticText
                Accessible.name: amount + " cookies in the bank"
                TextMetrics { id: whole; font: bank.font; text: bank.amount + " cookies" }
                text: whole.advanceWidth < bank.width ? whole.text : bank.amount
                fontSizeMode: Text.HorizontalFit  // for the longest names of numbers
                minimumPixelSize: 10
            }
            Words {
                width: parent.width
                quiet: true
                font.pixelSize: 12
                visible: Bot.status.hidden === true && Bot.status.state === "running"
                text: "In the background"
            }
        }
        // Names appear to the left of these, so they stand in the free corner.
        Row {
            id: corner
            anchors.right: parent.right
            anchors.rightMargin: -8
            y: -8
            RoundButton { id: smaller; text: "Shrink"; glyph: "shrink"; onPressed: root.shrink() }
            RoundButton {
                id: leave
                text: "Quit"
                glyph: "quit"
                onPressed: Stage.ask("Stop the bot and close this panel? The game keeps running.", "Quit", () => Bot.send({ do: "quit" }))
            }
        }
        Words {
            anchors.right: corner.left
            anchors.rightMargin: 4
            anchors.verticalCenter: corner.verticalCenter
            visible: smaller.named || leave.named
            text: leave.named ? leave.text : smaller.text
            font.pixelSize: 12
        }
    }

    Choice {
        width: parent.width
        name: "Pace"
        options: root.presets
        value: (root.presets.find(p => p.rate === dial.pace && [p.buying, "off"].includes(Bot.settings.buying)) || {}).value
        onChosen: value => {
            const p = root.presets.find(p => p.value === value);
            Bot.setAll(Bot.settings.buying === "off" ? { rate: p.rate } : { rate: p.rate, buying: p.buying });
        }
    }

    NextBuy {
        id: next
        width: parent.width
        visible: !Bot.gone
    }
    Connect {
        width: parent.width
        visible: Bot.gone
        least: next.implicitHeight
    }

    Grid {
        id: targets
        width: parent.width
        columns: 3
        spacing: 6
        readonly property real cell: (width - spacing * 2) / 3
        Target { width: targets.cell; text: "Golden"; full: "Golden cookies"; setting: "golden"; kind: "golden cookie"; picture: Look.picture("goldCookie.png") }
        Target { width: targets.cell; text: "Reindeer"; setting: "reindeer"; kind: "reindeer"; picture: Look.picture("frostedReindeer.png") }
        Target { width: targets.cell; text: "Presents"; full: "Santa presents"; setting: "presents"; kind: "present"; picture: Look.picture("icons.png"); part: Qt.rect(16 * 48, 9 * 48, 48, 48) }
        Target { width: targets.cell; text: "Wrath"; full: "Wrath cookies"; setting: "wrath"; kind: "wrath cookie"; picture: Look.picture("wrathCookie.png") }
        Target { width: targets.cell; text: "Fortunes"; full: "Fortunes in the news"; setting: "fortunes"; kind: "fortune"; picture: Look.picture("icons.png"); part: Qt.rect(29 * 48, 8 * 48, 48, 48) }
        Target { width: targets.cell; text: "Lumps"; full: "Ripe sugar lumps"; setting: "lumps"; kind: "lump"; picture: Look.picture("icons.png"); part: Qt.rect(29 * 48, 14 * 48, 48, 48) }
    }

    // One place for messages. What needs an answer comes first, then pinned cards, then what happened lately.
    Item {
        width: parent.width
        visible: height > 0
        implicitHeight: root.noted ? Math.max(notes.implicitHeight, 55) : Bot.settings.hud_events === false ? pins.implicitHeight : 55
        opacity: Stage.alert ? 0 : 1  // an alert stands here for now
        enabled: !Stage.alert
        Column {
            id: notes
            width: parent.width
            spacing: 8
            visible: root.noted
            Connect {
                width: parent.width
                visible: root.outdated
            }
            Notice {
                width: parent.width
                visible: root.reminder !== null
                text: root.reminder ? root.reminder.text : ""
                action: "Dismiss"
                onActed: Bot.send({ do: "dismiss", id: root.reminder.id })
            }
        }
        Column {
            id: pins
            width: parent.width
            spacing: 2
            visible: !root.noted
            Repeater {
                model: root.pinned ? root.pinned.split("\n") : []
                PinLine {
                    required property string modelData
                    cardId: modelData
                    width: pins.width
                }
            }
        }
        EventList {
            id: events
            y: pins.implicitHeight ? pins.implicitHeight + 2 : 0
            width: parent.width
            visible: !root.noted && Bot.settings.hud_events !== false && most > 0
            most: 3 - (root.pinned ? root.pinned.split("\n").length : 0)
        }
        Words {
            y: events.y
            visible: events.visible && events.count === 0
            text: "What happens shows up here."
            quiet: true
            font.pixelSize: 12
        }
    }
}
