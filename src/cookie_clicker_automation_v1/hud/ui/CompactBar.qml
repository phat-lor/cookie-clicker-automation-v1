import QtQuick
import QtQuick.Effects

Row {
    id: root
    signal grow
    spacing: 10
    readonly property var next: Bot.settings.buying === "off" ? null : Bot.status.next || null

    Rectangle {
        id: cookie
        width: 36
        height: 36
        radius: 18
        color: "transparent"
        scale: area.pressed ? 0.94 : 1
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: Bot.status.running ? "Pause" : "Start"
        Accessible.onPressAction: press()
        function press() { Bot.send({ do: "toggle" }); }
        Keys.onSpacePressed: press()
        Keys.onReturnPressed: press()
        Behavior on scale { NumberAnimation { duration: Look.ms(80) } }
        Image {
            anchors.fill: parent
            source: Look.picture("perfectCookie.png")
            sourceSize: Qt.size(108, 108)
            mipmap: true
            opacity: Bot.status.running || Look.shaders ? 1 : 0.5
            layer.enabled: Look.shaders
            layer.effect: MultiEffect { saturation: Bot.status.running ? 0 : -0.85 }
        }
        MouseArea {
            id: area
            anchors.fill: parent
            cursorShape: Qt.PointingHandCursor
            onClicked: cookie.press()
        }
        Focus { on: cookie }
    }
    Column {
        width: root.width - 36 - open.width - 20
        anchors.verticalCenter: parent.verticalCenter
        Words {
            width: parent.width
            font.weight: Font.DemiBold
            text: Bot.gone ? "Waiting for the game"
                : Bot.status.state === "running" ? Math.round(Bot.status.rate || 0) + " clicks a second"
                : Bot.status.state === "asleep" ? "The game is asleep"
                : Bot.status.state === "no cookie" ? "Looking for the cookie" : Bot.headline
        }
        Words {
            width: parent.width
            quiet: true
            font.pixelSize: 12
            color: Stage.alert ? Look.hotText : Bot.blatant ? Look.wildText : Look.now.soft
            text: Stage.alert ? Stage.alert
                : Bot.gone ? "Open this for help"
                : Bot.blatant ? (Bot.sandbox ? "Blatant, on a copy" : "Blatant, real game")
                : Bot.status.state === "asleep" ? "Press “Click here” in it"
                : root.next && root.next.ask ? "Ready to buy: " + root.next.name
                : Bot.status.reminder ? "Open this for a hint"
                : root.next ? (root.next.ask ? "Ready to buy: " : "Next: ") + root.next.name
                : (Bot.status.bank_text || "0") + " cookies"
        }
    }
    PushButton { id: open; anchors.verticalCenter: parent.verticalCenter; text: "Open"; onPressed: root.grow() }
}
