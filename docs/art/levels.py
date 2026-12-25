"""The three levels: one cookie held in three glass monoliths, with rising energy.
blender -b --factory-startup -P docs/art/levels.py [-- dark 1280 64 some/folder/]"""

import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit
from props import (
    INK,
    aim,
    bloom,
    camera,
    clear_glass,
    core,
    crumbs,
    day_set,
    edge_mask,
    ember,
    empty_set,
    film,
    fresh,
    hide,
    light_ring,
    lin,
    link,
    load,
    look_through,
    melt,
    monolith,
    night_set,
    on_white,
    options,
    ring_point,
    save,
    shatter,
    sheet,
    shiny,
    shoot,
    softbox,
    sprout,
    straight,
    sugar,
    tint,
    trail_light,
    twin,
    type_mask,
    write,
)

SLAB = (0.123, 0.168, 0.056)
R = 0.044  # monolith and cookie
SPACE = 0.206  # from one monolith to the next
CENTRE = SLAB[1] / 2 + 0.002  # height of the cookies
AWAY = 2.9  # distance of the camera
SIZE = (2560, 1000)
BY_THEME = True


def viewer(theme):
    """Where the camera stands: low at night, a little higher by day, when the floor shows more for soft shadows."""
    return (0, -AWAY, 0.055 if theme == "dark" else 0.15)


def held(x):
    """An empty in the middle of a monolith. All three turn the same face to the camera."""
    root = link(bpy.data.objects.new("level", None))
    root.location = (x, 0, CENTRE)
    root.rotation_euler.z = math.radians(-12) - math.atan2(x, AWAY)
    return root


def facing(root, tilt=78, turn=0):
    """Turns a cookie's top to the front; its middle ends up in the middle of the glass."""
    o = link(bpy.data.objects.new("facing", None), root)
    o.rotation_euler = (math.radians(tilt), 0, math.radians(turn))
    return link(bpy.data.objects.new("middle", None), o), o


def fair(root, cookie, size=1.0, *_):
    """The cookie as it is, whole and calm."""
    middle, hub = facing(root)
    hub.scale = [size] * 3
    middle.location.z = -0.0068 * R / 0.045
    twin(cookie, middle)


def autopilot(root, cookie, dark):
    fair(root, cookie, 0.77)
    light = straight(trail_light(low=0.4, high=6) if dark else trail_light(color="#F28C0A", low=0.4, high=1.0, vanish=True))
    tilt = math.radians(-15)
    wide = 0.34  # three orbits in one plane, like a planet's
    gold = shiny()
    hide(gold)
    for a, head, item in ((0.0400, 2.60, "sprout"), (0.0424, 4.22, "sugar"), (0.0448, 5.58, "gold")):
        u = np.array([math.cos(tilt), 0, math.sin(tilt)]) * a
        v = np.array([-math.sin(tilt) * wide * a, 0.0225 * a / 0.0448, math.cos(tilt) * wide * a])  # flattened: it stays inside the glass
        light_ring(u, v, light, 0.0008 if dark else 0.0012, head=head, parent=root)
        at = ring_point(u, v, head)
        if item == "gold":
            o = twin(gold)
            o.scale = [0.95] * 3
            o.rotation_euler = (math.radians(74), 0.2, 0.1)
        elif item == "sugar":
            o = sugar(0.0074) if dark else sugar(0.0080, glow=0.0, tone=(0.56, 0.66, 0.82))  # bluish, or white would vanish on white
        else:
            o = sprout(0.023)
            at = at - np.array([0, 0, 0.0008])
        o.parent = root
        o.location = at


