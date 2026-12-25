#!/bin/sh
# Double-click to start. Runs the project from the folder above this one, using uv.

# A uv that was only just installed may not be on the PATH yet.
PATH="$PATH:$HOME/.local/bin:$HOME/.cargo/bin"

stop() {
    printf '\n%s\n\n' "$1"
    # Started from a file manager there may be no terminal to read.
    [ -t 1 ] || notify-send "Cookie Clicker Automation" "$1" 2>/dev/null
    if [ -t 0 ]; then
        printf 'Press Enter to close. '
        read -r _
    fi
    exit 1
}

cd "$(dirname "$0")/.." && [ -f pyproject.toml ] || stop "Can't find the project. Keep this file in its launchers folder."

command -v uv >/dev/null 2>&1 || stop "This needs uv, a free tool that runs Python programs. It isn't installed yet.

Look for uv in your system's software store or package manager,
or follow the steps on this page:   https://docs.astral.sh/uv/getting-started/installation/

Then double-click this file again."

echo "Starting. The first time takes a few minutes, because uv fetches the parts it needs."
# Only Quickshell on Hyprland is sure to show the HUD. Elsewhere it may need a window, and that a package.
window_hud="--extra window-hud"
[ -n "$HYPRLAND_INSTANCE_SIGNATURE" ] && command -v quickshell >/dev/null 2>&1 && window_hud=
# shellcheck disable=SC2086
if [ -t 1 ]; then
    uv run --frozen --no-dev $window_hud cookie-clicker-automation-v1 "$@" ||
        stop "It stopped with a problem. The lines above say what went wrong."
else  # started from a file manager, so nobody sees what is written here
    notify-send "Cookie Clicker Automation" "Starting. The first time takes a few minutes." 2>/dev/null
    problem=$(uv run --frozen --no-dev $window_hud cookie-clicker-automation-v1 "$@" 2>&1 >/dev/null) ||
        stop "$(printf '%s' "$problem" | tail -n 1)"
fi
