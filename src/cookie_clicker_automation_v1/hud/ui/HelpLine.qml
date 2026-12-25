import QtQuick

// Says what is under the pointer or the keyboard. Right after a button was pressed, it says what came of it.
Item {
    id: root
    property string otherwise  // when nothing is pointed at
    implicitHeight: Stage.alert ? 0 : 46  // three lines, which the longest explanations need
    visible: !Stage.alert
    Accessible.role: Accessible.StaticText
    Accessible.name: words.text

    Glyph {
        id: tick
        visible: Stage.answer !== ""
        width: 14
        height: 14
        anchors.verticalCenter: parent.verticalCenter
        name: "other"
        color: Look.now.soft
    }
    Words {
        id: words
        x: tick.visible ? 20 : 0
        width: parent.width - x
        height: parent.height
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.Wrap
        maximumLineCount: 3
        font.pixelSize: 12
        quiet: Stage.answer === "" && Stage.help === ""
        text: Stage.answer || Stage.help || root.otherwise
    }
}
