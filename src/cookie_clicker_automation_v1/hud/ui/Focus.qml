import QtQuick

// Outline shown on whatever the keyboard is on. The mouse never moves the keyboard there.
Rectangle {
    required property Item on
    visible: on.activeFocus
    anchors.fill: parent
    anchors.margins: -3
    radius: (parent.radius || 10) + 3
    color: "transparent"
    border.width: 2
    border.color: Look.now.ink
}
