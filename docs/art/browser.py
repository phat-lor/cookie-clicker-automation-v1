"""The hero of the browser edition's README: the same sunrise, with a frameless glass browser window and a console prompt.

    blender -b --factory-startup -P docs/art/browser.py -- [dark|light] [draft]
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit
from hero import OUT, breathe, headline, stand

WIDTH, HEIGHT = 2560, 1100


def frosted(night_milk, day_smoke):
    """The small controls differ from the window by a little more milk at night and a little shade by day."""
    if kit.bpy.context.scene["theme"] == "dark":
        return {"smoke": (0.0, 0.0), "milk": night_milk}
    return {"smoke": (day_smoke, day_smoke), "milk": 0.1}


def window(width, height, depth):
    """A browser window reduced to glass: a wide slab, three small dots, an address pill, and a prompt that waits."""
    night = kit.bpy.context.scene["theme"] == "dark"
    body = kit.slab(width, height, depth, smoke=(0.25, 0.5) if night else (0.1, 0.1), radius=0.085 * height, frost=0.36)
    front, bar = depth / 2, height / 2 - 0.115 * height
    dot = 0.052 * height
    for k in range(3):
        ob = kit.slab(dot, dot, 0.35 * depth, radius=dot / 2, edge=0.3 * dot, shine=0, **frosted(0.55, 0.6))
        ob.parent, ob.location = body, (-width / 2 + 0.1 * height + 1.55 * k * dot, bar, front)
    pill = kit.slab(0.5 * width, 0.095 * height, 0.35 * depth, radius=0.0475 * height, edge=0.022 * height, shine=0, **frosted(0.06, 0.2))
    pill.parent, pill.location = body, (0.03 * width, bar, front)
    size = 0.62 * height
    sign = kit.letters(">", size, "#FFFFFF" if night else "#1D1D1F", tracking=0)
    line = kit.letters("_", size, "#FFC83D" if night else "#F0A800", tracking=0)
    kit.bpy.context.view_layer.update()
    for ob, x in ((sign, -0.3 * width), (line, -0.3 * width + 0.66 * size)):
        ob.parent, ob.location = body, (x, -0.28 * height, front + 0.02 * depth)
    return body, line


def browser_hero(theme, width=WIDTH, height=HEIGHT, detail=2200):
    cam = kit.planet(theme, width, height, horizon=0.67, sun=0.56, detail=detail, focus=0.12)
    headline(cam, ("One paste.", "It plays itself."), "The browser edition", y=0.25, wide=0.495)
    body, _ = window(0.0315, 0.0215, 0.0016)
    stand(body, cam, 0.767, 0.83, 0.6, (0, -14, 0))
    if theme == "dark":
        kit.dust(cam, sun=0.56, horizon=0.67)
    breathe(cam, body)
    return cam, body


if __name__ == "__main__":
    words = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    draft = "draft" in words
    for theme in [w for w in words if w in kit.PAGE] or list(kit.PAGE):
        kit.clean()
        browser_hero(theme, detail=1300 if draft else 2200)
        if draft:
            kit.render(os.path.join(os.environ.get("OUT", tempfile.gettempdir()), f"draft-browser-hero-{theme}.png"),
                       WIDTH // 2, HEIGHT // 2, 96, melt=(0.12, 0.05, 0.05, 0.12))
        else:
            kit.render(os.path.join(OUT, f"browser-hero-{theme}.webp"), WIDTH, HEIGHT, 512, melt=(0.12, 0.05, 0.05, 0.12))
