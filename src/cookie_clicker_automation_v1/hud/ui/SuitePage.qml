import QtQuick

// Every feature of the suite, built from the catalogue the bot sends. Nothing here knows a feature by name.
Item {
    id: root
    property real sharpness: 1
    readonly property bool wild: Stage.tier === "blatant"
    readonly property var words: Stage.search.toLowerCase().split(/\s+/).filter(Boolean)
    readonly property bool searching: words.length > 0
    readonly property var items: Bot.catalogue.items
    readonly property var here: items.filter(item => tierOf(item) === Stage.tier)
    readonly property var found: searching ? [...arrange(items.filter(item => tierOf(item) !== "blatant"), words),
                                              ...arrange(items.filter(item => tierOf(item) === "blatant"), words)] : []
    readonly property var presets: searching ? [] : Bot.catalogue.presets.filter(preset => tierOf(preset) === Stage.tier && !clears(preset))
    readonly property var tunable: here.filter(item => item.type !== "action")
    readonly property bool changed: tunable.some(item => Bot.extra(item) !== item.default)
    // A preset that only switches its own part off isn't shown, because "All off" does that for the whole page.
    function clears(preset) { return items.every(item => !(item.id in preset.values) || preset.values[item.id] === item.default); }

    function tierOf(thing) { return thing.tier === "blatant" ? "blatant" : "autopilot"; }

    // Groups in the order they first appear. Actions that follow each other become one block of buttons.
    function arrange(list, words) {
        const groups = [], byKey = {};
        for (const item of list) {
            const text = [item.label, item.help, item.group].join(" ").toLowerCase();
            if (!words.every(word => text.includes(word)))
                continue;
            const name = item.group || "More", key = tierOf(item) + " " + name;
            let group = byKey[key];
            if (!group) {
                group = byKey[key] = { name: name, key: key, tier: tierOf(item), items: [], blocks: [] };
                groups.push(group);
            }
            group.items.push(item);
            const last = group.blocks[group.blocks.length - 1];
            if (item.type !== "action")
                group.blocks.push({ item: item });
            else if (last && last.actions)
                last.actions.push(item);
            else
                group.blocks.push({ actions: [item] });
        }
        return groups;
    }
    function fits(preset) {
        const known = {};
        for (const item of items)
            known[item.id] = item;
        return Object.keys(preset.values).every(id => !known[id] || Bot.extra(known[id]) === preset.values[id]);
    }
    function find() { search.start(); }

    // Tabs, and beside them a search field that takes their place while it is used
    Item {
        id: top
        x: 10
        y: 4
        width: parent.width - 20
        height: 34
        Choice {
            id: tabs
            width: parent.width - 92
            visible: opacity > 0
            opacity: search.busy ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: Look.ms(120) } }
            name: "Suite"
            options: [{ value: "autopilot", label: "Autopilot" }, { value: "blatant", label: "Blatant" }]
            value: Stage.tier
            onChosen: value => Stage.tier = value
        }
        SearchField {
            id: search
            anchors.right: parent.right
            width: busy ? parent.width : 84
            onFinished: tabs.forceActiveFocus()
            Behavior on width { NumberAnimation { duration: Look.ms(200); easing.type: Easing.OutCubic } }
        }
    }

    Scroll {
        id: list
        place: root.searching ? "search" : Stage.tier
        y: 44
        width: parent.width
        height: help.y - y - 2
        sharpness: root.sharpness
        spacing: 10

        Connect {
            width: parent.width
            visible: !Bot.inside || old
            text: old ? "Update the in-game part. Restart Cookie Clicker afterwards."
                : "The suite works through a small part inside the game. " + (Bot.status.help || "")
        }
        BlatantCard {
            width: parent.width
            visible: root.wild && !root.searching
        }
        Rectangle {
            width: parent.width
            height: points.implicitHeight
            visible: !root.searching || root.words.every(word => "restore points undo go back backup save".includes(word))
            radius: 16
            color: Look.well
            Fold {
                id: points
                width: parent.width
                title: "Restore points"
                note: Bot.vault.length ? Bot.vault.length + " stored" : ""
                open: Stage.folds.vault === true
                onTurned: open => Stage.fold("vault", open)
                body: Vault { width: points.width }
            }
        }
        Flow {
            width: parent.width
            spacing: 6
            visible: root.presets.length > 0
            Repeater {
                model: root.presets
                PushButton {
                    required property var modelData
                    text: modelData.label
                    roomy: false
                    chosen: root.fits(modelData)
                    onPressed: modelData.confirm && !chosen ? Stage.ask(modelData.confirm, modelData.label, () => Bot.setExtras(modelData.values)) : Bot.setExtras(modelData.values)
                    Hint { text: modelData.help || "" }
                }
            }
            PushButton {
                usable: root.changed
                roomy: false
                text: "All off"
                onPressed: {
                    const values = {};
                    for (const item of root.tunable)
                        values[item.id] = item.default;
                    Bot.setExtras(values);
                }
                Hint { text: "Switches everything on this page off." }
            }
        }
        // Each list stays as it is while another one shows, with what was open in it.
        Repeater {
            model: ["autopilot", "blatant"]
            Loader {
                id: sheet
                required property string modelData
                readonly property bool shown: Stage.tier === modelData && !root.searching
                property bool visited: false
                onShownChanged: if (shown) visited = true
                Component.onCompleted: visited = shown
                width: list.room
                active: visited
                visible: shown && item !== null && item.groups.length > 0
                sourceComponent: GroupList { groups: root.arrange(root.items.filter(item => root.tierOf(item) === sheet.modelData), []) }
            }
        }
        GroupList {
            width: parent.width
            visible: root.found.length > 0
            groups: root.found
            searching: true
        }
        Words {
            width: parent.width
            visible: root.searching && root.found.length === 0 && root.items.length > 0 && !points.parent.visible
            text: "Nothing is called “" + Stage.search + "”."
            horizontalAlignment: Text.AlignHCenter
            topPadding: 30
            quiet: true
        }
    }

    HelpLine {
        id: help
        x: 10
        y: parent.height - height
        width: parent.width - 20
        otherwise: root.searching ? "Showing matches from Autopilot and Blatant."
            : root.wild ? "Open cheating, on a copy of your game unless you choose otherwise. Point at anything to see what it does."
            : "These make decisions for you, with moves you could make yourself. Point at one to see what it does."
    }
}
