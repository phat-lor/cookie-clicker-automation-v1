import QtQuick

// Everything that happened since the panel opened, newest first. Each sort has a sign of its own.
Column {
    id: root
    readonly property var signs: ({ caught: "main", bought: "bought", autopilot: "suite", blatant: "bolt", alert: "bell" })
    readonly property var names: ({ caught: "Caught", bought: "Bought", autopilot: "Autopilot", blatant: "Blatant", alert: "Alert" })
    signal grown(real by)  // new lines came in at the top
    property bool growing: false
    property real tall: 0
    spacing: 5
    onImplicitHeightChanged: {
        if (growing)
            grown(implicitHeight - tall);
        growing = false;
        tall = implicitHeight;
    }
    Connections {
        target: Bot.log
        function onRowsInserted() { root.growing = true; }
    }

    Repeater {
        id: rows
        model: Bot.log
        Item {
            id: row
            required property string time
            required property string text
            required property string sort
            visible: Stage.sort === "all" || Stage.sort === sort
            width: root.width
            height: words.implicitHeight
            Accessible.role: Accessible.ListItem
            Accessible.name: [root.names[sort], text, time].filter(Boolean).join(", ")
            Glyph {
                y: 1
                width: 13
                height: 13
                name: root.signs[row.sort] || "other"
                color: Look.now.soft
            }
            Words {
                id: words
                x: 20
                width: parent.width - x - 44
                text: row.text
                wrapMode: Text.Wrap
                maximumLineCount: 8  // enough for the longest message there can be
                font.pixelSize: 12
            }
            Words { text: row.time; anchors.right: parent.right; quiet: true; steady: true; font.pixelSize: 12 }
        }
    }
}
