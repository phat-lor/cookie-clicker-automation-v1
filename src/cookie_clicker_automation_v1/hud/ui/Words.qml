import QtQuick

Text {
    textFormat: Text.PlainText  // words from the game are never markup, which could even fetch pictures
    property bool quiet: false
    property bool steady: false  // figures of equal width, for numbers that change
    color: quiet ? Look.now.soft : Look.now.ink
    font.family: Look.plain
    font.pixelSize: 13
    font.weight: Font.Medium
    font.features: steady ? { "tnum": 1 } : {}
    elide: Text.ElideRight
}
