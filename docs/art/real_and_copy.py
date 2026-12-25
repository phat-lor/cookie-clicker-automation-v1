"""Why cheating is safe here: the real game rests on its plinth, the copy rages under thick glass.
blender -b --factory-startup -P docs/art/real_and_copy.py [-- dark 1280 64 some/folder/]"""

import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit
from props import (
    INK,
    aim,
    arc,
    bloom,
    camera,
    clear_glass,
    day_set,
    dome,
    edge_mask,
    empty_set,
    film,
    fresh,
    hide,
    lathe,
    lin,
    link,
    load,
    melt,
    mesh,
    night_set,
    nodes,
    on_white,
    only,
    options,
    plinth,
    ribbon,
    save,
    shiny,
    shoot,
    softbox,
    tint,
    trail_light,
    twin,
    type_mask,
    write,
)

SIZE = (2560, 1000)
BY_THEME = True
R = 0.041
APART = 0.155  # cookie; each plinth stands this far from the middle
FOOT, HIGH = 0.074, 0.021  # plinth
WIDE, TALL, WALL = 0.067, 0.126, 0.0062  # dome
CAMERA = (0, -2.6, 0.098)
SHUTTER = 2  # the storm turns while the shutter is open


def spin(o, degrees):
    """Turn around the upright axis during one frame, for true motion blur."""
    s = bpy.context.scene
    o.rotation_mode = "XYZ"
    for f, a in ((0, -degrees), (2, degrees)):
        o.rotation_euler.z = math.radians(a)
        o.keyframe_insert("rotation_euler", frame=f)
    from bpy_extras import anim_utils

    act = o.animation_data.action
    bag = anim_utils.action_ensure_channelbag_for_slot(act, o.animation_data.action_slot)
    for c in bag.fcurves:
        for k in c.keyframe_points:
            k.interpolation = "LINEAR"
    s.frame_set(1)


def mist(parent, radius, height, dark):
    """Golden cloud, wound up around the cookie: density twists faster near the axis."""
    m, t, out, add = nodes("mist")
    c = add("SeparateXYZ", {"Vector": add("TexCoord").outputs["Object"]})
    M = lambda op, a, b=0.0, k=0.0: add("Math", {0: a, 1: b, 2: k}, operation=op).outputs[0]
    x, y, z = c.outputs
    r = M("SQRT", M("ADD", M("MULTIPLY", x, x), M("MULTIPLY", y, y)))
    turn = M("ADD", M("MULTIPLY", M("EXPONENT", M("MULTIPLY", r, -34.0)), 7.0), M("MULTIPLY", z, 26.0))
    cs, sn = M("COSINE", turn), M("SINE", turn)
    v = add(
        "CombineXYZ",
        {
            "X": M("SUBTRACT", M("MULTIPLY", x, cs), M("MULTIPLY", y, sn)),
            "Y": M("ADD", M("MULTIPLY", x, sn), M("MULTIPLY", y, cs)),
            "Z": M("MULTIPLY", z, 1.7),
        },
    )
    n = add("TexNoise", {"Vector": v.outputs[0], "Scale": 46, "Detail": 4, "Roughness": 0.58, "Distortion": 0.5}).outputs[0]
    dens = add(
        "MapRange", {"Value": n, "From Min": 0.52, "From Max": 0.72, "To Min": 0, "To Max": 1}, interpolation_type="SMOOTHSTEP"
    ).outputs[0]
    dens = M(
        "MULTIPLY",
        dens,
        add(
            "MapRange", {"Value": y, "From Min": -0.030, "From Max": 0.012, "To Min": 0.12, "To Max": 1}, interpolation_type="SMOOTHSTEP"
        ).outputs[0],
    )  # the cookie stays in view
    dens = M(
        "MULTIPLY",
        dens,
        add("MapRange", {"Value": r, "From Min": radius, "From Max": radius * 0.78}, interpolation_type="SMOOTHSTEP").outputs[0],
    )
    dens = M(
        "MULTIPLY", dens, add("MapRange", {"Value": r, "From Min": 0.006, "From Max": 0.024}, interpolation_type="SMOOTHSTEP").outputs[0]
    )
    col = add("ValToRGB", {0: dens})
    e = col.color_ramp.elements
    e[0].color = (*lin("#FF6A14"), 1)
    e[1].color = (*lin("#FFD27A"), 1)
    e.new(0.45).color = (*lin("#FFA030"), 1)
    em = add("Emission", {"Color": col.outputs[0], "Strength": M("MULTIPLY", M("POWER", dens, 1.5), 90.0 if dark else 16.0)})
    sc = add(
        "VolumeAbsorption",
        {"Color": (1, 0.45, 0.12, 1) if dark else (1, 0.60, 0.14, 1), "Density": M("MULTIPLY", dens, 22.0 if dark else 120.0)},
    )
    t.links.new(add("AddShader", {0: em.outputs[0], 1: sc.outputs[0]}).outputs[0], out.inputs["Volume"])
    body = height - radius
    p = np.concatenate([[(1e-5, 0.0008)], np.c_[np.full(8, radius), np.linspace(0.0008, body, 8)], arc(0, body, radius, 1, 89.9, 60)])
    o = lathe("mist", p, m, parent, 96)
    o.visible_shadow = False
    return o


