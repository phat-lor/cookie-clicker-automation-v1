pragma Singleton
import QtQuick

// Colours and lettering. A theme is a tint for the glass and the ink that reads well on it.
QtObject {
    // Filled in by the host
    property string art: ""  // address of the game's picture folder, ending in a slash
    property var desktop: null
    property bool seesGame: false  // whether the glass can show the game behind it
    property bool shaders: true  // false on computers that draw without a graphics card

    readonly property var themes: {
        const own = Object.assign({ name: "Desktop", tint: "#231a14", ink: "#fbead3", soft: "#d8be9e", hot: "#ffd873", onHot: "#231a14" }, desktop || {});
        own.dark = light(Qt.color(own.tint)) < light(Qt.color(own.ink));
        own.floor = own.dark ? 0.34 : 0.52;
        own.shine = own.dark ? 1 : 1.2;
        const all = {
            smoke: { name: "Smoke", tint: "#15171d", floor: 0.30, ink: "#ffffff", soft: "#d3d6de", hot: "#ffc83d", onHot: "#2b1a06", dark: true, shine: 1 },
            clear: { name: "Clear", tint: "#10131a", floor: 0.12, ink: "#ffffff", soft: "#e6e8ee", hot: "#ffc83d", onHot: "#2b1a06", dark: true, shine: 1.15 },
            frost: { name: "Frost", tint: "#f4f7fb", floor: 0.52, ink: "#14161b", soft: "#363c47", hot: "#f0a800", onHot: "#241500", dark: false, shine: 1.2 },
            honey: { name: "Honey", tint: "#4a2606", floor: 0.34, ink: "#fff6e4", soft: "#f0d9b4", hot: "#ffc83d", onHot: "#2b1a06", dark: true, shine: 1.1 },
            desktop: own
        };
        for (const name in all)
            settle(all[name]);
        return all;
    }
    readonly property var now: themes[Bot.settings.hud_theme] || themes.smoke

    // Without the game to blur, what is behind stays sharp, so the glass has to be thicker.
    readonly property real thinnest: seesGame ? now.floor : 0.7 + now.floor * 0.2
    readonly property real thickness: thinnest + (0.97 - thinnest) * (Bot.settings.hud_tint ?? 0.4)

    // Controls are thinner glass laid on the panel: light on dark themes, dark on light ones.
    function filmOf(theme, strength) { return theme.dark ? Qt.rgba(1, 1, 1, strength) : Qt.rgba(0.05, 0.07, 0.12, strength * 0.75); }
    function raisedOf(theme) { return Qt.rgba(1, 1, 1, theme.dark ? 0.17 : 0.66); }
    function film(strength) { return filmOf(now, strength); }
    readonly property color well: film(0.08)
    readonly property color raised: raisedOf(now)
    readonly property color track: film(0.26)
    readonly property color edge: film(0.16)
    readonly property real dim: 0.45  // how much is left of something that can't be used

    // Letters need a contrast of 4.5 to 1 with what is under them. The shader dims the glass until it
    // is no brighter than a theme's `limit`, which leaves room for the controls that lie on the glass.
    readonly property real enough: 4.6
    function linear(c) { return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
    function light(c) { return 0.2126 * linear(c.r) + 0.7152 * linear(c.g) + 0.0722 * linear(c.b); }
    function contrast(a, b) {
        const x = light(a), y = light(b);
        return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
    }
    function lay(film, under) {
        const a = film.a;
        return Qt.rgba(under.r * (1 - a) + film.r * a, under.g * (1 - a) + film.g * a, under.b * (1 - a) + film.b * a, 1);
    }
    function grey(level, films) { return films.reduce((under, film) => lay(film, under), Qt.rgba(level, level, level, 1)); }

    // The grey furthest from the tint on which this ink still reads, with these films in between
    function reach(theme, ink, films) {
        let good = theme.dark ? 0 : 1, bad = 1 - good;
        for (let i = 0; i < 14; i++) {
            const middle = (good + bad) / 2;
            if (contrast(ink, grey(middle, films)) >= enough)
                good = middle;
            else
                bad = middle;
        }
        return good;
    }
    function settle(theme) {
        const well = filmOf(theme, 0.08);
        theme.limit = theme.dark ? reach(theme, Qt.color(theme.ink), [well, raisedOf(theme)]) : reach(theme, Qt.color(theme.soft), [well]);
        theme.ground = grey(theme.limit, [well]);  // the hardest place for soft or coloured letters
        theme.soft = readable(theme.soft, theme);
    }
    // This colour, moved towards white or black until it can be read
    function readable(colour, theme) {
        const on = theme || now, end = on.dark ? 1 : 0, first = Qt.color(colour);
        let best = first;
        for (let part = 0.05; part < 1 && contrast(best, on.ground) < enough; part += 0.05)
            best = lay(Qt.rgba(end, end, end, part), first);
        return best;
    }

    // Blatant has colours of its own: ember on a copy of the game, wrath on the real one.
    readonly property color ember: "#ff8a3c"
    readonly property color wrath: "#ff4a38"
    readonly property bool real: Bot.settings.blatant_real === true || (Bot.blatant && !Bot.sandbox)
    readonly property color wild: real ? wrath : ember
    readonly property color wildInk: "#260a02"  // on a button of that colour
    readonly property color wildText: readable(wild)
    readonly property color hotText: now.dark ? readable(now.hot) : now.ink

    // Tones for insight, always together with a sign of their own
    readonly property color good: readable(now.dark ? "#8fe6a6" : "#17692f")
    readonly property color wait: readable(now.dark ? "#a9d3ff" : "#1c558f")
    readonly property color warn: readable(now.dark ? "#ffab97" : "#a82a12")
    function tone(name) { return { good: good, wait: wait, warn: warn }[name] || now.ink; }

    // Without "Glow and flash" the panel keeps still: things are where they belong at once.
    readonly property bool lively: Bot.settings.hud_flash !== false
    function ms(time) { return lively ? time : 0; }

    function picture(name) { return art ? art + name : ""; }
    readonly property string plain: Qt.fontFamilies().includes("Adwaita Sans") ? "Adwaita Sans" : Qt.application.font.family

    // Line drawings on a 20 by 20 grid. `dots` are drawn with a thicker pen.
    readonly property var glyphs: ({
        main: { line: "M10 2.5a7.5 7.5 0 1 0 7.5 7.5a3.3 3.3 0 0 1-3.7-3.8A3.3 3.3 0 0 1 10 2.5Z", dots: "M7.3 8.3h.01M10.6 10.9h.01M7.6 12.9h.01M12.6 13.7h.01" },
        suite: { line: "M5 3.4h2.4A1.6 1.6 0 0 1 9 5v2.4A1.6 1.6 0 0 1 7.4 9H5a1.6 1.6 0 0 1-1.6-1.6V5A1.6 1.6 0 0 1 5 3.4ZM5 11h2.4A1.6 1.6 0 0 1 9 12.6V15a1.6 1.6 0 0 1-1.6 1.6H5A1.6 1.6 0 0 1 3.4 15v-2.4A1.6 1.6 0 0 1 5 11ZM12.6 11H15a1.6 1.6 0 0 1 1.6 1.6V15a1.6 1.6 0 0 1-1.6 1.6h-2.4A1.6 1.6 0 0 1 11 15v-2.4a1.6 1.6 0 0 1 1.6-1.6ZM13.8 3.2v6M10.8 6.2h6" },
        insight: { line: "M1.9 10C3.9 6.3 6.7 4.5 10 4.5S16.1 6.3 18.1 10C16.1 13.7 13.3 15.5 10 15.5S3.9 13.7 1.9 10ZM10 7.6a2.4 2.4 0 1 0 0 4.8a2.4 2.4 0 0 0 0-4.8Z" },
        session: { line: "M10 2.6a7.4 7.4 0 1 0 0 14.8a7.4 7.4 0 0 0 0-14.8ZM10 6v4.2l2.8 1.7" },
        settings: { line: "M3 6.2h7.1M14.7 6.2H17M12.4 3.9a2.3 2.3 0 1 0 0 4.6a2.3 2.3 0 0 0 0-4.6ZM3 13.8h2.3M9.9 13.8H17M7.6 11.5a2.3 2.3 0 1 0 0 4.6a2.3 2.3 0 0 0 0-4.6Z" },
        shrink: { line: "M16.4 3.6L12 8M12 4.4V8h3.6M3.6 16.4L8 12M8 15.6V12H4.4" },
        quit: { line: "M10 3v6.6M6.1 5.2a6.6 6.6 0 1 0 7.8 0" },
        find: { line: "M8.8 3.4a5.4 5.4 0 1 0 0 10.8a5.4 5.4 0 0 0 0-10.8ZM12.8 12.8l3.8 3.8" },
        close: { line: "M5.6 5.6l8.8 8.8M14.4 5.6l-8.8 8.8" },
        more: { line: "M7.6 4.8L12.8 10l-5.2 5.2" },
        good: { line: "M4.6 10.6l3.6 3.6l7.2-8.4" },
        wait: { line: "M10 2.6a7.4 7.4 0 1 0 0 14.8a7.4 7.4 0 0 0 0-14.8ZM10 6v4.2l2.8 1.7" },
        warn: { line: "M10 3.4l7.4 12.8H2.6ZM10 8v3.6", dots: "M10 13.8h.01" },
        bolt: { line: "M11 2.6L4.6 11.4h4.5l-.6 6L15.4 8.4h-4.8Z" },
        stop: { line: "M6.8 4.6h6.4a2.2 2.2 0 0 1 2.2 2.2v6.4a2.2 2.2 0 0 1-2.2 2.2H6.8a2.2 2.2 0 0 1-2.2-2.2V6.8a2.2 2.2 0 0 1 2.2-2.2Z" },
        start: { line: "M7 4.2v11.6L15.8 10Z" },
        bought: { line: "M3.2 4.2h2l1.9 8.4h7.6l1.7-6H6.1", dots: "M8.2 15.9h.01M13.7 15.9h.01" },
        pin: { line: "M7.4 3h5.2M8.4 3v5L6 11.2h8L11.6 8V3M10 11.2V17" },
        bell: { line: "M5.4 13.6V9.2a4.6 4.6 0 0 1 9.2 0v4.4l1.4 1.2H4ZM8.6 17h2.8" },
        other: { line: "M10 6.4a3.6 3.6 0 1 0 0 7.2a3.6 3.6 0 0 0 0-7.2Z" }
    })
}
