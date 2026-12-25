"""How it works: panel, bot and in-game part, joined by two thin tubes of light with pulses running both ways.
blender -b --factory-startup -P docs/art/how_it_works.py [-- dark 1280 64 some/folder/]"""

import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit
from props import (
    INK,
    arc,
    bloom,
    camera,
    clear_glass,
    core,
    day_set,
    edge_mask,
    empty_set,
    film,
    fresh,
    hide,
    lathe,
    light_ring,
    lin,
    link,
    load,
    melt,
    mesh,
    night_set,
    nodes,
    on_white,
    options,
    ribbon,
    rounded_rect,
    save,
    sheet,
    shoot,
    softbox,
    solid,
    straight,
    trail_light,
    twin,
    type_mask,
    write,
)

SIZE = (2560, 900)
BY_THEME = True
SIDE, UP = 0.190, 0.0735  # distance from the middle, height of the centres
SLAB = (0.086, 0.116, 0.019)
BALL = 0.0455
R = 0.045
CAMERA = (0, -2.62, 0.060)
WORDS = (("Panel", "you steer"), ("Bot", "it decides"), ("In-game part", "it plays"))


def paint(name, color, opacity=1.0, strength=1.0):
    """Flat light for things drawn inside the glass."""
    m, t, out, add = nodes(name)
    e = add("Emission", {"Color": (*lin(color), 1), "Strength": strength})
    t.links.new(
        (add("MixShader", {0: opacity, 1: add("BsdfTransparent").outputs[0], 2: e.outputs[0]}) if opacity < 1 else e).outputs[0],
        out.inputs["Surface"],
    )
    return straight(m, (12, 20))


def patch(x, z, w, h, r, material, parent, y=0.0, turn=0.0):
    p = rounded_rect(w, h, min(r, w / 2 - 1e-5, h / 2 - 1e-5), 14)
    o = mesh("patch", np.c_[p[:, 0], np.zeros(len(p)), p[:, 1]], [tuple(range(len(p)))], None, material, parent)
    o.location = (x, y, z)
    o.rotation_euler.y = turn
    o.visible_shadow = False
    return o


def panel(root, cookie, dark):
    """The panel in a few strokes: the cookie that sets the pace, three speeds, two switches."""
    ink = "#FFFFFF" if dark else "#1D1D1F"
    yellow = paint("yellow", "#FFBE24" if dark else "#F5A800", 1, 1.9 if dark else 1.0)
    faint = paint("faint", ink, 0.20 if dark else 0.24)
    soft = paint("soft", ink, 0.10 if dark else 0.07)
    white, line = paint("white", "#FFFFFF", 1, 3.0 if dark else 1.2), paint("line", ink, 0.72 if dark else 0.60, 1.8 if dark else 1.0)
    y = -SLAB[2] / 2 + 0.0022
    z0 = 0.0245
    n = 40
    on = 15
    for k in range(n):
        a = math.radians(225 - 270 * k / (n - 1))
        r = 0.0268
        patch(math.cos(a) * r, z0 + math.sin(a) * r, 0.0044, 0.0014, 0.0007, yellow if k < on else faint, root, y, -a)
    a = math.radians(225 - 270 * (on + 0.3) / (n - 1))
    patch(
        math.cos(a) * 0.0268,
        z0 + math.sin(a) * 0.0268,
        0.0082,
        0.0030,
        0.0015,
        white if dark else paint("knob", "#3A3A3C"),
        root,
        y - 0.0004,
        -a,
    )
    hub = link(bpy.data.objects.new("dial", None), root)
    hub.location = (0, 0.0015, z0)
    hub.rotation_euler.x = math.radians(84)
    hub.scale = [0.0188 / R] * 3
    c = twin(cookie, hub)
    c.location.z = -0.0068
    small = bpy.data.materials["dough"].copy()
    next(q for q in small.node_tree.nodes if q.type == "BSDF_PRINCIPLED").inputs[
        "Subsurface Weight"
    ].default_value = 0  # light must not wander deeper into a smaller cookie
    c.material_slots[0].link = "OBJECT"
    c.material_slots[0].material = small
    patch(0, -0.0170, 0.0700, 0.0112, 0.0056, soft, root, y)
    patch(0, -0.0170, 0.0232, 0.0092, 0.0046, faint, root, y - 0.0003)
    for x, w in ((-0.0232, 0.0110), (0, 0.0132), (0.0232, 0.0100)):
        patch(x, -0.0170, w, 0.0023, 0.0011, line, root, y - 0.0006)
    for z, w, lit in ((-0.0330, 0.0300, True), (-0.0446, 0.0235, True)):
        patch(-0.0350 + w / 2, z, w, 0.0026, 0.0013, line, root, y)
        patch(0.0284, z, 0.0132, 0.0076, 0.0038, yellow if lit else faint, root, y)
        patch(0.0284 + (0.0028 if lit else -0.0028), z, 0.0060, 0.0060, 0.0030, white, root, y - 0.0005)


