import QtQuick

// Stands above the tabs on every page while blatant is on, with the way out.
Rectangle {
    id: root
    implicitHeight: 46
    radius: 18
    color: Qt.alpha(Look.wild, Look.now.dark ? 0.30 : 0.42)
    border.width: 1
    border.color: Qt.alpha(Look.wild, 0.8)
    Accessible.role: Accessible.AlertMessage
    Accessible.name: words.text

    Glyph {
        id: bolt
        x: 11
        anchors.verticalCenter: parent.verticalCenter
        width: 16
        height: 16
        name: Bot.sandbox ? "bolt" : "warn"  // a sign of its own, because the two colours can look alike
        pen: 1.8
    }
    Words {
        id: words
        x: 32
        width: parent.width - x - out.width - 15
        anchors.verticalCenter: parent.verticalCenter
        text: Bot.sandbox ? "Blatant, on a copy of your game" : "Blatant, on your real game"
        wrapMode: Text.Wrap
        maximumLineCount: 2
        font.pixelSize: 12
        font.weight: Font.DemiBold
        lineHeight: 0.95
    }
    PushButton {
        id: out
        anchors.right: parent.right
        anchors.rightMargin: 9
        anchors.verticalCenter: parent.verticalCenter
        text: Bot.sandbox ? "Back to my real game" : "Switch off"
        strong: true
        size: 12
        accent: Look.wild
        accentInk: Look.wildInk
        onPressed: Bot.set("blatant", false)
    }
}
