#!/bin/sh
# Double-click to start. Runs the project from the folder above this one, using uv.

# A uv that was only just installed may not be on the PATH yet.
PATH="$PATH:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin"

stop() {
    printf '\n%s\n\n' "$1"
    if [ -t 0 ]; then
        printf 'Press Enter to close. '
        read -r _
    fi
    exit 1
}

cd "$(dirname "$0")/.." && [ -f pyproject.toml ] || stop "Can't find the project. Keep this file in its launchers folder."

command -v uv >/dev/null 2>&1 || stop "This needs uv, a free tool that runs Python programs. It isn't installed yet.

If you use Homebrew, open Terminal and type:   brew install uv
Otherwise follow the Mac steps on this page:   https://docs.astral.sh/uv/getting-started/installation/

Then double-click this file again."

echo "Starting. The first time takes a few minutes, because uv fetches the parts it needs."
uv run --frozen --no-dev cookie-clicker-automation-v1 "$@" ||
    stop "It stopped with a problem. The lines above say what went wrong."
