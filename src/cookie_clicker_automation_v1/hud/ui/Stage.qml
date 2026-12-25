pragma Singleton
import QtCore
import QtQuick

// What the panel is showing right now.
QtObject {
    id: root

    readonly property var pages: ["main", "suite", "insight", "session", "settings"]
    property string page: "main"
    property int direction: 1  // which way the last page change went
    function go(next) {
        direction = pages.indexOf(next) < pages.indexOf(page) ? -1 : 1;
        page = next;
    }

    // The suite
    property string tier: "autopilot"
    property string search: ""
    property string sort: "all"  // what the log on the session page is limited to

    // Groups the player opened or closed, and insight cards they pinned to the main page. These are the
    // panel's own business, so it keeps them in a small file of its own. The host says where.
    property var folds: ({})
    property var pins: []
    readonly property int mostPins: 3
    function fold(name, open) {
        folds = Object.assign({}, folds, { [name]: open });
        remember();
    }
    function pin(id) {
        pins = pins.includes(id) ? pins.filter(other => other !== id) : [...pins, id].slice(0, mostPins);
        remember();
    }
    function forgetAll() {
        folds = {};
        pins = [];
        remember();
    }

    property QtObject store: null
    property Component storing: Component {
        Settings {
            property string folds: "{}"
            property string pins: "[]"
        }
    }
    function keepIn(file) {
        if (!file)
            return;
        store = storing.createObject(root, { location: file });
        try {
            folds = JSON.parse(store.folds);
            pins = JSON.parse(store.pins).slice(0, mostPins);
        } catch (problem) {
            remember();  // it was damaged, so start afresh
        }
    }
    function remember() {
        if (!store)
            return;
        store.folds = JSON.stringify(folds);
        store.pins = JSON.stringify(pins);
    }

    // The help line speaks about whatever is under the pointer or the keyboard.
    property Item focused: null  // set by the panel
    signal turned(real pages)  // scroll the page that is showing by this many screenfuls
    signal reveal(Item item)  // it just grew, so scroll until all of it can be seen
    property Item helper: null
    property string help: ""
    function explain(item, text) {
        helper = item;
        help = text;
    }
    function forget(item) {
        if (helper !== item)
            return;
        helper = null;
        help = "";
    }

    // Alerts stand above the tabs on every page until they are out of date or put away. One that names a time,
    // such as "in 2 minutes", stays until then. Nothing else can take its place, except a newer one for a while.
    property var alerts: []  // { text, until }, the newest last
    readonly property string alert: alerts.length ? alerts[alerts.length - 1].text : ""
    function raise(text) {
        const time = /\bin (\d+) (second|minute)/.exec(text);
        const stay = time ? time[1] * (time[2] === "minute" ? 60 : 1) : 20;
        alerts = [...alerts.filter(alert => alert.text !== text), { text: text, until: Date.now() + stay * 1000 }].slice(-4);
    }
    function putAway() { alerts = alerts.slice(0, -1); }
    property Timer aging: Timer {
        interval: 500
        repeat: true
        running: root.alerts.length > 0
        onTriggered: {
            const fresh = root.alerts.filter(alert => alert.until > Date.now());
            if (fresh.length < root.alerts.length)
                root.alerts = fresh;
        }
    }

    // What the bot says right after a button was pressed is the answer to it.
    property string answer: ""
    property real asked: 0
    function expectAnswer() {
        asked = Date.now();
        answer = "";
    }
    property Connections news: Connections {
        target: Bot
        function onStoppedChanged() {
            if (Bot.stopped)
                root.alerts = [];  // whatever was about to happen won't
        }
        function onHappened(kind, text) {
            if (kind === "alert")
                return root.raise(text);
            if (Date.now() - root.asked > 4000 || ["bought", "caught"].includes(Bot.sorts[kind]))  // those go on all the time
                return;
            root.answer = text;
            root.fading.restart();
        }
    }
    property Timer fading: Timer { interval: 6000; onTriggered: root.answer = "" }

    // A question covers the panel until it is answered.
    property var question: null  // { text, yes, wild, then }
    function ask(text, yes, then, wild) { question = { text: text, yes: yes, then: then, wild: wild === true }; }
    function reply(agreed) {
        const asked = question;
        question = null;
        if (agreed && asked)
            asked.then();
    }
}
