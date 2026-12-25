import QtQuick
import QtQuick.Effects

// The panel's material: a slab that bends, blurs and tints whatever is put `behind` it.
Item {
    id: root
    property real corner: 28
    property real zoom: 1
    property bool shadow: true
    default property alias behind: backdrop.data
    readonly property real margin: 48  // extra picture around the slab for the rim to bend in

    // A colour glowing in from the edge, and one golden pulse of it to call the player
    property color halo: Look.wild
    property real heat: 0
    property real pulse: 0
    readonly property color gold: Look.now.hot
    readonly property real glow: Math.max(heat, pulse)
    readonly property vector4d glowing: Qt.vector4d(halo.r + (gold.r - halo.r) * pulse, halo.g + (gold.g - halo.g) * pulse,
                                                    halo.b + (gold.b - halo.b) * pulse, glow)
    function call() { calling.restart(); }
    SequentialAnimation {
        id: calling
        NumberAnimation { target: root; property: "pulse"; to: 1; duration: 220; easing.type: Easing.OutCubic }
        PauseAnimation { duration: 260 }
        NumberAnimation { target: root; property: "pulse"; to: 0; duration: 1500; easing.type: Easing.InOutQuad }
    }

    // The glass lights up where it is pressed.
    property point touched
    property real lit: 0
    function touch(x, y) {
        if (!Look.lively)
            return;
        touched = Qt.point(x, y);
        dimming.stop();
        lighting.restart();
    }
    function letGo() { dimming.restart(); }
    NumberAnimation { id: lighting; target: root; property: "lit"; to: 0.16; duration: 90 }
    NumberAnimation { id: dimming; target: root; property: "lit"; to: 0; duration: 420; easing.type: Easing.OutQuad }

    RectangularShadow {
        visible: root.shadow
        anchors.fill: parent
        radius: root.corner
        blur: 34
        spread: -2
        offset.y: 12
        color: Qt.rgba(0, 0, 0, 0.38)
    }
    ShaderEffect {
        visible: root.shadow && root.glow > 0 && Look.shaders
        anchors.fill: parent
        anchors.margins: -reach
        property size size: Qt.size(root.width, root.height)
        property real reach: 46
        property real corner: root.corner
        property vector4d colour: Qt.vector4d(root.glowing.x, root.glowing.y, root.glowing.z, 0.75 * root.glow)
        fragmentShader: Qt.resolvedUrl("halo.frag.qsb")
    }

    Item {
        id: backdrop
        width: root.width + root.margin * 2
        height: root.height + root.margin * 2
        clip: true
        visible: false
        layer.enabled: Look.shaders
        layer.smooth: true
        layer.mipmap: true
    }

    ShaderEffect {
        visible: Look.shaders
        anchors.fill: parent
        property var behind: backdrop
        property size size: Qt.size(width, height)
        property real margin: root.margin
        property real corner: root.corner
        property real bend: 34
        property real softness: 4 + 16 * (Bot.settings.hud_blur ?? 0.5)
        property real tintAmount: Look.thickness
        property real shine: Look.now.shine
        property color tint: Look.now.tint
        property vector4d halo: root.glowing
        property vector4d touch: Qt.vector4d(root.touched.x, root.touched.y, root.lit, 90 * root.zoom)
        property real limit: Look.now.limit
        property real zoom: root.zoom
        property real dots: Screen.devicePixelRatio
        fragmentShader: Qt.resolvedUrl("glass.frag.qsb")
    }

    // Without a graphics card there are no shaders, so this is plain tinted glass.
    Rectangle {
        visible: !Look.shaders
        anchors.fill: parent
        radius: root.corner
        color: Qt.alpha(Look.now.tint, Math.max(0.92, Look.thickness))
        border.width: 3 * root.glow
        border.color: Qt.rgba(root.glowing.x, root.glowing.y, root.glowing.z, 1)
        antialiasing: true
    }

    // Without a shadow, pale glass needs an outline to stand out from a pale desktop.
    Rectangle {
        visible: !root.shadow && (Look.shaders || root.glow === 0)
        anchors.fill: parent
        radius: root.corner
        color: "transparent"
        border.color: Qt.rgba(0, 0, 0, 0.22)
        antialiasing: true
    }
}
