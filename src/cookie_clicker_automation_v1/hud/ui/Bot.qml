pragma Singleton
import QtQuick

// The latest news from the bot, and the way to talk back to it.
// The host passes lines in through receive() and sends out whatever `outgoing` carries.
QtObject {
    id: root

    property var status: ({ state: "connecting", running: false, counts: {} })
    property var catalogue: ({ items: [], presets: [] })
    // These change rarely, so they are kept apart from the status, which arrives five times a second.
    property var settings: ({})
    property var events: []
    property var reasons: ({})  // why items of the catalogue can't work right now, by id
    property var vault: []
    property var cardList: []  // insight cards as { id, group }, in order
    property var cards: ({})  // the cards themselves, by id
    property real beat: Date.now()  // when the latest status arrived

    readonly property bool ready: status.state !== "connecting"
    readonly property bool inside: status.inside === true
    // Neither the mod nor the window can be reached. A paused bot doesn't say so itself.
    readonly property bool gone: status.state === "no window"
        || (status.state === "paused" && status.inside === false && !status.area)
    readonly property bool outOfSight: status.on_screen === false || (status.on_screen == null && status.hidden === true)
    readonly property bool tucked: settings.hud_hide === true && outOfSight

    readonly property string headline: ({
        "running": "Baking", "paused": "Paused", "yielding": "Your turn", "no window": "Not connected", "no cookie": "Looking",
        "ascending": "Ascending", "asleep": "Asleep", "veil": "Veil is up", "neverclick": "Holding back"
    })[status.state] || "Baking"

    readonly property var suite: status.suite || ({})
    readonly property bool blatant: suite.blatant === true
    readonly property bool sandbox: suite.sandbox === true

    // Everything that happened since the panel opened, newest first, for the log on the session page
    property ListModel log: ListModel {}
    readonly property var sorts: ({
        "golden cookie": "caught", "reindeer": "caught", "wrath cookie": "caught", "present": "caught", "fortune": "caught",
        "lump": "caught", "bought": "bought", "blatant": "blatant", "alert": "alert", "info": "other", "vault": "other"
    })  // the autopilot has a kind for every minigame, so whatever isn't here is its

    signal happened(string kind, string text)
    signal outgoing(string line)

    function send(message) { outgoing(JSON.stringify(message)); }

    // Changes show at once and hold until the bot's own news agrees.
    property var waiting: ({})
    property var waitingExtras: ({})
    function hold(values, list) {
        for (const key in values)
            list[key] = { value: values[key], until: Date.now() + 1000 };
    }
    function settle(known, list) {
        for (const key in list) {
            if (known[key] === list[key].value || Date.now() > list[key].until)
                delete list[key];
            else
                known[key] = list[key].value;
        }
        return known;
    }

    function set(key, value) { setAll({ [key]: value }); }
    function setAll(values) {
        hold(values, waiting);
        settings = Object.assign({}, settings, values);
        send({ set: values });
    }

    // Values of the catalogue's items, with their defaults
    function extra(item) { return (settings.extras || {})[item.id] ?? item.default; }
    function setExtras(values) {
        hold(values, waitingExtras);
        settings = Object.assign({}, settings, { extras: Object.assign({}, settings.extras, values) });
        send({ set: { extras: values } });
    }
    function act(item) { send({ do: "act", id: item.id }); }

    // Clicking, catching, buying, the autopilot, and blatant together with its copy of the game
    readonly property bool stopped: status.running !== true && !blatant
    function stop() {
        if (settings.blatant || blatant)
            set("blatant", false);
        send({ do: "pause" });
    }

    // Replace a value only if it differs, so that nothing on screen is rebuilt for no reason.
    property var texts: ({})
    function keep(name, value) {
        const text = JSON.stringify(value);
        if (text === texts[name])
            return;
        texts[name] = text;
        root[name] = value;
    }

    function receive(line) {
        let news;
        try {
            news = JSON.parse(line);
        } catch (problem) {
            return;
        }
        if (news.catalogue)
            keep("catalogue", { items: news.catalogue.items || [], presets: news.catalogue.presets || [] });
        if (!news.state)
            return;

        const known = settle(Object.assign({}, news.settings), waiting);
        known.extras = settle(Object.assign({}, known.extras), waitingExtras);
        texts.settings = JSON.stringify(settings);
        keep("settings", known);

        beat = Date.now();
        const suite = news.suite || {};
        keep("reasons", suite.unavailable || {});
        keep("vault", suite.vault || []);
        takeCards(news.insight || []);
        status = Object.assign({ counts: {} }, news);
        takeEvents(news.events || []);
    }

    function takeCards(list) {
        const next = {};
        for (const card of list) {
            const last = cards[card.id];
            // `since` is when the bot last changed the countdown, so it can run on in between.
            card.since = last && last.until === card.until ? last.since : beat;
            next[card.id] = card;
        }
        cards = next;
        keep("cardList", list.map(card => ({ id: card.id, group: card.group || "" })));
    }

    // Seconds left on a card. The bot looks now and then, and the time runs on in between.
    // Something that stands still for long isn't running, so then its own number counts.
    function left(card) {
        const gone = (beat - card.since) / 1000;
        return Math.max(0, gone > 12 ? card.until : card.until - gone);
    }

    // The same as a clock: 1:05, 2:10:00, or 3 d 4 h
    function clock(card) {
        const s = Math.ceil(left(card)), two = n => String(n).padStart(2, "0");
        if (s <= 0)
            return "now";
        if (s >= 86400)
            return Math.floor(s / 86400) + " d " + Math.floor(s % 86400 / 3600) + " h";
        return s >= 3600 ? Math.floor(s / 3600) + ":" + two(Math.floor(s / 60) % 60) + ":" + two(s % 60)
            : Math.floor(s / 60) + ":" + two(s % 60);
    }

    function takeEvents(list) {
        const number = events.length ? events[events.length - 1].id : -1;
        const latest = list.length ? list[list.length - 1].id : -1;
        if (latest === number)
            return;
        const fresh = latest > number ? list.filter(event => event.id > number) : list;  // lower: the bot started again
        events = list;
        for (const event of fresh) {
            if (event.times > 1 && log.count && log.get(0).sort === "bought")
                log.remove(0);  // it goes on in the same line
            log.insert(0, { time: event.time || "", text: event.text || "", sort: sorts[event.kind] || "autopilot" });
            if (number >= 0)
                happened(event.kind, event.text);
        }
        if (log.count > 200)
            log.remove(200, log.count - 200);
    }
}
