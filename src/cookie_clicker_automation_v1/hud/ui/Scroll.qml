import QtQuick

// A column that scrolls when it has to, and fades out towards its ends.
Item {
    id: root
    default property alias content: column.data
    property alias spacing: column.spacing
    readonly property real natural: column.implicitHeight + edge * 2
    readonly property real side: 10  // beside the column, for focus outlines and the scroll mark
    readonly property real room: width - side * 2
    readonly property real edge: 4  // above and below it, for the same reason
    readonly property bool scrolls: view.contentHeight > view.height + 1
    readonly property alias at: view.contentY
    property real sharpness: 1  // pixels of the screen for each of ours

    // A page can show several lists in turn. Each keeps its own position under its own name.
    property string place: ""
    property string lastPlace: ""
    property var places: ({})
    onPlaceChanged: {
        places[lastPlace] = view.contentY;
        lastPlace = place;
        Qt.callLater(goTo, places[place] || 0);
    }
    Component.onCompleted: lastPlace = place

    function goTo(y, slowly) {
        const to = Math.max(0, Math.min(view.contentHeight - view.height, y));
        glide.stop();
        if (slowly) {
            glide.to = to;
            glide.start();
        } else
            view.contentY = to;
    }

    // What is at the top of the view stays there when something above it grows, shrinks or changes places.
    property Item anchor: null
    property real offset: 0
    property bool holding: false
    function findAnchor() {
        let first = null;
        if (view.contentY >= 1)
            for (const child of column.children)
                if (child.visible && child.height > 0 && child.y + child.height > view.contentY && (!first || child.y < first.y))
                    first = child;
        anchor = first;
        offset = first ? first.y - view.contentY : 0;
    }
    function hold() {
        if (!anchor || !anchor.visible || glide.running || Math.abs(anchor.y - offset - view.contentY) < 0.5)
            return;
        holding = true;
        goTo(anchor.y - offset);
        holding = false;
    }

    // Scroll just far enough to see all of this item, or its top if it is too tall.
    function show(item, slowly) {
        const top = item.mapToItem(column, 0, 0).y + edge;
        const lowest = top + item.height + 14 - view.height;
        goTo(Math.min(Math.max(view.contentY, lowest), top - 14), slowly);
    }

    // The keyboard only ever moves to things that can be seen.
    function has(item) {
        for (; item; item = item.parent)
            if (item === column)
                return true;
        return false;
    }
    readonly property Item keyboardOn: Window.activeFocusItem
    onKeyboardOnChanged: if (has(keyboardOn)) show(keyboardOn, true)
    Connections {
        target: Stage
        function onReveal(item) { if (root.has(item)) root.show(item, true); }
        function onTurned(pages) { if (root.visible && root.scrolls) root.goTo(view.contentY + pages * (view.height - 40), true); }
    }

    Flickable {
        id: view
        anchors.fill: parent
        contentHeight: root.natural
        onContentYChanged: if (!root.holding) root.findAnchor()
        interactive: root.scrolls
        acceptedButtons: Qt.NoButton  // a mouse drags the panel, and scrolls with its wheel
        boundsBehavior: Flickable.StopAtBounds
        clip: root.scrolls

        layer.enabled: root.scrolls && Look.shaders
        layer.smooth: true
        layer.textureSize: Qt.size(Math.ceil(width * root.sharpness), Math.ceil(height * root.sharpness))
        layer.effect: ShaderEffect {
            property real tall: view.height
            property real above: Math.min(20, view.contentY)
            property real below: Math.min(20, view.contentHeight - view.height - view.contentY)
            fragmentShader: Qt.resolvedUrl("fade.frag.qsb")
        }

        Column {
            id: column
            x: root.side
            y: root.edge
            width: root.width - root.side * 2
            onPositioningComplete: root.hold()
        }
        NumberAnimation { id: glide; target: view; property: "contentY"; duration: Look.ms(200); easing.type: Easing.OutCubic }
    }

    // How far down the page is. It can be dragged.
    Rectangle {
        id: mark
        visible: root.scrolls
        readonly property real way: root.height - height - 8
        x: root.width - 5
        y: 4 + way * Math.max(0, Math.min(1, view.contentY / Math.max(1, view.contentHeight - view.height)))
        width: 3
        height: Math.max(28, (root.height - 8) * view.height / Math.max(1, view.contentHeight))
        radius: 1.5
        color: Look.now.ink
        opacity: grip.pressed ? 0.8 : grip.containsMouse ? 0.6 : 0.3
        MouseArea {
            id: grip
            property real from
            anchors.fill: parent
            anchors.margins: -5
            hoverEnabled: true
            preventStealing: true
            onPressed: mouse => from = mouse.y
            onPositionChanged: mouse => {
                if (pressed)
                    root.goTo(view.contentY + (mouse.y - from) * (view.contentHeight - view.height) / Math.max(1, mark.way));
            }
        }
    }
}
