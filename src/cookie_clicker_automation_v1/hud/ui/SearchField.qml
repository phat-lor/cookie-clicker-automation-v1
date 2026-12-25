import QtQuick

// Finds features by name. It is small until it is used, then it takes the whole row.
Rectangle {
    id: root
    readonly property bool busy: words.activeFocus || words.text !== ""
    signal finished  // the keyboard wants to go on elsewhere
    function start() {
        words.forceActiveFocus();
        words.selectAll();
    }
    function clear() {
        pause.stop();
        words.text = Stage.search = "";
    }

    implicitHeight: 34
    radius: height / 2
    color: Look.well
    border.width: words.activeFocus ? 2 : 1
    border.color: words.activeFocus ? Look.now.ink : Look.edge

    Glyph {
        x: 10
        anchors.verticalCenter: parent.verticalCenter
        width: 15
        height: 15
        name: "find"
        color: Look.now.soft
    }
    TextInput {
        id: words
        x: 31
        width: parent.width - x - (wipe.visible ? 32 : 12)
        height: parent.height
        verticalAlignment: TextInput.AlignVCenter
        clip: true
        activeFocusOnTab: true
        color: Look.now.ink
        selectionColor: Look.now.hot
        selectedTextColor: Look.now.onHot
        font.family: Look.plain
        font.pixelSize: 13
        font.weight: Font.Medium
        maximumLength: 40
        Accessible.role: Accessible.EditableText
        Accessible.name: "Search for a feature"
        onTextEdited: pause.restart()
        onAccepted: { pause.stop(); Stage.search = text; }
        Keys.onEscapePressed: {
            root.clear();
            root.finished();
        }
        Component.onCompleted: text = Stage.search
        Timer { id: pause; interval: 120; onTriggered: Stage.search = words.text }
    }
    Words {
        x: 31
        anchors.verticalCenter: parent.verticalCenter
        visible: words.text === ""
        text: "Search"
        quiet: true
    }
    RoundButton {
        id: wipe
        visible: words.text !== ""
        anchors.right: parent.right
        anchors.rightMargin: 4
        anchors.verticalCenter: parent.verticalCenter
        text: "Clear"
        glyph: "close"
        onPressed: root.clear()
    }
}
