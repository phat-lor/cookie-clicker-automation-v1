import QtQuick

// Explains its parent in the help line, while it or something in it is pointed at or focused.
HoverHandler {
    id: root
    property string text
    readonly property bool focused: {
        for (let item = Stage.focused; item; item = item.parent)
            if (item === parent)
                return true;
        return false;
    }
    property bool over: false  // the pointer is on it, as its own mouse area sees it
    readonly property bool wanted: hovered || over || focused
    onWantedChanged: tell()
    onTextChanged: if (parent && Stage.helper === parent) Stage.help = text
    function tell() { wanted ? Stage.explain(parent, text) : Stage.forget(parent); }
}
