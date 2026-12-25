import QtQuick

Text {
    textFormat: Text.PlainText  // words from the game are never markup, which could even fetch pictures
    color: Look.now.ink
    font.family: Look.plain
    font.weight: Font.Bold
    font.pixelSize: 16
    Accessible.role: Accessible.Heading
    Accessible.name: text
}
