import QtQuick

// A slider bound to one of the bot's settings, or to `value` and `moved`. `say` turns the value into words.
// Typing a number while it is focused, or pressing the value, sets it exactly.
Item {
    id: root
    property string text
    property string setting
    property real from: 0
    property real to: 1
    property real step: 0.1
    property real value: Bot.settings[setting] ?? from
    property var say: value => value
    property bool live: true  // false waits until the handle is let go
    property bool locked: reason !== ""  // it can't be used right now
    property string reason  // and this is why
    property color accent: Look.now.hot
    signal moved(real value)

    property real dragged: NaN
    readonly property real shown: isNaN(dragged) ? value : dragged
    readonly property int places: Math.min(4, (String(step).split(".")[1] || "").length)
    // A range from 1 to 10,000 would squeeze all useful values into the first pixels, so it grows by steps.
    readonly property bool growing: from > 0 && to / from >= 400

    function share(v) {
        const part = growing ? Math.log(v / from) / Math.log(to / from) : (v - from) / (to - from);
        return Math.max(0, Math.min(1, part || 0));
    }
    function near(raw) {
        const next = from + Math.round((raw - from) / step) * step;
        return Number(Math.max(from, Math.min(to, next)).toFixed(places));
    }
    function at(part) {
        const v = near(growing ? from * Math.pow(to / from, part) : from + part * (to - from));
        // Round numbers are easier to hit on a growing scale.
        return growing && v > 100 * step ? near(Number(v.toPrecision(2))) : v;
    }
    function put(next) {
        if (locked)
            return;
        if (setting)
            Bot.set(setting, next);
        else
            moved(next);
    }
    function nudge(way) {
        const v = shown;
        const next = growing ? at(Math.max(0, Math.min(1, share(v) + way * 0.02))) : near(v + way * step);
        put(next === v ? near(v + way * step) : next);
    }
    function type(first) {
        if (locked)
            return;
        typed.text = first;
        typed.visible = true;
        typed.forceActiveFocus();
        if (first === String(near(shown)))
            typed.selectAll();
    }

    implicitHeight: Math.max(44, words.implicitHeight + 26)
    activeFocusOnTab: true
    Accessible.role: Accessible.Slider
    Accessible.name: text + ": " + say(shown)
    Accessible.description: reason
    Accessible.onIncreaseAction: nudge(1)
    Accessible.onDecreaseAction: nudge(-1)
    Keys.onLeftPressed: nudge(-1)
    Keys.onRightPressed: nudge(1)
    Keys.onReturnPressed: type(String(near(shown)))
    Keys.onEnterPressed: type(String(near(shown)))
    Keys.onPressed: event => {
        if (event.key === Qt.Key_Home || event.key === Qt.Key_End) {
            event.accepted = true;
            return put(event.key === Qt.Key_Home ? from : to);
        }
        if (!/^[-0-9.,]$/.test(event.text) || event.modifiers & Qt.ControlModifier)
            return;
        event.accepted = true;
        type(event.text);
    }
    Focus { on: root }

    Named {
        id: words
        y: 3
        width: parent.width - said.width - 8
        text: root.text
        reason: root.reason
        dim: root.locked
    }
    Words {
        id: said
        y: 3
        anchors.right: parent.right
        visible: !typed.visible
        opacity: root.locked ? Look.dim : 1
        text: root.say(root.shown)
        quiet: !valueArea.containsMouse
        steady: true
        MouseArea {
            id: valueArea
            anchors.fill: parent
            anchors.margins: -4
            hoverEnabled: true
            cursorShape: Qt.IBeamCursor
            onClicked: root.type(String(root.near(root.shown)))
        }
    }
    Rectangle {
        visible: typed.visible
        anchors.fill: typed
        anchors.margins: -3
        anchors.leftMargin: -8
        anchors.rightMargin: -8
        radius: 9
        color: Look.raised
        border.width: 1.5
        border.color: Look.now.ink
    }
    TextInput {
        id: typed
        visible: false
        y: 3
        anchors.right: parent.right
        anchors.rightMargin: 8
        width: Math.max(44, contentWidth + 4)
        horizontalAlignment: TextInput.AlignRight
        color: Look.now.ink
        selectionColor: root.accent
        selectedTextColor: Look.now.onHot
        font: said.font
        validator: RegularExpressionValidator { regularExpression: /-?[0-9]*[.,]?[0-9]*/ }
        inputMethodHints: Qt.ImhFormattedNumbersOnly
        function close(keep) {
            if (!visible)
                return;
            const number = parseFloat(text.replace(",", "."));
            const hadFocus = activeFocus;
            visible = false;
            if (keep && !isNaN(number))
                root.put(root.near(number));
            if (hadFocus)
                root.forceActiveFocus();
        }
        Keys.onReturnPressed: close(true)
        Keys.onEnterPressed: close(true)
        onActiveFocusChanged: if (!activeFocus) close(true)
        Keys.onEscapePressed: close(false)
    }
    Rectangle {
        id: rail
        y: root.height - 15
        width: parent.width
        height: 6
        radius: 3
        opacity: root.locked ? Look.dim : 1
        color: Look.track
        Rectangle {
            width: knob.x + knob.width / 2
            height: parent.height
            radius: 3
            color: root.accent
        }
        Rectangle {
            id: knob
            x: root.share(root.shown) * (rail.width - width)
            anchors.verticalCenter: parent.verticalCenter
            width: 26
            height: 18
            radius: 9
            color: "#ffffff"
            scale: rub.pressed ? 1.12 : 1
            Behavior on scale { NumberAnimation { duration: Look.ms(110); easing.type: Easing.OutCubic } }
        }
    }
    MouseArea {
        id: rub
        anchors.fill: rail
        anchors.margins: -9
        enabled: !root.locked
        cursorShape: Qt.PointingHandCursor
        preventStealing: true
        function follow(x) {
            root.dragged = root.at(Math.max(0, Math.min(1, (x - 9 - knob.width / 2) / (rail.width - knob.width))));
            if (root.live && root.dragged !== root.value)
                root.put(root.dragged);
        }
        onPressed: mouse => follow(mouse.x)
        onPositionChanged: mouse => follow(mouse.x)
        onReleased: { root.put(root.dragged); root.dragged = NaN; }
        onCanceled: root.dragged = NaN
    }
}
