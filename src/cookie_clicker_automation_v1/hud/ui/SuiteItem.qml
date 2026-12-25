import QtQuick

// One feature of the suite, drawn from the bot's own description of it.
Loader {
    id: root
    required property var feature  // { id, label, help, type, ... }
    property bool told: false  // the group has already given the reason
    readonly property string why: Bot.reasons[feature.id] || ""
    readonly property string reason: told ? "" : why
    readonly property color accent: feature.tier === "blatant" ? Look.wild : Look.now.hot
    readonly property var value: Bot.extra(feature)

    // A number with as many decimals as its step has, and its unit
    function say(v) {
        const places = Math.min(4, (String(feature.step ?? 1).split(".")[1] || "").length);
        let unit = feature.unit || "";
        if (v === 1 && /^[a-z]{3,}s$/.test(unit))
            unit = unit.slice(0, -1);  // 1 minute, not 1 minutes
        return Number(v).toLocaleString(Qt.locale("en_US"), "f", places) + (/^[%x×°]/.test(unit) || !unit ? "" : " ") + unit;
    }
    function put(v) { Bot.setExtras({ [feature.id]: v }); }

    sourceComponent: ({ toggle: toggle, range: range, choice: choice })[feature.type] || null
    Hint { text: root.feature.help || "" }

    Component {
        id: toggle
        Toggle {
            text: root.feature.label
            on: root.value === true
            locked: root.why !== ""
            reason: root.reason
            accent: root.accent
            onFlipped: on => root.put(on)
        }
    }
    Component {
        id: range
        Slide {
            text: root.feature.label
            from: root.feature.min ?? 0
            to: root.feature.max ?? 100
            step: root.feature.step || 1
            value: Number(root.value) || 0
            say: root.say
            locked: root.why !== ""
            reason: root.reason
            accent: root.accent
            live: false
            onMoved: value => root.put(value)
        }
    }
    Component {
        id: choice
        Picker {
            text: root.feature.label
            options: root.feature.options || []
            value: root.value
            locked: root.why !== ""
            reason: root.reason
            onChosen: value => root.put(value)
        }
    }
}
