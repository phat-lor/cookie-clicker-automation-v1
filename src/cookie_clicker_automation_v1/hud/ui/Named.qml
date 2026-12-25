import QtQuick

// A control's name. If it can't be used, it goes dim and the reason stands below it.
Column {
    id: root
    property string text
    property string reason
    property bool dim: reason !== ""
    property bool loud: false
    spacing: 1
    Words {
        width: parent.width
        text: root.text
        wrapMode: Text.Wrap
        maximumLineCount: 2
        opacity: root.dim ? Look.dim : 1
        font.pixelSize: root.loud ? 15 : 13
        font.weight: root.loud ? Font.Bold : Font.Medium
    }
    Words {
        visible: root.reason !== ""
        width: parent.width
        text: root.reason
        wrapMode: Text.Wrap
        maximumLineCount: 3
        quiet: true
        font.pixelSize: 12
    }
}
