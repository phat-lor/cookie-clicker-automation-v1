"""The hero of the README: the cookie's sunrise, the headline and the real panel in liquid glass.

    blender -b --factory-startup -P docs/art/hero.py -- [dark|light] [plate|loop] [draft]

plate leaves out type and glass and goes to docs/art/scenes. loop renders the four-second animation, whose first frame is
the still. draft renders small and quickly into the temp folder.
The panel pictures (ink-*.png) are expected in docs/art/panel, or in the folder named by the variable PANEL.
"""
import os
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit

PANEL = os.environ.get("PANEL", os.path.join(HERE, "panel"))
OUT = os.environ.get("OUT", os.path.join(HERE, "..", "readme"))
WIDTH, HEIGHT = 2560, 1280
FRAMES = 96                                                   # four seconds at 24 a second


def headline(cam, lines, small, x=0.06, y=0.228, wide=0.585, distance=0.14):
    """Two large lines and a quiet one under them. x, y: left edge and first baseline; wide: share of the picture's width."""
    night = kit.bpy.context.scene["theme"] == "dark"
    tone, quiet = ("#FFFFFF", "#C6CED8") if night else ("#1D1D1F", "#6E6E73")
    view = kit.span(cam, distance)
    made = [kit.letters(text, 0.01, tone) for text in lines]
    kit.bpy.context.view_layer.update()
    em = 0.01 * wide * view / max(ob.dimensions.x for ob in made)
    size = kit.bpy.context.scene.render
    step = em * 0.95 / view * size.resolution_x / size.resolution_y
    for k, ob in enumerate(made):
        ob.data.size *= em / 0.01
        kit.face(ob, cam, x, y + k * step, distance)
    note = kit.letters(small, 0.0215 * view, quiet, tracking=-0.01, weight=480)
    kit.face(note, cam, x + 0.004, y + 1.66 * step, distance)
    return [*made, note]


def crumbs(cam, places):
    """A few large crumbs lying on the crust: x, y in the picture, radius in metres."""
    crust = kit.bpy.data.objects[cam["ground"]]
    for k, (x, y, radius) in enumerate(places):
        at, normal, _ = kit.ground(crust, cam, x, y)
        ob = kit.crumb(k + 1, radius)
        ob.location = at + normal * radius * 0.35
        ob.rotation_euler = (0.3 * k, 0.4 - 0.3 * k, 1.9 * k)


def stand(panel, cam, x, foot, tall, turn):
    """Let a slab hover just above the crust: its shadow under the foot, its light and its caustics beside it."""
    night = kit.bpy.context.scene["theme"] == "dark"
    crust = kit.bpy.data.objects[cam["ground"]]
    distance = min(kit.ground(crust, cam, x + dx, foot)[2] for dx in (-0.09, -0.04, 0, 0.04, 0.09)) - 0.002
    frame = kit.bpy.context.scene.render
    size = tall * kit.span(cam, distance) * frame.resolution_y / frame.resolution_x / panel.dimensions.y
    kit.face(panel, cam, x, foot - tall / 2, distance, turn)
    panel.matrix_world = panel.matrix_world @ kit.Matrix.Scale(size, 4)
    kit.bpy.context.view_layer.update()
    wide = panel.dimensions.x / 2
    toe = panel.matrix_world @ kit.Vector((0, -panel.dimensions.y / size / 2, 0))
    if night:
        kit.flag((toe.x, toe.y - 0.0004, toe.z - 0.0002), (2.05 * wide, 0.0034))
    spill = kit.lamp("spill", toe + kit.Vector((0, -0.0025, 0.0015)), toe + kit.Vector((0, -0.006, -0.004)), (1.6 * wide, 0.001), 0.00022 if night else 0.0004, "#FFE9CC")
    spill.visible_glossy = spill.visible_transmission = False
    for left, right, power, bend in (((x - 0.215, 0.885), (x - 0.112, 0.85), 0.03, 0.6), ((x - 0.085, 0.925), (x + 0.12, 0.905), 0.02, 0.3)):
        ends = [kit.ground(crust, cam, *q)[0] for q in (left, right)]
        kit.caustic(*ends, power * (1 if night else 12), "#FFEBCB", bend)
    return distance


def breathe(cam, panel):
    """Four calm seconds: the hot line swells and settles, the slab floats a hair, a glint runs along its upper edge."""
    objects = kit.bpy.data.objects
    kit.swing(objects["airglow"].data.materials[0].node_tree, 'nodes["power"].outputs[0].default_value', -1, 0.22)
    kit.swing(objects["sun"].data, "energy", -1, objects["sun"].data.energy * 0.12)
    for k, ob in enumerate(ob for ob in objects if ob.name.startswith("caustic")):
        kit.swing(ob.data, "energy", -1, ob.data.energy * 0.3, 1 + k)
    up = cam.matrix_world.to_3x3() @ kit.Vector((0, 1, 0))
    for axis in (1, 2):
        kit.swing(panel, "location", axis, 0.00025 * up[axis])
    kit.glint(panel)


def hero(theme, width=WIDTH, height=HEIGHT, detail=2200, plain=False):
    """Everything in place, ready to render. Returns the camera and the flagship slab."""
    night = theme == "dark"
    cam = kit.planet(theme, width, height, horizon=0.65, sun=0.6, detail=detail, focus=0.12)
    crumbs(cam, ((0.215, 0.87, 0.0012), (0.245, 0.885, 0.0006)))
    if plain:
        return cam, None
    headline(cam, ("Cookie Clicker.", "On autopilot."), "Automation v1, for Steam and your browser")
    panel = kit.slab(0.0214 * 978 / 1635, 0.0214, 0.0017, os.path.join(PANEL, "ink-play.png" if night else "ink-play-light.png"))
    stand(panel, cam, 0.79, 0.858, 0.78, (0, -13, 0))
    if night:
        kit.dust(cam)
    breathe(cam, panel)
    return cam, panel


if __name__ == "__main__":
    words = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    draft, plain = "draft" in words, "plate" in words
    fade = (0.12, 0.12, 0.05, 0.12)
    for theme in [w for w in words if w in kit.PAGE] or list(kit.PAGE):
        kit.clean()
        size = (3200, 2000) if plain else (WIDTH, HEIGHT)
        if "loop" in words:
            kit.glass(dispersion=0)                           # its colours would sparkle on the thin edges in motion
        hero(theme, *size, detail=1300 if draft else 2200, plain=plain)
        if "loop" in words:
            with tempfile.TemporaryDirectory() as folder:
                folder = os.path.join(os.environ.get("KEEP", folder), theme)               # KEEP: a folder to look at the frames
                kit.render(folder, 1280, 640, 40 if draft else 200, frames=(1, FRAMES), melt=fade)
                kit.loop(folder, os.path.join(OUT, "1-hero-loop.webp" if theme == "dark" else "1-hero-loop-light.webp"))
        elif draft:
            kit.render(os.path.join(os.environ.get("OUT", tempfile.gettempdir()), f"draft-1-hero-{theme}.png"),
                       size[0] // 2, size[1] // 2, 96, melt=fade)
        else:
            where = os.environ.get("OUT", os.path.join(HERE, "scenes")) if plain else OUT
            kit.render(os.path.join(where, f"plate-{theme}.png" if plain else f"1-hero-{theme}.webp"), *size, 512, melt=fade)