def storm(root, dark):
    """Everything that whirls inside the dome, around an axis that leans towards the viewer."""
    rng = np.random.default_rng(11)
    inner = WIDE - WALL - 0.0012
    body = TALL - WIDE
    eye = np.array([0, 0, 0.058])
    axis = link(bpy.data.objects.new("axis", None), root)
    axis.location = eye
    lean = Matrix.Rotation(math.radians(-10), 3, "Y") @ Matrix.Rotation(math.radians(17), 3, "X")
    axis.rotation_euler = lean.to_euler()
    L = np.array(lean)

    def fits(p, s=0.0):  # p in the storm's own frame
        x, y, z = L @ p + eye
        r = math.hypot(x, y)
        return r + s < inner and (z < body or math.hypot(r, z - body) + s < inner) and z - s > 0.0015

    spot = lambda r, a, z: np.array([math.cos(a) * r, math.sin(a) * r, z])
    spark, t, out, add = nodes("spark")
    e = add("Emission", {"Color": (*lin("#FF9C2A" if dark else "#F07A00"), 1), "Strength": 22.0 if dark else 1.0})
    t.links.new(e.outputs[0], out.inputs["Surface"])
    shapes = [np.array(v) for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
    faces = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    for low, high, count, speed in (
        (0.030, 0.046, 200, 16),
        (0.042, 0.054, 260, 11),
        (0.050, inner, 240, 7),
    ):  # fine sparks, drawn into arcs
        v, f = [], []
        turn = link(bpy.data.objects.new("turn", None), axis)
        while len(v) < count * 6:
            r, a, z = rng.uniform(low, high), rng.uniform(0, 6.28), rng.uniform(-0.055, 0.062)
            s = (0.00013 + 0.00042 * rng.random() ** 4) * (1 if dark else 2.2)
            if not all(fits(spot(r, a + math.radians(speed) * q, z), s) for q in (-1, 0, 1)):
                continue
            f += [tuple(i + len(v) for i in q) for q in faces]
            v += [spot(r, a, z) + k * s for k in shapes]
        mesh("sparks", v, f, None, spark, turn)
        spin(turn, speed)
        for kid in turn.children:
            kid.cycles.motion_steps = 4
    glow = trail_light("storm light", "#FFB049", 0.05, 14) if dark else trail_light("storm light", "#F07A00", 0.45, 1.0, vanish=True)
    for k in range(14):  # long threads that climb around the cookie
        a0, span, z0, rise, r0, r1 = (
            rng.uniform(0, 6.28),
            rng.uniform(2.2, 4.6),
            rng.uniform(-0.045, 0.02),
            rng.uniform(0.012, 0.035),
            rng.uniform(0.044, 0.056),
            rng.uniform(0.040, 0.055),
        )
        q = np.linspace(0, 1, 160)
        path = np.array([spot(r0 + (r1 - r0) * u, a0 + span * u, z0 + rise * u) for u in q])
        ok = np.array([fits(p, 0.0006) for p in path])
        path = path[: np.argmin(ok)] if not ok.all() else path
        if len(path) > 40:
            ribbon(path @ L.T + eye, glow, rng.uniform(0.0005, 0.0011) * (1 if dark else 1.9), root)
    gold = shiny(0.2)
    hide(gold)
    whirl = link(bpy.data.objects.new("whirl", None), axis)
    spots = []
    for k in range(40000):  # golden cookies, clear of the big one and of each other
        if len(spots) >= 24:
            break
        s = 0.0085 - 0.0047 * (len(spots) / 24) ** 0.7
        p = spot(rng.uniform(0.026, inner), rng.uniform(0, 6.28), rng.uniform(-0.052, 0.06))
        if not fits(p, s * 1.15):
            continue
        w = L @ p + eye
        flat = math.hypot(w[0], w[2] - R)
        if abs(w[1]) < 0.012 + s and flat < R + s or w[1] < 0 and flat < R * 0.80:
            continue  # not in the cookie, not in front of its middle
        if any(np.linalg.norm((w - q)[[0, 2]]) < (s + k2) * 1.15 for q, k2 in spots):
            continue
        spots.append((w, s))
        g = twin(gold, whirl)
        g.location = p
        g.scale = [s / 0.01] * 3
        g.rotation_euler = aim(rng, 64, 0.42)
    spin(whirl, 0.45)
    mist(root, inner, TALL - WALL - 0.001, dark)
    for name, at, watts, size in (("heart", (0, 0.030, 0.072), 1.7, 0.02), ("low", (0, -0.040, 0.010), 0.10, 0.012)):
        d = bpy.data.lights.new(name, "POINT")
        d.energy = watts * (1 if dark else 1.6)
        d.color = lin("#FFAE5A")
        d.shadow_soft_size = size
        o = link(bpy.data.objects.new(name, d), root)
        o.location = at
        o.visible_transmission = o.visible_glossy = o.visible_camera = False


def contents(theme, w, h):
    s = fresh(w, h)
    s.render.use_motion_blur = True
    s.render.motion_blur_shutter = 1.0
    s.frame_set(1)
    dark = theme == "dark"
    cookie = kit.cookie(1, R, detail=1000)
    hide(cookie)
    m, t, out, add = nodes("plinth")
    n = add("TexNoise", {"Scale": 260, "Detail": 4})
    t.links.new(add("TexCoord").outputs["Object"], n.inputs["Vector"])
    top = add("ValToRGB", {0: add("SeparateXYZ", {"Vector": add("NewGeometry").outputs["Normal"]}).outputs["Z"]})
    e = top.color_ramp.elements
    e[0].color, e[1].color = (
        ((*lin("#17191D"), 1),) * 2 if dark else ((0.28, 0.30, 0.355, 1), (0.53, 0.55, 0.60, 1))
    )  # by day a cool grey, darker at the side
    b = add(
        "BsdfPrincipled",
        {
            "Base Color": top.outputs[0],
            "Roughness": add("MapRange", {"Value": n.outputs[0], "To Min": 0.30, "To Max": 0.42}).outputs[0],
            "Coat Weight": 0.15,
            "Coat Roughness": 0.12,
        },
    )
    t.links.new(b.outputs[0], out.inputs["Surface"])
    for x, raging in ((-APART, False), (APART, True)):
        root = link(bpy.data.objects.new("place", None))
        root.location = (x, 0, 0)
        plinth(FOOT, HIGH, m, root)
        top = link(bpy.data.objects.new("top", None), root)
        top.location.z = HIGH
        hub = link(bpy.data.objects.new("hub", None), top)
        hub.location.z = R - 0.0022
        hub.rotation_euler = (math.radians(80), 0, 0)
        c = twin(cookie, hub)
        c.location.z = -0.0068 * R / 0.045
        if raging:
            storm(top, dark)
            dome(
                WIDE,
                TALL,
                WALL,
                clear_glass(density=1.0 if dark else 9.0, line=None if dark else "#7E9ACB", outline=0.62),
                top,
            )


def light(theme):
    if theme == "dark":
        night_set(sun=(0.0, 0.30), haze=(0.45, 0.05), glow=0.35, shine=0.5, bounce=0.04, gloss=0.16)
        o = softbox("single soft light", (-0.66, -0.24, 0.56), (-APART, 0, 0.055), (0.30, 0.30), 3.4, (1, 0.88, 0.72), spread=60)
        o.visible_glossy = o.visible_transmission = False
        softbox("left edge", (-0.75, 0.35, 0.30), (0, 0, 0.08), (0.06, 0.7), 1.6, (0.72, 0.85, 1))
        softbox("dome left", (-0.30, 0.10, 0.35), (APART, 0, 0.09), (0.05, 0.9), 0.7, (0.85, 0.92, 1), spread=70)
        softbox("dome right", (0.95, 0.30, 0.35), (APART, 0, 0.09), (0.07, 0.7), 2.4, (0.80, 0.90, 1), spread=60)
        softbox("dome crown", (APART + 0.05, 0.35, 0.75), (APART, 0, 0.13), (0.5, 0.05), 1.6, (1, 0.93, 0.84), spread=70)
        spill = softbox("spill", (APART, 0, 0.22), (APART, 0, 0), (0.10, 0.10), 8.0, lin("#FFA848"), spread=170)
        spill.visible_glossy = spill.visible_transmission = False
        only(spill, "floor")
    else:
        day_set(key=(-1.5, -1.0, 1.9), watts=105, fill=0.36, mirrored=False)
        strip = softbox("dome left", (-0.30, 0.05, 0.40), (APART, 0, 0.09), (0.05, 0.9), 6, (1, 1, 1), spread=70)
        strip.visible_diffuse = False
        tint((APART, -0.02, 0.0002), 0.225, "#FFCB85", 0.85)
        for x in (-APART, APART):
            tint((x + 0.005, -0.002, 0.0003), FOOT * 1.5, "#9AA2B2", full=0.60)


def view(theme):
    if theme == "dark":
        camera(CAMERA, lens=170, shift=(0, -0.072))
    else:
        camera((0, -2.6, 0.235), lens=170, shift=(0, -0.318))  # by day the floor shows more, for the glow on it


def develop(exr, theme):
    light = load(exr)[..., :3]
    h, w = light.shape[:2]
    k = w / 2560
    if theme == "dark":
        rgb = melt(film(bloom(light, amount=0.16)), theme, edge_mask(w, h, 0.10, 0.10, 0.08, 0.10))
    else:
        rgb = melt(
            on_white(film(light), film(load(exr.replace(".exr", "-bare.exr"))[..., :3])), theme, edge_mask(w, h, 0.04, 0.04, 0.04, 0.04)
        )
    names = [(n, (1280 + x * 728) * k, 912 * k, 104 * k, 720, -0.04, "m") for n, x in (("Your real game", -1), ("The copy", 1))]
    return write(rgb, type_mask(w, h, names), INK[theme])


if __name__ == "__main__":
    themes, w, h, samples, folder = options(2560, 1000, 512)
    for theme in themes:
        t0 = time.time()
        contents(theme, w, h)
        light(theme)
        view(theme)
        exr = shoot(os.path.join(tempfile.gettempdir(), f"copy-{theme}.exr"), samples)
        if theme == "light":
            empty_set(exr.replace(".exr", "-bare.exr"))
        save(os.path.join(folder, f"5-copy-{theme}.webp"), develop(exr, theme))
        print("done", theme, round(time.time() - t0, 1), "s")
