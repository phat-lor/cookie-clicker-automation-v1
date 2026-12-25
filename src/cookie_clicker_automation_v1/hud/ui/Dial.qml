import QtQuick
import QtQuick.Effects

// The cookie is the control: turn it to set the pace, press it to start or pause.
// Marks light up to show how fast it is really clicking.
Item {
    id: root
    readonly property int fastest: 45
    readonly property real sweep: 280
    property int turning: 0  // pace while being dragged, 0 otherwise
    readonly property int pace: turning || Math.round(Bot.settings.rate || 1)
    readonly property bool on: Bot.status.running === true
    property real glow: 0  // something was caught
    property real wave: 1  // how far its ring has run, 0 to 1

    function angleFor(rate) { return -sweep / 2 + sweep * (rate - 1) / (fastest - 1); }
    function setPace(rate) { Bot.set("rate", Math.max(1, Math.min(fastest, Math.round(rate)))); }

    implicitWidth: 136
    implicitHeight: 136
    activeFocusOnTab: true
    Accessible.role: Accessible.Dial
    Accessible.name: (on ? "Running" : "Paused") + ", " + pace + " clicks a second"
    Accessible.onPressAction: Bot.send({ do: "toggle" })
    Accessible.onIncreaseAction: setPace(pace + 1)
    Accessible.onDecreaseAction: setPace(pace - 1)
    Keys.onUpPressed: setPace(pace + 1)
    Keys.onRightPressed: setPace(pace + 1)
    Keys.onDownPressed: setPace(pace - 1)
    Keys.onLeftPressed: setPace(pace - 1)
    Keys.onSpacePressed: Bot.send({ do: "toggle" })
    Keys.onReturnPressed: Bot.send({ do: "toggle" })

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: Look.well
        border.width: 1
        border.color: Look.edge
        Focus { on: root }
    }
    // Light wells up from behind the cookie, and a ring runs out to the marks.
    RectangularShadow {
        visible: Look.shaders && root.glow > 0
        anchors.centerIn: parent
        width: cookie.width
        height: width
        radius: width / 2
        blur: 24
        spread: 3
        color: Look.now.hot
        opacity: root.glow
    }
    Rectangle {
        visible: root.wave < 1
        anchors.centerIn: parent
        width: cookie.width + (root.width - cookie.width) * root.wave
        height: width
        radius: width / 2
        color: "transparent"
        border.width: 2
        border.color: Look.now.hot
        opacity: 1 - root.wave
    }

    Repeater {
        model: root.fastest
        Rectangle {
            required property int index
            readonly property bool lit: index < Math.round(Bot.status.rate || 0)
            x: root.width / 2 - width / 2
            y: 5
            width: 3
            height: 9
            radius: 2
            color: lit ? Look.now.hot : Look.track
            transform: Rotation {
                origin.x: 1.5
                origin.y: root.height / 2 - 5
                angle: root.angleFor(index + 1)
            }
        }
    }

    // Pointer at the chosen pace
    Rectangle {
        x: root.width / 2 - 3
        y: 1
        width: 6
        height: 17
        radius: 3
        color: Look.now.ink
        transform: Rotation {
            origin.x: 3
            origin.y: root.height / 2 - 1
            angle: root.angleFor(root.pace)
            Behavior on angle { enabled: !root.turning; NumberAnimation { duration: Look.ms(260); easing.type: Easing.OutCubic } }
        }
    }

    Image {
        id: cookie
        anchors.centerIn: parent
        width: 92
        height: 92
        source: Look.picture("perfectCookie.png")
        sourceSize: Qt.size(276, 276)
        smooth: true
        mipmap: true
        rotation: root.angleFor(root.pace)
        scale: area.pressed ? 0.95 : (area.containsMouse ? 1.03 : 1)
        Behavior on scale { NumberAnimation { duration: Look.ms(80) } }
        Behavior on rotation { enabled: !root.turning; NumberAnimation { duration: Look.ms(260); easing.type: Easing.OutCubic } }
        opacity: root.on || Look.shaders ? 1 : 0.5
        layer.enabled: Look.shaders
        layer.smooth: true
        layer.effect: MultiEffect {
            saturation: root.on ? 0 : -0.85
            brightness: root.on ? 0 : -0.05
        }
    }

    MouseArea {
        id: area
        property point start
        property bool moved: false
        anchors.fill: parent
        hoverEnabled: true
        preventStealing: true
        cursorShape: Qt.PointingHandCursor
        function paceAt(x, y) {
            const angle = Math.atan2(x - width / 2, height / 2 - y) * 180 / Math.PI;
            const share = (Math.max(-root.sweep / 2, Math.min(root.sweep / 2, angle)) + root.sweep / 2) / root.sweep;
            return Math.max(1, Math.round(1 + share * (root.fastest - 1)));
        }
        onPressed: mouse => { start = Qt.point(mouse.x, mouse.y); moved = false; }
        onPositionChanged: mouse => {
            if (!pressed)
                return;
            if (!moved && Math.hypot(mouse.x - start.x, mouse.y - start.y) < 6)
                return;
            moved = true;
            const next = paceAt(mouse.x, mouse.y);
            if (next !== root.turning) {
                root.turning = next;
                root.setPace(next);
            }
        }
        onReleased: {
            if (!moved)
                Bot.send({ do: "toggle" });
            root.turning = 0;
        }
        onCanceled: root.turning = 0
        onWheel: wheel => root.setPace(root.pace + (wheel.angleDelta.y > 0 ? 1 : -1))
    }

    ParallelAnimation {
        id: flash
        NumberAnimation { target: root; property: "wave"; from: 0; to: 1; duration: Look.ms(700); easing.type: Easing.OutCubic }
        SequentialAnimation {
            NumberAnimation { target: root; property: "glow"; to: 1; duration: Look.ms(110); easing.type: Easing.OutQuad }
            NumberAnimation { target: root; property: "glow"; to: 0; duration: Look.ms(900); easing.type: Easing.InOutQuad }
        }
    }
    Connections {
        target: Bot
        function onHappened(kind) {
            if (Look.lively && (kind === "golden cookie" || kind === "reindeer"))
                flash.restart();
        }
    }
}
