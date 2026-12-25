import QtQuick

// Groups of features on one sheet, with thin lines between them.
Rectangle {
    id: root
    property var groups: []
    property bool searching: false
    height: column.implicitHeight
    radius: 16
    color: Look.well
    Column {
        id: column
        width: parent.width
        Repeater {
            model: root.groups
            SuiteGroup {
                required property var modelData
                required property int index
                group: modelData
                first: index === 0
                ruled: index > 0
                searching: root.searching
            }
        }
    }
}
