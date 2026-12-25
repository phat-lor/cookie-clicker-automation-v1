import QtQuick
import QtQuick.Effects

// The whole HUD, ready to be placed on the screen by a host.
Item {
    id: root
    property real tallest: 1000  // room on the screen, in pixels
    property bool morphs: true  // glide to a new size
    property bool shadow: true
    default property alias behind: glass.behind
    readonly property alias corner: glass.corner

    readonly property real zoom: Bot.settings.hud_scale || 1
    readonly property bool compact: Bot.settings.hud_compact === true
    readonly property real sharpness: zoom * Math.max(1, Screen.devicePixelRatio)
    property bool settled: false  // it has been on screen for a moment, so changes of size may glide

    // Dragging by any empty spot. Points are in the host's window.
    signal grabbed(real x, real y)
    signal pulled(real x, real y)
    signal dropped

    // Qt places things just before drawing. This does it now, from the inside out.
    function layOut(item) {
        for (const child of item.children)
            layOut(child);
        if (item.forceLayout)
            item.forceLayout();
    }

    width: panel.width * zoom
    height: panel.height * zoom
    focus: true  // so that keys work before anything was pressed

    Keys.onEscapePressed: event => {
        event.accepted = !compact && Stage.page !== "main";
        if (event.accepted)
            Stage.go("main");
    }
    Keys.onPressed: event => {
        const ctrl = event.modifiers & Qt.ControlModifier;
        if (compact || Stage.question)
            return;
        if (event.text === "/" || (ctrl && event.key === Qt.Key_F)) {
            Stage.go("suite");
            suite.item.find();
        } else if (ctrl && (event.key === Qt.Key_Tab || event.key === Qt.Key_Backtab)) {
            const way = event.key === Qt.Key_Backtab ? -1 : 1, count = Stage.pages.length;
            Stage.go(Stage.pages[(Stage.pages.indexOf(Stage.page) + way + count) % count]);
        } else {
            const pages = { [Qt.Key_PageDown]: 1, [Qt.Key_PageUp]: -1, [Qt.Key_Home]: -99, [Qt.Key_End]: 99,
                            [Qt.Key_Down]: 0.2, [Qt.Key_Up]: -0.2 }[event.key];
            if (pages === undefined)
                return;
            Stage.turned(pages);
        }
        event.accepted = true;
    }
    Binding { target: Stage; property: "focused"; value: root.Window.activeFocusItem }
    Binding { target: Look; property: "shaders"; value: root.GraphicsInfo.api !== GraphicsInfo.Software }

    Glass {
        id: glass
        anchors.fill: parent
        shadow: root.shadow
        zoom: root.zoom
        corner: Math.min(28 * root.zoom, height / 2)
        // While blatant is on, the rim glows and slowly breathes.
        property real burning: Bot.blatant ? 1 : 0
        property real breath: 1
        Behavior on burning { NumberAnimation { duration: Look.ms(700); easing.type: Easing.OutCubic } }
        heat: burning * (0.55 + 0.45 * breath)
        Timer {
            // Twenty-five steps a second look smooth at this pace, and are a fraction of the screen's work.
            interval: 40
            repeat: true
            running: Bot.blatant && Look.lively && root.visible
            onTriggered: glass.breath = 0.5 + 0.5 * Math.cos(Date.now() / 5200 * 2 * Math.PI)
            onRunningChanged: if (!running) glass.breath = 1
        }
    }

    Connections {
        target: Bot
        function onHappened(kind) { if (kind === "alert" && Look.lively) glass.call(); }
    }
    Timer { interval: 600; running: root.visible && Bot.ready; onTriggered: root.settled = true }

    Item {
        id: panel
        readonly property real foot: 46 + 10  // the tabs and the gap below them
        readonly property real extra: Bot.blatant ? 46 + 6 : 0
        // Every page is as tall as the main one, so that nothing moves when they change.
        readonly property real tall: Math.min(root.tallest / root.zoom - 8, 14 + Math.max(420, main.natural) + 8 + extra + foot)

        transformOrigin: Item.TopLeft
        scale: root.zoom
        width: root.compact ? 290 : 326
        height: root.compact ? 54 : tall
        Behavior on width { enabled: root.morphs && root.settled; NumberAnimation { duration: Look.ms(240); easing.type: Easing.OutCubic } }
        Behavior on height { enabled: root.morphs && root.settled; NumberAnimation { duration: Look.ms(240); easing.type: Easing.OutCubic } }

        MouseArea {
            id: drag
            anchors.fill: parent
            cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
            onPressed: mouse => { const p = mapToItem(null, mouse.x, mouse.y); root.grabbed(p.x, p.y); }
            onPositionChanged: mouse => { const p = mapToItem(null, mouse.x, mouse.y); root.pulled(p.x, p.y); }
            onReleased: root.dropped()
            onCanceled: root.dropped()
        }

        Item {
            id: everything
            anchors.fill: parent
            enabled: Stage.question === null
            // Behind a question the page goes out of focus, like anything behind glass.
            layer.enabled: ask.visible && Look.shaders
            layer.textureSize: Qt.size(Math.ceil(width * root.sharpness), Math.ceil(height * root.sharpness))
            layer.effect: MultiEffect { blurEnabled: true; blurMax: 24; blur: ask.opacity }

            CompactBar {
                x: 9
                y: 9
                width: 272
                visible: root.compact
                onGrow: Bot.set("hud_compact", false)
            }

            component Page: Loader {
                id: page
                property string name
                readonly property bool shown: !root.compact && Stage.page === name
                property bool visited: false
                property bool leaving: false
                x: 8
                y: 14
                width: 310
                // An alert takes the place of the help line here, and of the events on the main page.
                height: panel.height - 14 - 8 - panel.extra - panel.foot - (Stage.alert ? alert.height - (name === "main" ? 55 : 0) : 0)
                active: visited
                visible: shown || leaving
                z: leaving ? -1 : 0  // presses are for the page that comes
                onShownChanged: {
                    leaving = !shown && !root.compact && Look.lively;
                    enter.stop();
                    leave.stop();
                    if (leaving)
                        leave.start();
                    if (!shown) {
                        // The keyboard must not stay on something that can't be seen.
                        for (let on = root.Window.activeFocusItem; on; on = on.parent)
                            if (on === page)
                                return root.forceActiveFocus();
                        return;
                    }
                    visited = true;
                    enter.restart();
                }
                transform: Translate { id: shift }
                ParallelAnimation {
                    id: leave
                    onFinished: page.leaving = false
                    NumberAnimation { target: shift; property: "x"; to: -10 * Stage.direction; duration: Look.ms(100); easing.type: Easing.InQuad }
                    NumberAnimation { target: page; property: "opacity"; to: 0; duration: Look.ms(100); easing.type: Easing.OutQuad }
                }
                ParallelAnimation {
                    id: enter
                    NumberAnimation { target: shift; property: "x"; from: 18 * Stage.direction; to: 0; duration: Look.ms(200); easing.type: Easing.OutCubic }
                    NumberAnimation { target: page; property: "opacity"; from: 0; to: 1; duration: Look.ms(160); easing.type: Easing.InOutQuad }
                }
            }
            Page {
                id: mainPage
                name: "main"
                visited: true
                sourceComponent: Scroll {
                    sharpness: root.sharpness
                    MainPage { width: parent.width; onShrink: Bot.set("hud_compact", true) }
                }
            }
            Page { id: suite; name: "suite"; sourceComponent: SuitePage { sharpness: root.sharpness } }
            Page { name: "insight"; sourceComponent: InsightPage { sharpness: root.sharpness } }
            Page { name: "session"; sourceComponent: SessionPage { sharpness: root.sharpness } }
            Page { name: "settings"; sourceComponent: SettingsPage { sharpness: root.sharpness } }
            QtObject { id: main; readonly property real natural: mainPage.item ? mainPage.item.natural : 0 }

            AlertBar {
                id: alert
                x: 10
                width: 306
                y: tabs.y - panel.extra - height - 6
                usable: !root.compact
            }
            Banner {
                x: 10
                width: 306
                y: tabs.y - height - 6
                visible: Bot.blatant && !root.compact
            }
            TabBar {
                id: tabs
                x: 10
                y: panel.height - height - 10
                width: 306
                visible: !root.compact
            }
        }

        Ask {
            id: ask
            anchors.fill: parent
            corner: glass.corner / root.zoom
        }

        // Sees every press without taking it.
        Item {
            id: watcher
            anchors.fill: parent
            PointHandler {
                onActiveChanged: {
                    if (!active)
                        return glass.letGo();
                    const at = point.position;
                    glass.touch(at.x * root.zoom, at.y * root.zoom);
                    // A press anywhere else takes the keyboard away from what it was on.
                    const on = root.Window.activeFocusItem;
                    if (!on || !on.contains(on.mapFromItem(watcher, at.x, at.y)))
                        root.forceActiveFocus();
                }
            }
        }
    }
}
