import QtQuick

// What the game itself doesn't show, or hides in menus. The part inside the game decides what is worth telling and in which order.
Item {
    id: root
    property real sharpness: 1

    ListModel { id: groups }  // { name, ids, starts }
    readonly property var given: Bot.cardList
    onGivenChanged: arrange()
    Component.onCompleted: arrange()

    // Groups are moved and not built again, so nothing flickers and the view can stay where it is.
    function arrange() {
        const names = [], cards = {};
        for (const card of given) {
            if (!cards[card.group])
                names.push(card.group);
            (cards[card.group] = cards[card.group] || []).push(card.id);
        }
        let above = 0;
        names.forEach((name, at) => {
            const ids = JSON.stringify(cards[name]);
            let from = at;
            while (from < groups.count && groups.get(from).name !== name)
                from++;
            if (from === groups.count) {
                groups.insert(at, { name: name, ids: ids, starts: above < 10 });  // the rest of a big game starts closed
            } else {
                if (from !== at)
                    groups.move(from, at, 1);
                groups.setProperty(at, "ids", ids);
                if (above < 10)
                    groups.setProperty(at, "starts", true);  // it moved up because it needs the player
            }
            above += cards[name].length;
        });
        if (groups.count > names.length)
            groups.remove(names.length, groups.count - names.length);
    }

    Scroll {
        id: list
        width: parent.width
        height: help.y - 2
        sharpness: root.sharpness
        spacing: 10
        Connect {
            width: parent.width
            visible: !Bot.inside
        }
        Words {
            width: parent.width
            visible: groups.count === 0
            text: "Timers, goals and what pays off next appear here once the game is connected."
            wrapMode: Text.Wrap
            quiet: true
        }
        Repeater {
            model: groups
            Rectangle {
                id: box
                required property string name
                required property string ids
                required property bool starts
                readonly property var cards: JSON.parse(ids)
                function count(tone) { return cards.filter(id => Bot.cards[id]?.tone === tone).length; }
                readonly property bool marked: cards.some(id => Bot.cards[id]?.tone)
                width: list.room
                height: fold.implicitHeight
                radius: 16
                color: Look.well
                Fold {
                    id: fold
                    width: parent.width
                    title: box.name || "Right now"
                    open: Stage.folds["insight " + box.name] ?? box.starts
                    onTurned: open => Stage.fold("insight " + box.name, open)
                    // Closed groups still say what is waiting in them.
                    aside: Repeater {
                        model: fold.open ? [] : ["warn", "good"]
                        Row {
                            id: sign
                            required property string modelData
                            readonly property int number: box.count(modelData)
                            visible: number > 0
                            spacing: 3
                            Glyph { width: 13; height: 13; y: 1; name: sign.modelData; color: Look.tone(sign.modelData); pen: 1.8 }
                            Words { text: sign.number; color: Look.tone(sign.modelData); font.pixelSize: 12; steady: true; rightPadding: 4 }
                        }
                    }
                    body: Column {
                        width: fold.width
                        bottomPadding: 6
                        Repeater {
                            model: box.cards
                            InsightCard {
                                required property string modelData
                                cardId: modelData
                                indented: box.marked
                                x: 4
                                width: fold.width - 8
                            }
                        }
                    }
                }
            }
        }
    }
    HelpLine {
        id: help
        x: 10
        y: parent.height - height
        width: parent.width - 20
        otherwise: groups.count === 0 ? "" : Stage.pins.length < Stage.mostPins ? "Point at a line to see what it means. Press it to pin it to the Play page."
            : "Three pins fit on the Play page. Press one of them to take it off."
    }
}
