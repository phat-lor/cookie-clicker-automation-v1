import QtQuick

// The foot of the panel: the way between pages, and next to it the one button that stops everything.
Item {
    id: root
    readonly property var tabs: [
        { page: "main", label: "Play" },
        { page: "suite", label: "Suite" },
        { page: "insight", label: "Insight" },
        { page: "session", label: "Session" },
        { page: "settings", label: "Settings" }
    ]
    readonly property int at: tabs.findIndex(tab => tab.page === Stage.page)
    // How much of the suite is making decisions right now
    readonly property int busy: Bot.catalogue.items.filter(item => item.type === "toggle" && item.tier !== "blatant"
                                                           && Bot.extra(item) === true && !Bot.reasons[item.id]).length

    function move(way) {
        const to = Math.max(0, Math.min(tabs.length - 1, at + way));
        if (to !== at)
            Stage.go(tabs[to].page);
    }

    implicitHeight: 46

    Rectangle {
        id: bar
        // Every word gets the same room beside it, so longer ones get wider tabs.
        readonly property var words: root.tabs.map(tab => meter.advanceWidth(tab.label))
        readonly property real spare: (width - 6 - words.reduce((sum, w) => sum + w, 0)) / words.length
        function wide(index) { return words[index] + spare; }
        function start(index) { return words.slice(0, index).reduce((sum, w) => sum + w + spare, 3); }
        FontMetrics { id: meter; font.family: Look.plain; font.pixelSize: 11; font.weight: Font.DemiBold }
        width: root.width - stop.width - 6
        height: root.height
        radius: 18
        color: Look.well
        border.width: 1
        border.color: Look.edge
        activeFocusOnTab: true
        Accessible.role: Accessible.PageTabList
        Accessible.name: "Pages, now " + root.tabs[root.at].label
        Keys.onLeftPressed: root.move(-1)
        Keys.onRightPressed: root.move(1)
        Focus { on: bar }

        Rectangle {
            x: bar.start(root.at)
            y: 3
            width: bar.wide(root.at)
            height: bar.height - 6
            radius: 15
            color: Look.raised
            border.width: 1
            border.color: Look.film(0.30)
            Behavior on x { NumberAnimation { duration: Look.ms(240); easing.type: Easing.OutBack; easing.overshoot: 0.7 } }
            Behavior on width { NumberAnimation { duration: Look.ms(240); easing.type: Easing.OutCubic } }
        }
        Repeater {
            model: root.tabs
            Item {
                id: tab
                required property var modelData
                required property int index
                readonly property bool chosen: index === root.at
                readonly property color ink: chosen || area.containsMouse ? Look.now.ink : Look.now.soft
                x: bar.start(index)
                width: bar.wide(index)
                height: bar.height
                Accessible.role: Accessible.PageTab
                Accessible.name: modelData.label + (count.visible ? ", " + root.busy + " on" : "")
                Accessible.onPressAction: Stage.go(modelData.page)

                Glyph {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 7
                    width: 18
                    height: 18
                    name: tab.modelData.page
                    color: tab.ink
                    pen: tab.chosen ? 1.7 : 1.5
                }
                Rectangle {
                    id: count
                    visible: tab.modelData.page === "suite" && root.busy > 0
                    x: parent.width / 2 + 6
                    y: 4
                    width: Math.max(14, many.implicitWidth + 7)
                    height: 14
                    radius: 7
                    color: Look.now.hot
                    Words {
                        id: many
                        anchors.centerIn: parent
                        text: root.busy
                        color: Look.now.onHot
                        font.pixelSize: 10
                        font.weight: Font.Bold
                    }
                }
                Words {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 27
                    text: tab.modelData.label
                    color: tab.ink
                    font.pixelSize: 11
                    font.weight: tab.chosen ? Font.DemiBold : Font.Medium
                    elide: Text.ElideNone
                }
                MouseArea {
                    id: area
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: Stage.go(tab.modelData.page)
                }
            }
        }
    }

    Rectangle {
        id: stop
        anchors.right: parent.right
        width: 46
        height: root.height
        radius: 18
        color: Bot.stopped ? Look.now.hot : over.containsMouse ? Look.raised : Look.well
        border.width: Bot.stopped ? 0 : 1
        border.color: Look.edge
        scale: over.pressed ? 0.94 : 1
        activeFocusOnTab: true
        readonly property color ink: Bot.stopped ? Look.now.onHot : Look.now.ink
        function press() { Bot.stopped ? Bot.send({ do: "start" }) : Bot.stop(); }
        Accessible.role: Accessible.Button
        Accessible.name: Bot.stopped ? "Start" : "Stop everything"
        Accessible.onPressAction: press()
        Keys.onSpacePressed: press()
        Keys.onReturnPressed: press()
        Keys.onEnterPressed: press()
        Behavior on scale { NumberAnimation { duration: Look.ms(110); easing.type: Easing.OutCubic } }
        Hint { text: Bot.stopped ? "Starts again, with everything as you set it. Blatant stays off." : "Stops everything at once: clicking, buying, the autopilot and blatant." }

        Glyph {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 7
            width: 18
            height: 18
            name: Bot.stopped ? "start" : "stop"
            color: stop.ink
            pen: 1.7
        }
        Words {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 27
            text: Bot.stopped ? "Start" : "Stop"
            color: stop.ink
            font.pixelSize: 11
            font.weight: Font.DemiBold
        }
        MouseArea {
            id: over
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: stop.press()
        }
        Focus { on: stop }
    }
}
