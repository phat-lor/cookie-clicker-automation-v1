"""Turn a page in this folder into the README's dark and light picture. Needs Chromium or Chrome, and ffmpeg.

    python docs/art/pictures.py features 6-features 2560 1400
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "readme"


def picture(page, name, width, height, theme):
    browser = next(filter(None, map(shutil.which, ("chromium", "google-chrome", "chrome"))))
    with tempfile.TemporaryDirectory() as folder:
        shot = Path(folder) / "shot.png"
        subprocess.run([browser, "--headless=new", "--hide-scrollbars", f"--user-data-dir={folder}/profile", "--allow-file-access-from-files",
                        f"--window-size={width},{height}", "--force-device-scale-factor=1", "--virtual-time-budget=4000",
                        f"--screenshot={shot}", f"{(HERE / page).with_suffix('.html').as_uri()}?theme={theme}"],
                       check=True, capture_output=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", shot, "-quality", "90", "-compression_level", "6", OUT / f"{name}-{theme}.webp"], check=True)


if __name__ == "__main__":
    page, name, width, height = sys.argv[1:]
    for theme in ("dark", "light"):
        picture(page, name, int(width), int(height), theme)
        print(OUT / f"{name}-{theme}.webp")
