"""Eight app icons: a thick tile of dark liquid glass, an ember deep inside, the symbol as a second layer of glass on top.
One set for both page colours, 512 x 512 with a transparent background.
blender -b --factory-startup -P docs/art/icons.py [-- 512 256 some/folder/ clicking golden ...]"""

import math
import os
import sys
import tempfile
import time

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from props import (
    air,
    blur,
    camera,
    clear_glass,
    fresh,
    lin,
    load,
    mesh,
    nodes,
    options,
    rounded_rect,
    save,
    shoot,
    smooth,
    softbox,
    solid,
)

U = 0.001  # symbols are drawn in millimetres on a 60 mm tile
TILE, CORNER, THICK, RIM = 60, 16.5, 11, 4.4


# ---------------------------------------------------------------- shapes as distances: negative inside, in millimetres

X, Y = np.meshgrid(np.arange(-20, 20.01, 0.125), np.arange(-20, 20.01, 0.125), indexing="ij")
P = np.stack([X, Y], -1)


def circle(x, y, r):
    return np.hypot(X - x, Y - y) - r


def box(x, y, w, h, r):
    qx, qy = np.abs(X - x) - w / 2 + r, np.abs(Y - y) - h / 2 + r
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def line(points, w):
    """A stroke with round ends through the points."""
    d = np.full(X.shape, 1e9)
    for a, b in zip(np.array(points[:-1], float), np.array(points[1:], float)):
        t = np.clip(((P - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
        d = np.minimum(d, np.linalg.norm(P - a - t[..., None] * (b - a), axis=-1))
    return d - w / 2


def polygon(points, r=0.0):
    """Any polygon, its corners rounded by growing it by r (draw it that much smaller)."""
    v = np.array(points, float)
    d = np.full(X.shape, 1e9)
    inside = np.zeros(X.shape, bool)
    for a, b in zip(v, np.roll(v, -1, 0)):
        t = np.clip(((P - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1)
        d = np.minimum(d, np.linalg.norm(P - a - t[..., None] * (b - a), axis=-1))
        inside ^= ((a[1] > Y) != (b[1] > Y)) & (X < (b[0] - a[0]) * (Y - a[1]) / (b[1] - a[1] + 1e-12) + a[0])
    return np.where(inside, -d, d) - r


def both(*d):
    return np.minimum.reduce(d)


def cut(a, b):
    return np.maximum(a, -b)


def arc_points(x, y, r, a0, a1, n=60):
    t = np.radians(np.linspace(a0, a1, n))
    return np.c_[x + r * np.cos(t), y + r * np.sin(t)]


def soft(a, b, k=2.0):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def clicking():
    a = np.array([(0, 0), (0, -0.86), (0.2, -0.675), (0.335, -0.985), (0.475, -0.925), (0.342, -0.622), (0.615, -0.6)]) * 31
    a = a - (a.max(0) + a.min(0)) / 2
    m = a.mean(0)
    return [polygon(m + (a - m) * 0.93, 1.35)]


def golden():
    a = np.arctan2(Y, X)
    wobble = 0.14 * np.sin(5 * a + 0.6) + 0.10 * np.sin(9 * a)
    disc = np.hypot(X, Y) - 16.2 - wobble
    bite = both(circle(13.6, 12.6, 6.4), circle(17.8, 5.2, 4.4), circle(6.6, 17.8, 4.2))
    body = cut(disc, bite)
    ring = np.maximum(body, -(body + 3.8))
    chips = both(circle(-5.6, 5.0, 2.7), circle(3.4, 1.4, 2.4), circle(-3.6, -5.6, 2.9), circle(6.2, -7.2, 2.5))
    return [both(ring, chips)]


def buying():
    return [both(box(-11.4, -9.9, 10.2, 11.4, 2.1), box(0, -5.0, 10.2, 21.2, 2.1), box(11.4, 0.1, 10.2, 31.4, 2.1))]


def leaf_shape(x, y, length, width, turn):
    """The space two circles share: a leaf from (x, y) outwards."""
    R = (length**2 / 4 + width**2 / 4) / width
    t = math.radians(turn)
    c, s = math.cos(t), math.sin(t)
    u, v = (X - x) * c + (Y - y) * s - length / 2, -(X - x) * s + (Y - y) * c
    return np.maximum(np.hypot(u, v + R - width / 2) - R, np.hypot(u, v - R + width / 2) - R) - 0.7


def garden():
    stalk = line(np.c_[1.4 * np.sin(np.linspace(0, 1, 30) * 2.6) - 0.4, np.linspace(-16, 1.5, 30)], 3.5)
    return [both(stalk, leaf_shape(0, 0, 17.4, 11.6, 38), leaf_shape(0, -4.6, 16.0, 10.6, 148))]


def insight():
    R = 19.6
    lens = np.maximum(np.hypot(X, Y + 10.2) - R, np.hypot(X, Y - 10.2) - R) - 1.2
    return [both(np.maximum(lens, -(lens + 3.5)), circle(0, 0, 4.7))]


def blatant():
    return [polygon(np.array([(4.6, 17.0), (-9.6, -1.6), (-1.6, -1.6), (-4.6, -17.0), (9.6, 2.8), (1.6, 2.8)]) * 0.93, 1.35)]


def restore():
    ring = line(arc_points(0, -0.6, 12.6, 128, -158, 90), 3.9)
    head = polygon([(-14.4, 15.4), (-13.4, 4.6), (-3.6, 9.4)], 1.1)
    return [both(ring, head)]


def background():
    front = box(-3.6, -4.2, 25.4, 20.2, 4.4)
    back = box(5.4, 5.4, 25.4, 20.2, 4.4)
    return [front, cut(np.maximum(back, -(back + 3.3)), front - 2.0)]


SYMBOLS = {f.__name__: f for f in (clicking, golden, buying, garden, insight, blatant, restore, background)}


# ---------------------------------------------------------------- from distance to glass


def raise_shape(name, d, deep, r, material, parent=None):
    """Extrude a 2D distance field by `deep` with edges rounded by r, as one smooth mesh (surface nets)."""
    step = 0.125
    ys = np.arange(-deep / 2 - 0.5, deep / 2 + 0.51, 0.25)
    q = np.abs(ys) - deep / 2 + r
    a = d[:, None, :] + r
    b = q[None, :, None]
    f = (np.hypot(np.maximum(a, 0), np.maximum(b, 0)) + np.minimum(np.maximum(a, b), 0) - r).astype(np.float32)
    size = np.array(f.shape)
    axes = np.array([step, 0.25, step])
    start = np.array([-20, ys[0], -20])
    total = np.zeros((*(size - 1), 3), np.float32)
    count = np.zeros(size - 1, np.uint8)
    for ax in range(3):  # where the surface crosses the edges of each little cell
        i0 = [slice(None)] * 3
        i1 = [slice(None)] * 3
        i0[ax] = slice(0, -1)
        i1[ax] = slice(1, None)
        f0, f1 = f[tuple(i0)], f[tuple(i1)]
        hit = (f0 < 0) != (f1 < 0)
        t = np.where(hit, f0 / np.where(hit, f0 - f1, 1), 0)
        o1, o2 = [k for k in range(3) if k != ax]
        for s1 in (0, 1):
            for s2 in (0, 1):
                sl = [slice(None)] * 3
                sl[o1] = slice(s1, size[o1] - 1 + s1)
                sl[o2] = slice(s2, size[o2] - 1 + s2)
                h = hit[tuple(sl)]
                count += h
                total[..., ax] += np.where(h, t[tuple(sl)], 0)
                total[..., o1] += h * s1
                total[..., o2] += h * s2
    live = count > 0
    number = np.full(live.shape, -1)
    number[live] = np.arange(live.sum())
    cell = np.argwhere(live)
    v = (cell + total[live] / count[live][:, None]) * axes + start
    grad = np.gradient(f, step, 0.25, step)
    at = np.minimum(np.round((v - start) / axes).astype(int), size - 1)
    n = np.stack([g[tuple(at.T)] for g in grad], 1)
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-9)[:, None]
    faces = []
    for ax in range(3):
        i0 = [slice(1, -1)] * 3
        i1 = [slice(1, -1)] * 3
        i0[ax] = slice(0, -1)
        i1[ax] = slice(1, None)
        f0, f1 = f[tuple(i0)] < 0, f[tuple(i1)] < 0
        o1, o2 = [k for k in range(3) if k != ax]
        where = np.argwhere(f0 != f1)
        where[:, o1] += 1
        where[:, o2] += 1
        flip = f0[f0 != f1]
        c = []
        for s1, s2 in ((1, 1), (0, 1), (0, 0), (1, 0)):
            w = where.copy()
            w[:, o1] -= s1
            w[:, o2] -= s2
            c.append(number[tuple(w.T)])
        c = np.stack(c, 1)
        c[flip ^ (ax == 1)] = c[flip ^ (ax == 1)][:, ::-1]
        faces.append(c[:, ::-1])
    o = mesh(name, v * U, np.concatenate(faces), n, material, parent)
    edge = np.exp(-(((np.abs(n[:, 1]) - 0.62) / 0.16) ** 2)) * (v[:, 1] < 0) * (0.12 + 0.88 * np.clip(n[:, 2] * 0.9 - n[:, 0] * 0.25, 0, 1))
    o.data.attributes.new("lit", "FLOAT", "POINT").data.foreach_set("value", edge.astype(np.float32))
    at = np.minimum(np.round((v[:, [0, 2]] + 20) / step).astype(int), len(X) - 1)
    o.data.attributes.new("core", "FLOAT", "POINT").data.foreach_set("value", smooth(-d[at[:, 0], at[:, 1]], 0.5, 3.6).astype(np.float32))
    return o  # 0 at the edge, 1 inside


def symbol_glass(gold=False, fire=False):
    """The second layer: glass that carries light of its own, brightest along its edges, a little see-through in the middle."""
    m, t, out, add = nodes("symbol")
    M = lambda op, a, b=0.0: add("Math", {0: a, 1: b}, operation=op).outputs[0]
    z = add("SeparateXYZ", {"Vector": add("NewGeometry").outputs["Position"]}).outputs["Z"]
    up = add("MapRange", {"Value": z, "From Min": -0.018, "From Max": 0.018}).outputs[0]
    top, foot = ("#FFD24A", "#FF9410") if gold else ("#FFFFFF", "#FFD0A0") if fire else ("#FFFFFF", "#FFE6C4")
    c = add("ValToRGB", {0: up})
    c.color_ramp.elements[0].color, c.color_ramp.elements[1].color = (*lin(foot), 1), (*lin(top), 1)
    lit, core = add("Attribute", attribute_name="lit").outputs["Fac"], add("Attribute", attribute_name="core").outputs["Fac"]
    body = M(
        "MULTIPLY",
        add("MapRange", {"Value": core, "To Min": 0.92, "To Max": 0.66}).outputs[0],
        add("MapRange", {"Value": up, "To Min": 0.84, "To Max": 1.0}).outputs[0],
    )
    b = add(
        "BsdfPrincipled",
        {
            "Base Color": c.outputs[0],
            "Roughness": 0.07,
            "IOR": 1.45,
            "Transmission Weight": 1,
            "Emission Color": c.outputs[0],
            "Emission Strength": M("ADD", body, M("MULTIPLY", lit, 1.6)),
        },
    )
    t.links.new(b.outputs[0], out.inputs["Surface"])
    return m


def shade_of(shapes):
    """The soft shadow that the symbol drops into the glass, as an image over the middle 40 mm of the tile."""
    d = np.minimum.reduce(shapes)
    mask = (d < 0.3).astype(float)[..., None]
    soft = np.clip(0.75 * blur(mask, 9) + 0.55 * blur(mask, 24), 0, 1)[..., 0].T
    n = soft.shape[0]
    im = bpy.data.images.new("shade", n, n, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.dstack([soft, soft, soft, np.ones_like(soft)]).astype(np.float32).ravel())
    im.pack()
    return im


def ember_plate(theme_glow, hot, strength, shade):
    """What lies deep in the tile: night at the top, a sunrise at the foot, and the shadow of the symbol."""
    m, t, out, add = nodes("deep")
    c = add("SeparateXYZ", {"Vector": add("NewGeometry").outputs["Position"]})
    M = lambda op, a, b=0.0: add("Math", {0: a, 1: b}, operation=op).outputs[0]
    x, z = M("DIVIDE", c.outputs["X"], 0.036), M("DIVIDE", M("ADD", c.outputs["Z"], 0.036), 0.034)
    r2 = M("ADD", M("MULTIPLY", x, x), M("MULTIPLY", z, z))
    g = M("EXPONENT", M("MULTIPLY", r2, -1.7))
    at = add(
        "CombineXYZ", {"X": M("DIVIDE", M("ADD", c.outputs["X"], 0.020), 0.040), "Y": M("DIVIDE", M("ADD", c.outputs["Z"], 0.0216), 0.040)}
    )
    dark = add("TexImage", {"Vector": at.outputs[0]}, image=shade, extension="CLIP").outputs["Color"]
    left = M("SUBTRACT", 1.0, M("MULTIPLY", dark, 0.62))
    r = add("ValToRGB", {0: g})
    e = r.color_ramp.elements
    e[0].color = (*lin(theme_glow), 1)
    e[1].color = (*lin(hot), 1)
    light = add("Emission", {"Color": r.outputs[0], "Strength": M("MULTIPLY", M("MULTIPLY", M("POWER", g, 1.5), strength), left)})
    up = add("MapRange", {"Value": c.outputs["Z"], "From Min": -0.03, "From Max": 0.03}).outputs[0]
    base = add("ValToRGB", {0: up})
    base.color_ramp.elements[0].color, base.color_ramp.elements[1].color = (*lin("#14100E"), 1), (*lin("#262C38"), 1)
    body = add("Emission", {"Color": base.outputs[0], "Strength": M("MULTIPLY", left, 0.62)})
    t.links.new(add("AddShader", {0: light.outputs[0], 1: body.outputs[0]}).outputs[0], out.inputs["Surface"])
    return m


def icon(name, size):
    s = fresh(size, size)
    fire, gold = name == "blatant", name == "golden"
    glass = clear_glass(density=1)
    solid("tile", rounded_rect(TILE * U, TILE * U, CORNER * U), THICK * U, RIM * U, glass, lit=1.0)
    shapes = SYMBOLS[name]()
    deep = ember_plate("#F2500C" if fire else "#E8821E", "#FF8A34" if fire else "#FFB648", 2.3 if fire else 1.25, shade_of(shapes))
    o = solid("deep", rounded_rect((TILE - 1.6) * U, (TILE - 1.6) * U, (CORNER - 0.8) * U), 2.2 * U, 1.0 * U, deep, lit=0)
    o.location.y = 3.2 * U
    face = symbol_glass(gold, fire)
    for k, d in enumerate(shapes):
        o = raise_shape("symbol", d, 5.0, 1.5, face)
        o.location.y = -(THICK / 2 + 3.2 - (0 if k == 0 else 1.6)) * U
    air("dark", ("#0B0D12", "#8FA3C4"), 0.55)
    softbox("above", (0, -0.05, 0.13), (0, 0, 0), (0.09, 0.05), 0.30, (0.95, 0.97, 1))
    softbox("front", (-0.05, -0.20, 0.12), (0, 0, 0), (0.12, 0.06), 0.22, (1, 0.97, 0.92))
    softbox("left", (-0.12, -0.03, 0.02), (0, 0, 0), (0.02, 0.10), 0.05, (0.85, 0.92, 1))
    softbox("foot", (0, -0.05, -0.12), (0, 0, 0), (0.08, 0.03), 0.07, lin("#FFB454"))
    camera((0, -0.60, 0), (0, 0, 0), lens=36 * 0.60 / (TILE * U * 1.10))
    return s


def straight_alpha(exr):
    """Icons are graphics, not photographs: plain sRGB with a soft shoulder keeps whites white and embers saturated."""
    a = load(exr)
    al = np.clip(a[..., 3:4], 0, 1)
    x = np.where(al > 1e-4, a[..., :3] / np.maximum(al, 1e-4), 0)
    x = np.where(x > 0.62, 0.62 + 0.38 * (1 - np.exp(-(x - 0.62) / 0.38)), np.maximum(x, 0))
    return np.dstack([np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055), al])


if __name__ == "__main__":
    _, w, _, samples, folder = options(512, 512, 384)
    for name in [n for n in SYMBOLS if n in sys.argv] or SYMBOLS:
        t0 = time.time()
        icon(name, w)
        exr = shoot(os.path.join(tempfile.gettempdir(), f"icon-{name}.exr"), samples, 0.008, transparent=True)
        save(os.path.join(folder, f"icon-{name}.webp"), straight_alpha(exr), 92)
        print("done", name, round(time.time() - t0, 1), "s")
