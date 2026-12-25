import QtQuick

Scroll {
    id: root
    property string part: "play"
    place: part
    spacing: 6

    component Section: Heading { topPadding: 8; bottomPadding: 2 }

    Choice {
        width: parent.width
        name: "Settings for"
        options: [{ value: "play", label: "Playing" }, { value: "look", label: "Look" }]
        value: root.part
        onChosen: value => root.part = value
    }

    Column {
        width: parent.width
        spacing: 6
        visible: root.part === "play"

        Section { text: "Clicking" }
        Toggle { width: parent.width; text: "Click the big cookie"; setting: "big_cookie" }
        Toggle {
            width: parent.width
            text: "Give me the first go"
            note: "Leaves golden cookies to you and takes them only at the last moment."
            setting: "golden_first"
        }
        Toggle { width: parent.width; text: "Start paused"; setting: "start_paused" }
        Toggle { width: parent.width; text: "Wait while I play myself"; note: "Stops while you use the mouse in the game."; setting: "yield_to_mouse" }
        Slide {
            width: parent.width
            visible: Bot.settings.yield_to_mouse === true
            text: "Carry on after"
            setting: "quiet"
            from: 0.2; to: 5; step: 0.1
            say: v => v.toFixed(1) + " s"
        }

        Section { text: "Buying" }
        Choice {
            width: parent.width
            name: "Buying"
            options: [{ value: "off", label: "Off" }, { value: "ask", label: "Ask me" }, { value: "auto", label: "Automatic" }]
            value: Bot.settings.buying
            onChosen: value => Bot.set("buying", value)
        }
        Column {
            width: parent.width
            spacing: 6
            visible: Bot.settings.buying !== "off"
            Toggle { width: parent.width; text: "Buildings"; setting: "buy_buildings" }
            Toggle { width: parent.width; text: "Upgrades"; setting: "buy_upgrades" }
            Toggle { width: parent.width; visible: Bot.settings.buying === "auto"; text: "Ask before big buys"; note: "The first of a building, and whatever costs ten minutes of income."; setting: "ask_big" }
            Toggle { width: parent.width; text: "Save up for Lucky cookies"; note: "Lucky! pays 15% of your bank, so it keeps enough for a full one."; setting: "lucky_bank" }
            Slide {
                width: parent.width
                text: "Always keep"
                setting: "reserve_minutes"
                from: 0; to: 120; step: 5
                say: v => v === 0 ? "nothing" : v + " min of income"
            }
        }

        Section { text: "Alerts" }
        Toggle {
            width: parent.width
            text: "Tell me when a golden cookie waits"
            note: Bot.settings.golden && !Bot.settings.golden_first ? "They are caught for you, so none waits. Switch on “Give me the first go” as well." : ""
            setting: "alert_golden"
        }
        Toggle { width: parent.width; text: "Tell me about big combos"; setting: "alert_combo" }
        Item {
            width: parent.width
            height: 34
            Words {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - test.width - 10
                text: "Alerts reach you outside this panel too."
                wrapMode: Text.Wrap
                quiet: true
                font.pixelSize: 12
            }
            PushButton {
                id: test
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: "Try one"
                onPressed: Bot.happened("alert", "This is what an alert looks like")
            }
        }
        Toggle { width: parent.width; text: "Tell me when a decision waits"; setting: "reminders" }
    }

    Column {
        width: parent.width
        spacing: 6
        visible: root.part === "look"

        Section { text: "Glass" }
        Row {
            id: swatches
            width: parent.width
            spacing: 6
            Repeater {
                model: ["smoke", "clear", "frost", "honey", "desktop"]
                Rectangle {
                    id: swatch
                    required property string modelData
                    readonly property var colours: Look.themes[modelData]
                    readonly property bool picked: Bot.settings.hud_theme === modelData
                    function pick() { Bot.set("hud_theme", modelData); }
                    width: (swatches.width - 24) / 5
                    height: 46
                    radius: 14
                    color: Qt.alpha(colours.tint, Math.max(0.72, Math.min(0.92, colours.floor + 0.35)))
                    border.width: picked ? 2 : 1
                    border.color: picked ? Look.now.ink : Look.film(0.3)
                    activeFocusOnTab: true
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: colours.name
                    Accessible.checked: picked
                    Accessible.onPressAction: pick()
                    Keys.onSpacePressed: pick()
                    Keys.onReturnPressed: pick()
                    Focus { on: swatch }
                    Rectangle { x: parent.width / 2 - 14; y: 10; width: 28; height: 5; radius: 2.5; color: swatch.colours.hot }
                    Words {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 21
                        text: swatch.colours.name
                        color: swatch.colours.ink
                        font.pixelSize: 11
                        font.weight: Font.Bold
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: swatch.pick()
                    }
                }
            }
        }
        Slide {
            width: parent.width
            text: "Tint"
            setting: "hud_tint"
            from: 0; to: 1; step: 0.05
            say: v => Math.round(v * 100) + "%"
        }
        // These two work on the live picture of the game, which only some desktops can give.
        Toggle { width: parent.width; visible: Look.seesGame; text: "Bend the game behind the glass"; setting: "hud_lens" }
        Slide {
            width: parent.width
            visible: Look.seesGame && Bot.settings.hud_lens === true
            text: "Blur"
            setting: "hud_blur"
            from: 0; to: 1; step: 0.05
            say: v => Math.round(v * 100) + "%"
        }

        Section { text: "Panel" }
        Slide {
            width: parent.width
            text: "Size"
            setting: "hud_scale"
            from: 0.8; to: 1.6; step: 0.05
            live: false
            say: v => Math.round(v * 100) + "%"
        }
        Toggle { width: parent.width; text: "Show recent events"; setting: "hud_events" }
        Toggle { width: parent.width; text: "Glow and flash"; note: "Without it, pages and switches don't slide either."; setting: "hud_flash" }
        Toggle { width: parent.width; text: "Hide when the game is out of sight"; setting: "hud_hide" }
    }

    Item {
        width: parent.width
        height: 38
        Row {
            y: 8
            spacing: 6
            PushButton { visible: root.part === "look"; text: "Put the panel back"; onPressed: Bot.setAll({ hud_x: -1, hud_y: -1 }) }
            PushButton {
                text: "Reset all"
                onPressed: Stage.ask("Put every setting back to how it started? That includes the suite.", "Reset all",
                                     () => {
                                         Bot.send({ do: "reset settings" });
                                         Stage.forgetAll();
                                     })
            }
        }
    }
}