def blatant(root, cookie, dark):
    rng = np.random.default_rng(5)
    middle, hub = facing(root)
    hub.scale = [0.84] * 3
    middle.location.z = -0.0068 * R / 0.045  # a little smaller: broken, it needs the room
    pts = [
        (r * math.cos(a + rng.uniform(-0.16, 0.16)), r * math.sin(a + rng.uniform(-0.16, 0.16)))
        for n, r0, off in ((5, 0.40, 0.5), (8, 0.90, 0.2))
        for a, r in ((off + 2 * math.pi * k / n, r0 * rng.uniform(0.9, 1.1)) for k in range(n))
    ]
    for o, c in shatter(cookie, pts, ember(strength=4 if dark else 1.3)):  # the shards leave a hole where the core burns
        r = math.hypot(c[0], c[1])
        d = np.array([c[0], c[1], 0]) / max(r, 1e-6)
        far = r / R
        o.parent = middle
        o.location = np.array(c) + d * R * (0.15 + 0.10 * far) + np.array([0, 0, R * (0.10 * (1 - far) + rng.uniform(-0.04, 0.08))])
        o.rotation_euler = rng.normal(size=3) * 0.15
    if dark:
        core((0.0092, 0.0092, 0.0062), 5, parent=hub)
    else:  # on white, heat is colour, not brightness
        core((0.0108, 0.0108, 0.0070), 1.25, parent=hub, colours=("#E23A00", "#FF5A0C", "#FFB03A"))
        tint((0, 0, -0.009), 0.058, "#FF6A1A", full=0.22, fringe="#FFB45E").parent = hub
    lamp = bpy.data.lights.new("fire", "POINT")
    lamp.energy = 0.16 if dark else 0.13
    lamp.color = lin("#FFA24A" if dark else "#FF6A14")
    lamp.shadow_soft_size = 0.010
    o = link(bpy.data.objects.new("fire", lamp), hub)
    o.visible_transmission = o.visible_glossy = False
    if not dark:
        o.location.z = 0.017  # in front of the shards, so their faces catch the glow
    hx, hz, hy = SLAB[0] / 2 - 0.015, SLAB[1] / 2 - 0.014, SLAB[2] / 2 - 0.008  # clear of the rim, where glass would stretch them

    def flung(g):  # out along rays from the middle, up to the glass
        while True:
            a = g.uniform(0, 2 * math.pi)
            r = 0.024 + 0.056 * g.random() ** 0.8
            p = np.array([math.cos(a) * r, g.normal() * 0.008 - 0.006, math.sin(a) * r])
            if (abs(p) < (hx, hy, hz)).all():
                return p

    crumbs(190, flung, (0.00035, 0.0021), 3, bpy.data.materials["dough"], root)
    gold = shiny()
    hide(gold)
    spots = []
    for k in range(9000):
        if len(spots) >= 17:
            break
        size = 0.0082 - 0.0045 * (len(spots) / 17) ** 0.8
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(0.036, 0.074)
        p = np.array([math.cos(a) * r, rng.uniform(-0.9, -0.1) * hy, math.sin(a) * r])
        if abs(p[0]) > hx - size or abs(p[2]) > hz - size or any(np.linalg.norm((p - q)[[0, 2]]) < (size + z) * 1.35 for q, z in spots):
            continue
        spots.append((p, size))
        g = twin(gold, root)
        g.location = p
        g.scale = [size / 0.01] * 3
        g.rotation_euler = aim(rng, 82)


def light(theme):
    if theme == "dark":
        night_set(sun=(0.12, 0.34), haze=(0.50, 0.06), glow=0.9, shine=0.34, bounce=0.010, gloss=0.17)
        softbox("morning", (-2.1, -0.80, 1.35), (0, 0, 0.08), (0.55, 0.8), 150, (1, 0.88, 0.73))
        strip = softbox("strip", (-1.25, -0.35, 0.55), (0, 0, 0.08), (0.10, 1.3), 9, (0.88, 0.94, 1))
        strip.visible_diffuse = False
        softbox("sun behind", (1.0, 1.6, 0.30), (0, 0, 0.08), (0.5, 0.22), 24, (1, 0.66, 0.32))
        softbox("cool rim", (-1.2, 0.95, 0.7), (0, 0, 0.08), (0.08, 1.0), 8, (0.72, 0.85, 1))
        softbox("top", (0, 0.2, 1.2), (0, 0, 0), (1.8, 0.10), 6, (0.95, 0.97, 1))
        sheet("sheen", (-0.95, -1.45, 0.55), (0, 0, 0.09), (1.5, 0.8), (0.86, 0.93, 1), 0.5)
    else:
        day_set(cards=True)


def contents(theme, w, h):
    dark = theme == "dark"
    fresh(w, h)
    glass = clear_glass() if dark else clear_glass(density=2, line="#8796B2", outline=0.55)
    cookie = kit.cookie(1, R, detail=700, crumbs=300, grains=120)
    for x, fill in ((-SPACE, fair), (0, autopilot), (SPACE, blatant)):
        root = held(x)
        fill(root, cookie, 1.0 if fill is fair else dark)
        look_through(root, viewer(theme))
        monolith(SLAB, 0.027, 0.011, glass, lit=1.4 if dark else 1.0, parent=root)
    for m in bpy.data.materials:
        if m.name.startswith(("dough", "chocolate", "small", "ember", "core", "leaf", "stem", "sugar", "tint")):
            straight(m)
    hide(cookie)


def view(theme):
    camera(viewer(theme), lens=170, shift=(0, 0.020 if theme == "dark" else -0.135))


def develop(exr, theme):
    """Film look, melting edges and the three names."""
    light = load(exr)[..., :3]
    h, w = light.shape[:2]
    k = w / 2560
    if theme == "dark":
        rgb = melt(film(bloom(light, amount=0.10)), theme, edge_mask(w, h, 0.10, 0.10, 0.08, 0.10))
    else:
        rgb = melt(
            on_white(film(light), film(load(exr.replace(".exr", "-bare.exr"))[..., :3])), theme, edge_mask(w, h, 0.04, 0.04, 0.04, 0.04)
        )
    names = [(n, (1280 + (i - 1) * 857) * k, 905 * k, 124 * k, 720, -0.04, "m") for i, n in enumerate(("Fair", "Autopilot", "Blatant"))]
    return write(rgb, type_mask(w, h, names), INK[theme])


if __name__ == "__main__":
    themes, w, h, samples, folder = options(2560, 1000, 384)
    for theme in themes:
        t0 = time.time()
        contents(theme, w, h)
        light(theme)
        view(theme)
        exr = shoot(os.path.join(tempfile.gettempdir(), f"levels-{theme}.exr"), samples)
        if theme == "light":
            empty_set(exr.replace(".exr", "-bare.exr"))
        save(os.path.join(folder, f"2-levels-{theme}.webp"), develop(exr, theme))
        print("done", theme, round(time.time() - t0, 1), "s")