def bot(root, dark):
    """A ball of clear glass with a warm mind in it."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=BALL)
    o = bpy.context.object
    o.data.shade_smooth()
    o.parent = root
    o.data.materials.append(clear_glass("ball", density=1.0 if dark else 3.0, line=None if dark else "#7E9ACB", outline=0.6))
    o.name = "ball"
    core((0.0112, 0.0112, 0.0112), 4.2 if dark else 1.7, 7, root, ("#D9761A", "#FFA938", "#FFE0A0"), 0.07)
    light = trail_light("thought", "#FFC36A", 0.25, 7) if dark else trail_light("thought", "#F28C0A", 0.6, 1.05, vanish=True)
    for a, tilt, wide, head in ((0.0205, -24, 0.36, 5.4), (0.0240, 31, 0.42, 2.7)):
        t = math.radians(tilt)
        light_ring(
            np.array([math.cos(t), 0, math.sin(t)]) * a,
            np.array([-math.sin(t) * wide * a, 0.92 * a, math.cos(t) * wide * a]),
            light,
            0.0007,
            head=head,
            parent=root,
        )
    lamp = bpy.data.lights.new("mind", "POINT")
    lamp.energy = 0.55 if dark else 0.4
    lamp.color = lin("#FFB45E")
    lamp.shadow_soft_size = 0.011
    q = link(bpy.data.objects.new("mind", lamp), root)
    q.visible_transmission = q.visible_glossy = q.visible_camera = False


def part(root, cookie, dark):
    """The game: a cookie, with a small glass chip pressed into its crust."""
    hub = link(bpy.data.objects.new("hub", None), root)
    hub.rotation_euler.x = math.radians(82)
    c = twin(cookie, hub)
    c.location.z = -0.0068
    c.rotation_euler.z = math.radians(128)
    chip = link(bpy.data.objects.new("chip", None), root)
    chip.location = (0, -0.0094, 0)
    chip.rotation_euler.x = math.radians(-8)
    solid(
        "chip glass",
        rounded_rect(0.0270, 0.0270, 0.0066),
        0.0074,
        0.0024,
        clear_glass("chip glass", density=2, line=None if dark else "#7E9ACB", outline=0.5),
        chip,
        lit=1.6 if dark else 0.9,
    )
    m, t, out, add = nodes("chip light")
    r = add("VectorMath", {0: add("TexCoord").outputs["Object"]}, operation="LENGTH").outputs["Value"]
    f = add("MapRange", {"Value": r, "From Min": 0.013, "From Max": 0.001}, interpolation_type="SMOOTHERSTEP").outputs[0]
    ramp = add("ValToRGB", {0: f})
    e = ramp.color_ramp.elements
    e[0].color, e[1].color = (*lin("#5A2A0A" if dark else "#F2A12A"), 1), (*lin("#FFD08A"), 1)
    e.new(0.5).color = (*lin("#FF9A2E"), 1)
    t.links.new(add("Emission", {"Color": ramp.outputs[0], "Strength": 2.6 if dark else 1.1}).outputs[0], out.inputs["Surface"])
    solid("chip light", rounded_rect(0.0205, 0.0205, 0.0044), 0.0012, 0.0005, m, chip, lit=0).location.y = 0.0012
    m, t, out, add = nodes("pins")
    t.links.new(
        add(
            "BsdfPrincipled",
            {
                "Base Color": (*lin("#FFCB66"), 1),
                "Metallic": 1,
                "Roughness": 0.22,
                "Emission Color": (*lin("#FFA526"), 1),
                "Emission Strength": 0.12,
            },
        ).outputs[0],
        out.inputs["Surface"],
    )
    for s in range(4):
        for k in (-1, 0, 1):
            a = s * math.pi / 2
            x, z = 0.0152, k * 0.0068
            o = solid("pin", rounded_rect(0.0058, 0.0022, 0.0010, 10), 0.0022, 0.0008, m, chip, lit=0, steps=6)
            o.location = (x * math.cos(a) - z * math.sin(a), 0.0016, x * math.sin(a) + z * math.cos(a))
            o.rotation_euler.y = -a


def tube(a, b, dark, pulses):
    """A thin glass tube with a thread of light, and pulses with their heads in the direction they run."""
    a, b = np.array(a, float), np.array(b, float)
    d = b - a
    length = np.linalg.norm(d)
    root = link(bpy.data.objects.new("tube", None))
    root.location = a
    root.rotation_euler = Vector(d).to_track_quat("Z", "Y").to_euler()
    r = 0.0027
    lathe(
        "tube glass",
        np.concatenate([arc(0, 0.0012, r, -89.9, 0, 12, 0.0012), arc(0, length - 0.0012, r, 0, 89.9, 12, 0.0012)]),
        clear_glass("tube glass", density=1, line=None if dark else "#7E9ACB", outline=0.7),
        root,
        48,
    )
    thread_ = nodes("thread")
    m, t, out, add = thread_
    t.links.new(
        add("Emission", {"Color": (*lin("#FFB45A" if dark else "#F5A23A"), 1), "Strength": 0.9 if dark else 1.0}).outputs[0],
        out.inputs["Surface"],
    )
    lathe("thread", np.array([(0.00034, 0.001), (0.00034, length - 0.001)]), m, root, 12)
    for head, tail, warm in pulses:  # parts of the length; head > tail runs onwards, head < tail runs back
        name = "pulse on" if warm else "pulse back"
        m = bpy.data.materials.get(name) or (
            trail_light(name, "#FFBE58" if warm else "#CFE2FF", 0.5, 34)
            if dark
            else trail_light(name, "#F07A00" if warm else "#7390C6", 1.0, 1.0, vanish=True)
        )
        z = np.linspace(tail, head, 60) * length
        ribbon(np.c_[np.zeros(60) + 1e-7, np.zeros(60), z], m, 0.0019 if warm else 0.0017, root, 14)


def contents(theme, w, h):
    dark = theme == "dark"
    fresh(w, h)
    cookie = kit.cookie(1, R, detail=1000)
    hide(cookie)
    places = []
    for x in (-SIDE, 0, SIDE):
        o = link(bpy.data.objects.new("place", None))
        o.location = (x, 0, UP)
        places.append(o)
    places[0].rotation_euler.z = math.radians(13)
    glass = clear_glass("panel glass", density=0.5 if dark else 7, line=None if dark else "#6F8BBC", outline=0.65)
    solid("slab", rounded_rect(SLAB[0], SLAB[1], 0.0165), SLAB[2], 0.0056, glass, places[0], lit=1.5 if dark else 1.0)
    panel(places[0], cookie, dark)
    bot(places[1], dark)
    part(places[2], cookie, dark)
    for m in bpy.data.materials:
        if m.name.startswith(("dough", "chocolate")):
            straight(m, (12, 20))
    straight(bpy.data.materials["thought"], (30, 42))
    edge = SLAB[0] / 2 - 0.0006
    tube(
        (-SIDE + edge * math.cos(math.radians(13)), edge * math.sin(math.radians(13)), UP),
        (-BALL + 0.0004, 0, UP),
        dark,
        ((0.40, 0.04, True), (0.93, 0.57, True), (0.44, 0.54, False)),
    )
    tube(
        (BALL - 0.0004, 0, UP),
        (SIDE - 0.0136, -0.0112, UP),
        dark,
        ((0.34, 0.03, True), (0.86, 0.52, True), (0.38, 0.49, False), (0.90, 0.985, False)),
    )


def light(theme):
    if theme == "dark":
        night_set(sun=(0.0, 0.36), haze=(0.50, 0.048), glow=0.62, shine=0.40, bounce=0.03, gloss=0.17)
        softbox("morning", (-1.6, -0.80, 1.25), (0.05, 0, 0.07), (0.45, 0.6), 78, (1, 0.88, 0.73))
        softbox("cookie key", (SIDE - 0.30, -0.34, 0.36), (SIDE, 0, UP), (0.14, 0.14), 1.05, (1, 0.90, 0.76), spread=70)
        softbox("dial key", (-SIDE - 0.24, -0.36, 0.34), (-SIDE, 0, UP + 0.02), (0.10, 0.10), 0.62, (1, 0.88, 0.74), spread=50)
        for name in ("cookie key", "dial key"):
            o = bpy.data.objects[name]
            o.visible_glossy = o.visible_transmission = False
        softbox("strip left", (-1.1, -0.25, 0.45), (0, 0, 0.08), (0.08, 1.1), 6, (0.86, 0.93, 1)).visible_diffuse = False
        softbox("strip right", (1.0, 0.55, 0.45), (0, 0, 0.08), (0.08, 1.0), 9, (0.80, 0.90, 1)).visible_diffuse = False
        softbox("top", (0, 0.1, 1.1), (0, 0, UP), (1.6, 0.10), 7, (0.95, 0.97, 1))
        sheet("sheen", (-0.95, -1.35, 0.75), (-SIDE, 0, 0.10), (1.0, 0.8), (0.86, 0.93, 1), 0.35)
    else:
        day_set(
            key=(-1.3, -1.0, 1.9), watts=120, fill=0.38, mirrored=False, height=-0.35
        )  # they float: a floor would draw shadows through the words
        softbox("top", (-0.2, -0.1, 1.1), (0, 0, UP), (1.2, 0.12), 9, (1, 1, 1)).visible_diffuse = False


def view(theme):
    if theme == "dark":
        camera(CAMERA, lens=170, shift=(0, 0.001))
    else:
        camera((0, -2.62, 0.190), lens=170, shift=(0, -0.235))


def develop(exr, theme):
    light = load(exr)[..., :3]
    h, w = light.shape[:2]
    k = w / 2560
    if theme == "dark":
        rgb = melt(film(bloom(light, amount=0.16)), theme, edge_mask(w, h, 0.10, 0.10, 0.08, 0.10))
    else:
        rgb = melt(
            on_white(film(light), film(load(exr.replace(".exr", "-bare.exr"))[..., :3])), theme, edge_mask(w, h, 0.03, 0.03, 0.03, 0.03)
        )
    x = [(1280 + (i - 1) * 860) * k for i in range(3)]
    rgb = write(rgb, type_mask(w, h, [(a, x[i], 748 * k, 100 * k, 720, -0.04, "m") for i, (a, _) in enumerate(WORDS)]), INK[theme])
    return write(
        rgb,
        type_mask(w, h, [(b, x[i], 822 * k, 56 * k, 500, -0.022, "m") for i, (_, b) in enumerate(WORDS)]),
        (0xB4, 0xBC, 0xC8) if theme == "dark" else (0x6E, 0x6E, 0x73),
    )


if __name__ == "__main__":
    themes, w, h, samples, folder = options(2560, 900, 512)
    for theme in themes:
        t0 = time.time()
        contents(theme, w, h)
        light(theme)
        view(theme)
        exr = shoot(os.path.join(tempfile.gettempdir(), f"how-{theme}.exr"), samples)
        if theme == "light":
            empty_set(exr.replace(".exr", "-bare.exr"))
        save(os.path.join(folder, f"4-how-it-works-{theme}.webp"), develop(exr, theme))
        print("done", theme, round(time.time() - t0, 1), "s")
