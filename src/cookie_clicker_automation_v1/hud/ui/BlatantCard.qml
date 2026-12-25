import QtQuick

// The master switch for blatant, set apart from everything it governs.
Rectangle {
    id: root
    readonly property bool wanted: Bot.settings.blatant === true
    readonly property bool real: Bot.settings.blatant_real === true
    readonly property string warning: "Cheat in your real game? What you change stays. A restore point is stored first. "
        + (Bot.settings.hold_steam === false
           ? "Steam gets every achievement you win this way, and can't take them back."
           : "From your first cheat on, Steam gets no more achievements from this save, not even fair ones. "
             + "If you take out the in-game part, or open the save on a computer without it, Steam gets all of them, the cheated ones too.")

    implicitHeight: column.implicitHeight + 18
    radius: 16
    color: Qt.alpha(Look.wild, Bot.blatant ? 0.22 : 0.10)
    border.width: 1.5
    border.color: Qt.alpha(Look.wild, 0.75)
    Behavior on color { ColorAnimation { duration: Look.ms(240) } }

    Column {
        id: column
        x: 14
        y: 9
        width: parent.width - 28
        spacing: 4

        Item {
            width: parent.width
            height: 36
            Glyph {
                id: bolt
                anchors.verticalCenter: parent.verticalCenter
                name: "bolt"
                color: Look.wildText
                pen: 1.8
            }
            Toggle {
                x: 27
                width: parent.width - x
                anchors.verticalCenter: parent.verticalCenter
                text: "Blatant mode"
                loud: true
                on: root.wanted
                onFlipped: on => {
                    Stage.expectAnswer();
                    if (on && root.real)
                        Stage.ask(root.warning, "Play for real", () => { Stage.expectAnswer(); Bot.set("blatant", true); }, true);
                    else
                        Bot.set("blatant", on);
                }
                locked: !Bot.inside && !root.wanted
                accent: Look.wild
                Hint { text: "The master switch. It always starts off, and nothing below works without it." }
            }
        }
        Words {
            visible: !Bot.blatant  // from then on the banner says it
            width: parent.width
            wrapMode: Text.Wrap
            font.pixelSize: 12
            bottomPadding: 4
            text: !Bot.inside ? "It needs the game to be connected."
                : root.wanted ? "Switching on."
                : root.real ? "Open cheating on your real game. A restore point is stored first."
                : "Open cheating on a copy of your game. Switch it off to get the real one back."
        }
        Toggle {
            width: parent.width
            text: "Play for real"
            on: root.real
            accent: Look.wrath
            onFlipped: on => {
                if (!on || !Bot.blatant)
                    Bot.set("blatant_real", on);
                else
                    Stage.ask("What you did on the copy is dropped. " + root.warning, "Play for real", () => Bot.set("blatant_real", true), true);
            }
            Hint { text: "Uses your real game instead of a copy." }
        }
        Toggle {
            width: parent.width
            text: "Hold back Steam achievements"
            on: Bot.settings.hold_steam !== false
            accent: Look.wild
            onFlipped: on => {
                if (on)
                    Bot.set("hold_steam", true);
                else
                    Stage.ask("Let Steam have what you win while playing blatant for real? It keeps achievements for good.",
                              "Let Steam have it", () => Bot.set("hold_steam", false), true);
            }
            Hint { text: Bot.suite.steam_held ? "Steam gets no achievements right now."
                    : Bot.settings.hold_steam !== false ? "Steam can't take achievements back, so cheating doesn't earn any."
                    : "What you win for real goes to Steam for good. A copy never counts." }
        }
    }
}
