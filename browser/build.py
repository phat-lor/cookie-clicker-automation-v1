"""Join companion.js and the shared feature files into each version. Run: python browser/build.py

Add --check to see whether the versions are up to date, without writing anything.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOD = HERE.parent / "src/cookie_clicker_automation_v1/mod"
# In the order the Steam mod joins them. Each file holds one function with this name.
PARTS = {
    "vault": "makeVault",
    "blatant": "makeBlatant",
    "unlocks": "makeUnlocks",
    "autopilot": "makeAutopilot",
    "minigames": "makeMinigames",
    "insight": "makeInsight",
}
USERSCRIPT = """\
// ==UserScript==
// @name         Cookie Clicker Automation v1
// @namespace    cookie-clicker-automation-v1
// @version      {version}
// @description  Plays the dull parts of Cookie Clicker fairly. Autopilot and a blatant mode are there if you switch them on.
// @match        *://orteil.dashnet.org/cookieclicker/
// @match        *://cookieclicker.eu/cookieclicker/
// @run-at       document-idle
// @noframes
// @grant        none
// ==/UserScript==

"""
CONSOLE = """\
// Paste all of this into the browser console on the Cookie Clicker page, then press Enter.
// Read any script before you paste it into a console, this one included.
"""
STEAM = "// A stand-alone Steam mod. Don't use it together with the Python version. See browser/README.md.\n"
INFO = {
    "Name": "Cookie Clicker Automation v1, stand-alone",
    "ID": "cookie clicker automation v1 stand alone",
    "Author": "You",
    "Description": "Plays the dull parts fairly and leaves the decisions to you, with optional extras. "
                   "Needs nothing else. Do not use together with the Python version.",
    "ModVersion": 1,
    "GameVersion": 2.053,
    "Date": "25/12/2026",
    "Dependencies": [],
    "AllowSteamAchievs": 1,
}


def check(code, name):
    """Stop if a script can't be read, because one bad file would take all the others down with it."""
    node = shutil.which("node")
    if node:
        done = subprocess.run([node, "--check", "-"], check=False, input=code, capture_output=True, text=True, encoding="utf-8")
        if done.returncode:
            raise SystemExit(f"{name} has a mistake in it, so nothing was built:\n{done.stderr.strip()}")


def shared_parts(folder=MOD):
    """The feature files that exist, by name. The script does without the others."""
    found = {}
    for name, maker in PARTS.items():
        path = Path(folder) / f"{name}.js"
        if not path.exists():
            continue
        code = path.read_text(encoding="utf-8").strip()
        if not re.search(rf"^function {maker}\(", code, re.MULTILINE):
            raise SystemExit(f"{path} should hold function {maker}.")
        check(code, path)
        found[name] = code
    return found


def join(host, parts):
    """One script for one kind of host, inside one wrapping function so that nothing leaks into the page."""
    source = (HERE / "companion.js").read_text(encoding="utf-8").replace("__HOST__", host).rstrip()
    return "\n\n".join(["(function () {", *parts.values(), source, "})();"]) + "\n"


def outputs(parts=None):
    """What each file should hold."""
    parts = shared_parts() if parts is None else parts
    version = (HERE / "companion.js").read_text(encoding="utf-8").split("VERSION = '")[1].split("'")[0]
    return {
        "console.js": CONSOLE + join("console", parts),
        "cookie-clicker-automation-v1.user.js": USERSCRIPT.format(version=version) + join("userscript", parts),
        "steam-mod/main.js": STEAM + join("steam", parts),
        "steam-mod/info.txt": json.dumps(INFO, indent="\t") + "\n",
    }


def main():
    files, parts = outputs(), shared_parts()
    stale = [name for name, text in files.items()
             if not (HERE / name).exists() or (HERE / name).read_text(encoding="utf-8") != text]
    if "--check" in sys.argv:
        sys.exit(f"Out of date: {', '.join(stale)}. Run python browser/build.py" if stale else 0)
    check(files["console.js"], "The joined script")
    for name, text in files.items():
        (HERE / name).parent.mkdir(exist_ok=True)
        (HERE / name).write_text(text, encoding="utf-8")
        print(f"{len(text.encode()):>8,} bytes  {name}")
    missing = [name for name in PARTS if name not in parts]
    print("Joined:", ", ".join(parts) or "nothing", *([f"(not there yet: {', '.join(missing)})"] if missing else []))


if __name__ == "__main__":
    main()
