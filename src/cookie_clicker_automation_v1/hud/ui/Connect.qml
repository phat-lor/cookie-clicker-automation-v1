import QtQuick

// What to do when the part inside the game is missing, old, or not running.
Notice {
    id: root
    readonly property bool missing: Bot.status.installed === false
    readonly property bool old: !missing && Bot.status.outdated === true

    text: old ? "Update the in-game part. Restart Cookie Clicker afterwards."
        : Bot.status.help || "Open Cookie Clicker in Steam."
    action: missing ? (busy.running ? "Setting up" : "Set up") : old ? (busy.running ? "Updating" : "Update") : ""
    strong: true
    onActed: {
        busy.restart();
        Bot.send({ do: "install" });
    }
    Timer { id: busy; interval: 4000 }
}
