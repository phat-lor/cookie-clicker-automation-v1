import QtQuick

// The latest things that happened, newest first.
Column {
    id: root
    property int most: 3
    readonly property int count: rows.count
    spacing: 2
    // A new line glides in at the top and pushes the others down.
    property real arrived: 1
    transform: Translate { y: (root.arrived - 1) * 19 }
    NumberAnimation { id: arrive; target: root; property: "arrived"; from: 0; to: 1; duration: Look.ms(260); easing.type: Easing.OutCubic }
    Connections {
        target: Bot
        function onHappened() {
            if (!(Bot.events[Bot.events.length - 1].times > 1))  // more purchases go on in the same line
                arrive.restart();
        }
    }
    Repeater {
        id: rows
        model: root.most > 0 ? Bot.events.slice(-root.most).reverse() : []
        Item {
            required property var modelData
            required property int index
            opacity: index === 0 ? root.arrived : 1
            width: root.width
            height: words.height
            visible: y + height <= 56  // a long one takes the room of an older one
            Accessible.role: Accessible.ListItem
            Accessible.name: modelData.text + ", " + modelData.time
            Words { id: words; text: parent.modelData.text; width: parent.width - 44; font.pixelSize: 12; wrapMode: Text.Wrap; maximumLineCount: 3; lineHeight: 17; lineHeightMode: Text.FixedHeight }
            Words { text: parent.modelData.time; anchors.right: parent.right; quiet: true; steady: true; font.pixelSize: 12 }
        }
    }
}
