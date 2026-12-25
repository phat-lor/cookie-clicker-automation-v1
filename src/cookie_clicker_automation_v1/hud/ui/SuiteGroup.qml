import QtQuick

// The features of one group. Buttons that follow each other share their lines.
Fold {
    id: root
    required property var group  // { name, key, tier, items, blocks }
    property bool first: false
    property bool searching: false

    readonly property int on: group.items.filter(item => item.type === "toggle" && Bot.extra(item) === true).length
    // The reason, if everything in here can't be used for the same one
    readonly property string shared: {
        const why = Bot.reasons[group.items[0].id] || "";
        return why && group.items.every(item => Bot.reasons[item.id] === why) ? why : "";
    }

    width: parent ? parent.width : 0
    title: group.name
    note: searching ? (group.tier === "blatant" ? "Blatant" : "Autopilot") : shared ? (open ? "" : "Not yet") : on ? on + " on" : ""
    noteStands: !searching && !shared && on > 0
    accent: group.tier === "blatant" ? Look.wildText : Look.hotText
    foldable: !searching
    open: searching || (Stage.folds[group.key] ?? (first && !shared))
    onTurned: open => Stage.fold(group.key, open)

    body: Column {
        width: root.width
        leftPadding: 14
        rightPadding: 14
        bottomPadding: 8
        spacing: 4
        Words {
            visible: root.shared !== ""
            width: parent.width - 28
            text: root.shared
            wrapMode: Text.Wrap
            quiet: true
            font.pixelSize: 12
            bottomPadding: 4
        }
        Repeater {
            model: root.group.blocks
            Loader {
                id: block
                required property var modelData
                width: root.width - 28
                asynchronous: root.searching  // a search can find dozens at once, so they come in as they are ready
                sourceComponent: modelData.actions ? buttons : single
                Component {
                    id: buttons
                    SuiteActions { features: block.modelData.actions; told: root.shared !== "" }
                }
                Component {
                    id: single
                    SuiteItem { feature: block.modelData.item; told: root.shared !== "" }
                }
            }
        }
    }
}
