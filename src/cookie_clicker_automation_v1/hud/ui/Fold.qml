import QtQuick

// A heading that opens and closes what is under it.
Column {
    id: root
    property string title
    property string note  // beside the title, such as how many are on
    property bool noteStands: false  // the note matters, so it is not quiet
    property bool open: false
    property bool foldable: true
    property bool ruled: false  // with a thin line above it
    property color accent: Look.now.ink
    property Component body
    property alias aside: aside.data  // instead of a note, something of the page's own
    readonly property alias item: loader.item
    signal turned(bool open)

    function turn() {
        if (!foldable)
            return;
        sliding.restart();
        turned(!open);
    }

    FocusScope {
        width: parent.width
        height: 38
        Rectangle { visible: root.ruled; x: 14; width: parent.width - 28; height: 1; color: Look.film(0.12) }
        Rectangle {
            id: head
            anchors.fill: parent
            anchors.margins: 2
            anchors.leftMargin: 4
            anchors.rightMargin: 4
            radius: 12
            focus: true
            activeFocusOnTab: root.foldable
            color: area.containsMouse && root.foldable ? Look.film(0.05) : "transparent"
            Accessible.role: Accessible.Button
            Accessible.name: root.title + (root.note ? ", " + root.note : "") + (!root.foldable ? "" : root.open ? ", open" : ", closed")
            Accessible.onPressAction: root.turn()
            Keys.onSpacePressed: root.turn()
            Keys.onReturnPressed: root.turn()
            Keys.onEnterPressed: root.turn()
            Keys.onRightPressed: if (!root.open) root.turn()
            Keys.onLeftPressed: if (root.open) root.turn()

            Glyph {
                id: arrow
                visible: root.foldable
                x: 6
                anchors.verticalCenter: parent.verticalCenter
                width: 12
                height: 12
                name: "more"
                color: Look.now.soft
                rotation: root.open ? 90 : 0
                Behavior on rotation { NumberAnimation { duration: Look.ms(180); easing.type: Easing.OutCubic } }
            }
            Words {
                id: title
                x: root.foldable ? 24 : 8
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, parent.width - x - 60)
                text: root.title
                font.weight: Font.DemiBold
            }
            Words {
                anchors.right: parent.right
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                width: Math.min(implicitWidth, parent.width - title.x - title.width - 20)
                text: root.note
                color: root.noteStands ? root.accent : area.containsMouse ? Look.now.ink : Look.now.soft
                font.pixelSize: 12
            }
            Row {
                id: aside
                visible: root.note === ""
                anchors.right: parent.right
                anchors.rightMargin: 8
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
            }
            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: root.foldable ? Qt.PointingHandCursor : Qt.ArrowCursor
                onClicked: root.turn()
            }
            Focus { on: head }
        }
    }

    Timer { id: sliding; interval: Look.ms(230); onTriggered: if (root.open) Stage.reveal(root) }
    Item {
        width: parent.width
        height: root.open && loader.item ? loader.item.implicitHeight : 0
        visible: height > 0
        clip: sliding.running
        Behavior on height { enabled: sliding.running; NumberAnimation { duration: Look.ms(200); easing.type: Easing.OutCubic } }
        Loader {
            id: loader
            width: parent.width
            active: root.open || sliding.running
            sourceComponent: root.body
            opacity: root.open ? 1 : 0
            Behavior on opacity { enabled: sliding.running; NumberAnimation { duration: Look.ms(160) } }
        }
    }
}
