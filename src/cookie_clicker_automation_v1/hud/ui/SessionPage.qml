import QtQuick

// How this sitting has gone so far.
Scroll {
    id: root
    readonly property var session: Bot.status.session || ({ seconds: 0, earned_text: "0", per_hour_text: "0", history: [] })
    spacing: 10

    function span(seconds) {
        const minutes = Math.floor(seconds / 60), hours = Math.floor(minutes / 60);
        if (minutes < 1)
            return "Just started";
        return hours ? hours + " h " + minutes % 60 + " min" : minutes + " min";
    }
    function whole(number) { return (number || 0).toLocaleString(Qt.locale("en_US"), "f", 0); }

    component Fact: Item {
        property string label
        property string value
        width: parent.width
        height: 20
        Accessible.role: Accessible.StaticText
        Accessible.name: label + ": " + value
        Words { text: parent.label; quiet: true; width: parent.width - amount.width - 8 }
        Words { id: amount; text: parent.value; anchors.right: parent.right; font.weight: Font.DemiBold; steady: true }
    }

    Item {
        width: parent.width
        height: 22
        Heading { text: "This session" }
        Words { anchors.right: parent.right; y: 3; text: root.span(root.session.seconds) }
    }
    Words {
        visible: Bot.blatant
        width: parent.width
        text: "Blatant mode isn't counted here."
        wrapMode: Text.Wrap
        font.pixelSize: 12
        Accessible.role: Accessible.StaticText
        Accessible.name: text
    }
    PaceLine {
        width: parent.width
        values: root.session.history || []
        latest: Bot.status.cps_text || ""
    }
    Column {
        width: parent.width
        spacing: 2
        Fact { label: "Cookies made"; value: root.session.earned_text || "0" }
        Fact { label: "Made per hour"; value: root.session.per_hour_text || "0" }
        Fact { label: "Clicks on the big cookie"; value: root.whole(Bot.status.counts["big cookie"]) }
        Fact { label: "Things bought"; value: root.whole(Bot.status.counts["bought"]) }
    }
    Picker {
        width: parent.width
        text: "What happened"
        options: [{ value: "all", label: "Everything" }, { value: "caught", label: "Caught" }, { value: "bought", label: "Bought" },
                  { value: "autopilot", label: "Autopilot" }, { value: "blatant", label: "Blatant" }, { value: "alert", label: "Alerts" }]
        value: Stage.sort
        onChosen: value => Stage.sort = value
    }
    EventLog {
        id: log
        width: parent.width
        // Someone reading further down stays at the same line.
        onGrown: by => { if (root.at > y) root.goTo(root.at + by); }
    }
    Words {
        visible: log.implicitHeight < 5
        width: parent.width
        text: Stage.sort === "all" ? "What happens shows up here." : "Nothing of this kind yet."
        quiet: true
        font.pixelSize: 12
    }
}
