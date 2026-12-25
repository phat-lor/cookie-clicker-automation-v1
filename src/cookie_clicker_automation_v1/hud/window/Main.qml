import QtQuick
import "../ui"

// The HUD as a small window of its own, for Windows, Mac and Linux desktops without a layer shell.
Window {
    id: window
    // The Python side: one passes messages on, the other keeps the window in place
    required property var host
    required property var place
    required property string art
    required property var desktop
    required property string keep  // file for what the panel itself remembers
    property real tallest: 1000
    property bool ready: false

    readonly property point saved: Qt.point(Bot.settings.hud_x ?? -1, Bot.settings.hud_y ?? -1)
    onSavedChanged: place.put(saved.x, saved.y)

    function turnTo(page) { Stage.go(page); }

    // Follow the panel's size, and let nobody else change it.
    function wrap() {
        const w = Math.ceil(panel.width), h = Math.ceil(panel.height);
        minimumWidth = minimumHeight = 0;
        maximumWidth = maximumHeight = 16777215;
        width = w;
        height = h;
        minimumWidth = maximumWidth = w;
        minimumHeight = maximumHeight = h;
        place.fit();
    }
    // Some desktops answer a new window with the size it had a moment before.
    Timer { id: again; interval: 200; onTriggered: if (window.height !== Math.ceil(panel.height) || window.width !== Math.ceil(panel.width)) window.wrap() }
    function follow() {
        wrap();
        again.restart();
    }
    function open() {
        panel.layOut(panel);  // so that the window opens at its real size
        follow();
        ready = Bot.ready;
    }

    Component.onCompleted: {
        Look.art = art;
        Look.desktop = desktop;
        Stage.keepIn(keep);
    }

    title: "Cookie Clicker HUD"
    // On a Mac only a tool window can stand above full-screen games. Elsewhere it would be missing from Alt+Tab.
    flags: (Qt.platform.os === "osx" ? Qt.Tool : Qt.Window) | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
    color: "transparent"
    visible: ready && !Bot.tucked

    Connections {
        target: window.host
        function onHeard(line) { Bot.receive(line); }
    }
    Connections {
        target: window.place
        function onLeftAt(x, y) { Bot.setAll({ hud_x: x, hud_y: y }); }
    }
    Connections {
        target: Bot
        function onOutgoing(line) { window.host.send(line); }
        function onHappened(kind, text) {
            if (kind === "alert")
                window.host.alerted(text);
        }
        function onReadyChanged() { Qt.callLater(window.open); }  // once the first news has reached everything
    }

    Panel {
        id: panel
        shadow: false  // there is no room for one outside the glass
        morphs: false
        tallest: window.tallest
        onWidthChanged: Qt.callLater(window.follow)
        onHeightChanged: Qt.callLater(window.follow)
        onGrabbed: window.place.grab()
        onPulled: window.place.pull()
        onDropped: window.place.drop()
    }
}
