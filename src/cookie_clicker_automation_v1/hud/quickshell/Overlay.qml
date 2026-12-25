import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import "../ui"

// The HUD as an overlay on Linux desktops with a layer shell. It can see the game, so the glass bends it.
ShellRoot {
    Component.onCompleted: {
        Look.art = Quickshell.env("COOKIE_HUD_ART") || "";
        Look.desktop = JSON.parse(Quickshell.env("COOKIE_HUD_DESKTOP") || "null");
        Look.seesGame = true;
        Stage.keepIn(Quickshell.env("COOKIE_HUD_KEEP") || "");
    }

    Socket {
        id: socket
        path: Quickshell.env("COOKIE_HUD_SOCKET")
        connected: true
        parser: SplitParser { onRead: line => Bot.receive(line) }
    }
    Connections {
        target: Bot
        function onOutgoing(line) {
            socket.write(line + "\n");
            socket.flush();
        }
        function onHappened(kind, text) {
            if (kind === "alert")
                notice.tell(text);
        }
    }

    // Alerts reach the player outside the panel too. The text is an argument of its own, never part of a command line.
    Process {
        id: notice
        property var waiting: []
        function tell(text) {
            waiting.push(text);
            next();
        }
        function next() {
            if (running || !waiting.length)
                return;
            const picture = decodeURIComponent(Look.picture("goldCookie.png").replace("file://", ""));
            const text = waiting.shift(), stay = 6000 + 90 * text.length;  // milliseconds, with time to read all of it
            command = ["notify-send", "--app-name=Cookie Clicker", "--icon=" + picture, "--expire-time=" + stay, "--", "Cookie Clicker", text];
            running = true;
        }
        onExited: next()
    }
    Timer {
        property int missed: 0
        interval: 500
        repeat: true
        running: true
        onTriggered: {
            if (socket.connected) {
                missed = 0;
                return;
            }
            if (++missed > 6)
                Qt.quit();  // the bot has gone
            socket.connected = true;
        }
    }

    PanelWindow {
        id: window
        anchors { top: true; bottom: true; left: true; right: true }
        color: "transparent"
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "cookie-clicker-hud"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand
        visible: Bot.ready && !Bot.tucked
        // Only the panel takes the mouse; everything around it stays usable.
        mask: Region { item: panel }
        BackgroundEffect.blurRegion: Region { item: panel; radius: Math.round(panel.corner) }

        Panel {
            id: panel
            readonly property var area: Bot.status.area || null
            readonly property var cookie: Bot.status.cookie || null
            property real homeX: 40
            property real homeY: 120

            // Until it is moved, the panel sits in the empty space under the big cookie.
            function findHome() {
                if (!area)
                    return;
                homeX = area[0] - window.screen.x + 10;
                homeY = area[1] - window.screen.y + (cookie ? cookie[1] + cookie[2] + 44 : 700);
            }
            onAreaChanged: findHome()
            onCookieChanged: findHome()

            property bool dragging: false
            property point grip
            property point to
            onGrabbed: (px, py) => grip = Qt.point(px - x, py - y)
            onPulled: (px, py) => {
                to = Qt.point(px - grip.x, py - grip.y);
                dragging = dragging || Math.hypot(to.x - x, to.y - y) > 3;
            }
            onDropped: {
                if (dragging)
                    Bot.setAll({ hud_x: Math.round(x), hud_y: Math.round(y) });
                dragging = false;
            }

            function keepIn(value, size, room) { return Math.max(4, Math.min(room - size - 4, value)); }
            tallest: window.height
            x: keepIn(dragging ? to.x : Bot.settings.hud_x >= 0 ? Bot.settings.hud_x : homeX, width, window.width)
            y: keepIn(dragging ? to.y : Bot.settings.hud_y >= 0 ? Bot.settings.hud_y : homeY, height, window.height)

            readonly property real deskX: x + window.screen.x
            readonly property real deskY: y + window.screen.y
            readonly property var game: ToplevelManager.toplevels.values.find(t => t.appId === "steam_app_1454400") || null
            readonly property bool overGame: !!area && !!game && window.visible
                && deskX < area[0] + area[2] && deskX + width > area[0]
                && deskY < area[1] + area[3] && deskY + height > area[1]

            // Anywhere the game isn't behind the glass, the desktop's own blur shows.
            ScreencopyView {
                captureSource: panel.overGame && Bot.settings.hud_lens ? panel.game : null
                live: true
                width: panel.area ? panel.area[2] : 0
                height: panel.area ? panel.area[3] : 0
                x: panel.area ? panel.area[0] - panel.deskX + 48 : 0
                y: panel.area ? panel.area[1] - panel.deskY + 48 : 0
            }
        }
    }
}
