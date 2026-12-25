"""Shared kit for the README pictures: cookie planet, liquid glass, type, light and the render call.

Everything is procedural: no downloaded models, textures or HDRIs. Sizes are metres at real scale (a cookie is 9 cm).
Import it from a script in this folder and run that one:

    blender -b --factory-startup -P docs/art/<script>.py

Where things sit when they are made:
    cookie                   on z = 0, centred on the origin, top up
    slab, letters, pointer   in the XY plane, facing +Z, like Blender's own text; face() puts them in front of a camera
"""
import math
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import bpy
import numpy as np
from mathutils import Matrix, Vector, geometry

PAGE = {"dark": "#0D1117", "light": "#FFFFFF"}
FONT_SOURCE = "/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf"
TAU = 2 * math.pi


# ---------------------------------------------------------------------------------------------- colour and nodes

def rgb(code):
    """#RRGGBB as the scene-linear colour Blender's sockets want."""
    c = [int(code.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c) + (1.0,)


class Nodes:
    """Thin wrapper that lets a shader graph read like a formula."""

    def __init__(self, tree, clear=False):
        self.tree = tree
        if clear:
            tree.nodes.clear()

    def __call__(self, kind, inputs=None, **props):
        node = self.tree.nodes.new(kind)
        for key, value in props.items():
            setattr(node, key, value)
        for key, value in (inputs or {}).items():
            self.put(node.inputs[key], value)
        return node

    def put(self, socket, value):
        if isinstance(value, bpy.types.Node):
            value = next(o for o in value.outputs if o.enabled)
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def math(self, op, a, b=0.0, c=0.0, clamp=False):
        return self("ShaderNodeMath", {0: a, 1: b, 2: c}, operation=op, use_clamp=clamp)

    def mix(self, factor, a, b):
        """Colour mix."""
        node = self("ShaderNodeMix", data_type="RGBA")
        fac = next(s for s in node.inputs if s.enabled and s.name == "Factor")
        one = next(s for s in node.inputs if s.enabled and s.name == "A")
        two = next(s for s in node.inputs if s.enabled and s.name == "B")
        for socket, value in ((fac, factor), (one, a), (two, b)):
            self.put(socket, value)
        return next(o for o in node.outputs if o.enabled)

    def ramp(self, factor, stops, mode="EASE"):
        node = self("ShaderNodeValToRGB", {0: factor})
        node.color_ramp.interpolation = mode
        elements = node.color_ramp.elements
        while len(elements) < len(stops):
            elements.new(0.5)
        for element, (at, colour) in zip(elements, stops):
            element.position, element.color = at, colour
        return node.outputs[0]

    def noise(self, vector, scale, detail=3.0, roughness=0.55):
        return self("ShaderNodeTexNoise", {"Vector": vector, "Scale": scale, "Detail": detail, "Roughness": roughness}).outputs[0]

    def attribute(self, name):
        return self("ShaderNodeAttribute", attribute_name=name).outputs[2]


def _material(name, **inputs):
    """Principled material; inputs are the socket names with _ for spaces."""
    material = bpy.data.materials.new(name)
    nodes = Nodes(material.node_tree)
    shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for key, value in inputs.items():
        nodes.put(shader.inputs[key.replace("_", " ")], value)
    return material, nodes, shader


def _once(name, make):
    """Reuse a material that this run already built."""
    return bpy.data.materials.get(name) or make(name)


# ---------------------------------------------------------------------------------------------- noise, in numpy

_POOL = ThreadPoolExecutor()


def _threaded(fn, points):
    parts = np.array_split(points, max(1, len(points) // 30000))
    done = list(_POOL.map(fn, parts))
    if isinstance(done[0], tuple):
        return tuple(np.concatenate(part) for part in zip(*done))
    return np.concatenate(done)


def _hash(x, y, z, seed):
    h = x.astype(np.uint32) * np.uint32(0x8DA6B343)
    h += y.astype(np.uint32) * np.uint32(0xD8163841)
    h += z.astype(np.uint32) * np.uint32(0xCB1AB31F)
    h += np.uint32((seed * 0x9E3779B1) & 0xFFFFFFFF)
    h ^= h >> np.uint32(15)
    h *= np.uint32(0x2C1B3C6D)
    h ^= h >> np.uint32(12)
    h *= np.uint32(0x297A2D39)
    h ^= h >> np.uint32(15)
    return h


def noise(points, seed=0):
    """Gradient noise, about -1 to 1."""
    def part(p):
        i = np.floor(p).astype(np.int32)
        f = (p - i).astype(np.float32)
        u = f * f * f * (f * (f * 6 - 15) + 10)
        total = np.zeros(len(p), np.float32)
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    h = _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
                    g = ((h & np.uint32(1023)) / 511.5 - 1) * (f[:, 0] - dx)
                    g += ((h >> np.uint32(10) & np.uint32(1023)) / 511.5 - 1) * (f[:, 1] - dy)
                    g += ((h >> np.uint32(20) & np.uint32(1023)) / 511.5 - 1) * (f[:, 2] - dz)
                    w = (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1])
                    total += (w * (u[:, 2] if dz else 1 - u[:, 2]) * g).astype(np.float32)
        return total * 1.5
    return _threaded(part, points)


def fbm(points, octaves=4, seed=0, gain=0.5):
    total, size, scale = 0.0, 1.0, 1.0
    for k in range(octaves):
        total = total + size * noise(points * scale, seed + 31 * k)
        size, scale = size * gain, scale * 2.03
    return total


def cells(points, seed=0):
    """Distance to the nearest and second nearest random seed point, and a random number for the nearest."""
    def part(p):
        i = np.floor(p).astype(np.int32)
        f = (p - i).astype(np.float32)
        one = np.full(len(p), 9.0, np.float32)
        two, who = one.copy(), np.zeros(len(p), np.float32)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    h = _hash(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
                    x = dx + (h & np.uint32(1023)) / 1023 - f[:, 0]
                    y = dy + (h >> np.uint32(10) & np.uint32(1023)) / 1023 - f[:, 1]
                    z = dz + (h >> np.uint32(20) & np.uint32(1023)) / 1023 - f[:, 2]
                    d = (x * x + y * y + z * z).astype(np.float32)
                    first = d < one
                    two = np.where(first, one, np.minimum(two, d))
                    one = np.where(first, d, one)
                    who = np.where(first, ((h * np.uint32(2654435761)) >> np.uint32(16)) / 65535, who)
        return np.sqrt(one), np.sqrt(two), who.astype(np.float32)
    return _threaded(part, points)


def _step(low, high, x):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def _bump(x, at, width):
    return np.exp(-((x - at) / width) ** 2)


# ---------------------------------------------------------------------------------------------- meshes

def _mesh(name, co, faces, material=None, smooth=True, normals=None, **attributes):
    """Mesh object from arrays. faces is a list of index arrays, one per polygon size."""
    me = bpy.data.meshes.new(name)
    faces = [np.asarray(f, np.int32) for f in faces]
    corners = np.concatenate([f.ravel() for f in faces])
    sizes = np.concatenate([np.full(len(f), f.shape[1], np.int32) for f in faces])
    me.vertices.add(len(co))
    me.vertices.foreach_set("co", np.asarray(co, np.float32).ravel())
    me.loops.add(len(corners))
    me.loops.foreach_set("vertex_index", corners)
    me.polygons.add(len(sizes))
    me.polygons.foreach_set("loop_start", np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32))
    me.update(calc_edges=True)
    me.shade_smooth() if smooth else me.shade_flat()
    for key, values in attributes.items():
        values = np.asarray(values, np.float32)
        kind, field = ("FLOAT_VECTOR", "vector") if values.ndim == 2 else ("FLOAT", "value")
        me.attributes.new(key, kind, "POINT").data.foreach_set(field, values.ravel())
    if normals is not None:
        me.normals_split_custom_set_from_vertices(np.asarray(normals, np.float32).tolist())
    if material:
        me.materials.append(material)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def _grid(rows, columns, wrap=False):
    """Quads between rows of points; wrap closes each row into a ring."""
    i, j = np.meshgrid(np.arange(rows - 1), np.arange(columns if wrap else columns - 1), indexing="ij")
    k = (j + 1) % columns
    return np.stack([i * columns + j, (i + 1) * columns + j, (i + 1) * columns + k, i * columns + k], -1).reshape(-1, 4)


def _frames(normals):
    """Two directions across each normal."""
    helper = np.where(np.abs(normals[:, 2:3]) < 0.9, np.array([[0.0, 0.0, 1.0]]), np.array([[1.0, 0.0, 0.0]]))
    a = np.cross(helper, normals)
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    return a, np.cross(normals, a)


def _parent(child, parent):
    child.parent = parent
    return child


# ---------------------------------------------------------------------------------------------- the cookie

def dough(name="dough"):
    """Baked dough, dry and matte. Reads bake (0 pale to 1 dark) and crack (0 crust to 1 torn crumb) from the mesh."""
    material, n, shader = _material(name, Specular_IOR_Level=0.22, Diffuse_Roughness=0.9, Subsurface_Weight=0.015, Subsurface_Scale=0.0002)
    shader.inputs["Subsurface Radius"].default_value = (1.0, 0.45, 0.2)
    at = n("ShaderNodeAttribute", attribute_name="spot").outputs["Vector"]             # millimetres on the raw dough
    bake, crack = n.attribute("bake"), n.attribute("crack")
    coarse, fine = n.noise(at, 1.1, 4, 0.6), n.noise(at, 5.5, 3, 0.6)
    tone = n.math("ADD", bake, n.math("MULTIPLY_ADD", coarse, 0.5, -0.25))
    tone = n.math("ADD", tone, n.math("MULTIPLY_ADD", fine, 0.34, -0.17), clamp=True)
    crust = n.ramp(tone, [(0.0, rgb("#E6BA7A")), (0.3, rgb("#CF954C")), (0.58, rgb("#AA672D")), (0.82, rgb("#7A441E")), (1.0, rgb("#4C2911"))], "LINEAR")
    speck = n("ShaderNodeTexVoronoi", {"Vector": at, "Scale": 1.7}).outputs["Distance"]
    crust = n.mix(n.math("MULTIPLY", n.math("LESS_THAN", speck, 0.13), 0.55), crust, rgb("#5A3014"))
    n.put(shader.inputs["Base Color"], n.mix(n.math("MULTIPLY", crack, 0.8), crust, rgb("#E3B06A")))
    n.put(shader.inputs["Roughness"], n.math("MULTIPLY_ADD", coarse, 0.3, 0.6, clamp=True))
    crumb = n("ShaderNodeTexVoronoi", {"Vector": at, "Scale": 4.2}).outputs["Distance"]
    relief = n.math("ADD", n.math("MULTIPLY", crumb, 0.6), n.math("MULTIPLY", n.noise(at, 9.0, 4, 0.65), 0.9))
    n.put(shader.inputs["Normal"], n("ShaderNodeBump", {"Strength": 0.75, "Distance": 0.0001, "Height": relief}))
    return material


def chocolate(name="chocolate"):
    """Melted in the oven and set again: brown, glossy, with soft ripples and a few duller patches."""
    material, n, shader = _material(name, Specular_IOR_Level=0.5, Coat_Weight=0.3, Coat_Roughness=0.16)
    at = n("ShaderNodeAttribute", attribute_name="spot").outputs["Vector"]
    bloom = n.noise(at, 0.5, 5, 0.6)
    n.put(shader.inputs["Base Color"], n.ramp(bloom, [(0.3, rgb("#4A2210")), (0.55, rgb("#643118")), (0.8, rgb("#85502C"))]))
    n.put(shader.inputs["Roughness"], n.math("MULTIPLY_ADD", bloom, 0.45, 0.2))
    ripples = n.math("ADD", n.noise(at, 0.42, 2), n.math("MULTIPLY", n.noise(at, 4.0, 4, 0.6), 0.1))
    n.put(shader.inputs["Normal"], n("ShaderNodeBump", {"Strength": 0.4, "Distance": 0.0003, "Height": ripples}))
    return material


def sugar(name="sugar"):
    return _material(name, Base_Color=rgb("#FFF6E6"), Roughness=0.12, Transmission_Weight=0.85, IOR=1.5)[0]


def _crust(p, rim, seed):
    """Surface of baked dough at points p (millimetres): height in mm, bake and crack. rim: 0 middle to 1 edge."""
    def field(scale, octaves, k):
        return fbm(p / scale + 7.3 * k, octaves, seed + k)
    bend = np.stack([field(7, 2, 1 + k) for k in range(3)], 1) * 2.4 + np.stack([field(1.3, 2, 4 + k) for k in range(3)], 1) * 0.42
    swell, puff = field(19, 3, 7), np.abs(field(6.5, 2, 8))
    one, two, plate = cells((p + bend) / 11, seed + 9)       # the crust breaks into plates; some gaps stand open
    gap = two - one
    open_ = _step(-0.2, 0.45, field(16, 2, 10) + 0.5 * rim - 0.12)
    crack = open_ * (1 - _step(0.0, 0.02 + 0.055 * open_, gap + 0.012 * field(0.7, 2, 19)))
    edge = open_ * _bump(gap, 0.1, 0.06)
    one, two, _ = cells((p + 0.8 * bend) / 3.3, seed + 11)    # fine cracks, in patches
    split = _step(0.0, 0.35, field(8, 2, 12) + 0.05) * (1 - _step(0.01, 0.075, two - one))
    one, _, who = cells(p / 1.45, seed + 13)                  # burst bubbles, large and small
    pit = (who < 0.42) * (1 - _step(0.08, 0.2 + 0.4 * who, one))
    one, _, who = cells(p / 0.62, seed + 14)
    pit = pit + 0.4 * (who < 0.4) * (1 - _step(0.1, 0.4, one))
    one, _, _ = cells(p / 0.85 + 0.2 * bend, seed + 15)       # sandy crumb under the skin
    sand = 0.5 - one
    rough = field(0.55, 3, 16)
    height = 0.6 * swell + 0.6 * puff + (plate - 0.5) * 0.55 * open_ + 0.22 * edge
    height -= 1.2 * crack + 0.38 * split + 0.36 * pit
    height += 0.11 * sand + 0.08 * rough + 0.45 * crack * field(0.9, 3, 17)
    bake = 0.3 + 0.36 * _step(0.7, 1.02, rim) + 0.14 * swell + 0.42 * (puff - 0.2) + 0.22 * edge + 0.14 * field(3, 3, 18) + 0.34 * field(24, 3, 20)
    bake += 0.16 * sand + 0.16 * pit - 0.08 * split
    return height, bake, np.clip(crack + 0.55 * split, 0, 1)


def _spots(rng, count, reach, low, high, gap=0.7):
    """Loosely spread places for chocolate, big pieces first: x, y, size."""
    spots = []
    for size in np.sort(rng.uniform(low, high, count))[::-1]:
        best = None
        for _ in range(26):
            r, a = reach * math.sqrt(rng.random()), rng.random() * TAU
            x, y = r * math.cos(a), r * math.sin(a)
            room = min((math.hypot(x - s[0], y - s[1]) - size - s[2] for s in spots), default=99)
            if best is None or min(room, gap) > best[0]:
                best = (min(room, gap), x, y)
        spots.append((best[1], best[2], size))
    return spots


class _Chunk:
    """One piece of chocolate, a drop with a soft tip or a broken chunk: its outline from above and where it sits."""

    DROP = np.array([[0, 0.8], [0.06, 0.79], [0.16, 0.71], [0.32, 0.62], [0.54, 0.52], [0.75, 0.39], [0.92, 0.2], [1, 0], [0.96, -0.14], [0.8, -0.22], [0, -0.22]])

    def __init__(self, rng, size):
        self.size, self.sides, self.turn = size, int(rng.integers(4, 7)), rng.random() * TAU
        self.drop = rng.random() < 0.9
        self.wobble = rng.uniform(-0.09, 0.09, 4) * (0.35 if self.drop else 1)
        self.phase = rng.random(4) * TAU
        self.lip, self.lean = rng.uniform(0.07, 0.12) * size, rng.random() * TAU
        self.seed = int(rng.integers(1, 9999))
        self.tilt = 0.55 * rng.random() ** 1.6 if self.drop else 0.0
        if self.drop:                                         # profile of a drop, rounded off
            line = np.interp(np.linspace(0, 1, 400), np.linspace(0, 1, len(self.DROP)), np.arange(len(self.DROP)))
            low = np.floor(line).astype(int).clip(0, len(self.DROP) - 2)
            line = self.DROP[low] + (self.DROP[low + 1] - self.DROP[low]) * (line - low)[:, None]
            soft = np.exp(-np.linspace(-2, 2, 61) ** 2)
            line = np.stack([np.convolve(np.pad(line[:, k], 30, mode="reflect", reflect_type="odd"), soft / soft.sum(), "valid") for k in (0, 1)], 1)
            self.line = line * [1, rng.uniform(0.7, 1.05)]
            self.sink = rng.uniform(0.02, 0.2)                # how deep its foot is in the dough
            half = self.line[:np.argmax(self.line[:, 0]) + 1]
            self.waist = float(np.interp(-self.sink, -half[:, 1], half[:, 0]))
            self.deep = 0.35 * size
        else:
            self.deep = max(2.6, 0.75 * size)                 # half its height
            self.show = rng.uniform(0.42, 0.62) * size        # how far it stands out of the dough
            self.waist = (1 - ((self.deep - self.show) / self.deep) ** 2.5) ** 0.31

    def outline(self, angle):
        """Distance from its middle to its edge, at its widest."""
        part = TAU / self.sides
        f = np.mod(angle - self.turn, part) - part / 2
        r = 1.0 if self.drop else 0.5 * math.cos(part / 2) / np.cos(f) + 0.5
        for k in range(4):
            r = r + self.wobble[k] * np.cos((k + 2) * angle + self.phase[k])
        return self.size * r

    def place(self, at, normal, level):
        self.at, self.normal, self.level = at, normal, level
        a, b = _frames(normal[None])
        self.a, self.b = a[0], b[0]

    def mesh(self, rows=80, columns=200):
        """Points in millimetres."""
        t = np.linspace(0.03, math.pi - 0.03, rows)[:, None]
        angle = np.linspace(0, TAU, columns, endpoint=False)[None]
        if self.drop:
            line = self.line[np.linspace(1, 398, rows).astype(int)]
            wide, tall = self.outline(angle) * line[:, :1], np.broadcast_to(line[:, 1:] * self.size, (rows, columns))
            curl = 0.16 * self.size * np.clip(tall / self.size, 0, 1) ** 2
            p = np.stack([wide * np.cos(angle) + curl * math.cos(self.lean), wide * np.sin(angle) + curl * math.sin(self.lean), tall], -1).reshape(-1, 3)
            p += (0.05 * self.size * fbm(p / (0.8 * self.size), 2, self.seed))[:, None] * p / np.maximum(np.linalg.norm(p, axis=1, keepdims=True), 1e-6)
            c, d = math.cos(self.tilt), math.sin(self.tilt)   # it rarely lands quite upright
            x = p[:, 0] * math.cos(self.phase[0]) + p[:, 1] * math.sin(self.phase[0])
            y = -p[:, 0] * math.sin(self.phase[0]) + p[:, 1] * math.cos(self.phase[0])
            x, z = x * c + p[:, 2] * d, -x * d + p[:, 2] * c
            p = np.stack([x * math.cos(self.phase[0]) - y * math.sin(self.phase[0]), x * math.sin(self.phase[0]) + y * math.cos(self.phase[0]), z], 1)
            middle = self.at + self.normal * (self.level - self.sink * self.size)
        else:                                                 # a blocky lump cut by a few soft planes
            deep = self.deep
            wide = self.outline(angle) * np.sin(t) ** 0.62
            p = np.stack([wide * np.cos(angle), wide * np.sin(angle), np.broadcast_to(
                deep * np.sign(np.cos(t)) * np.abs(np.cos(t)) ** 0.8, wide.shape)], -1).reshape(-1, 3)
            rng = np.random.default_rng(self.seed)
            for _ in range(4):
                a = rng.random() * TAU
                cut = np.array([math.cos(a), math.sin(a), rng.uniform(1.2, 3.2)])
                cut /= np.linalg.norm(cut)
                over = p @ cut - deep * rng.uniform(0.84, 1.0)
                soft = 0.09 * deep                            # melted edges, not a clean cut
                p -= (np.logaddexp(0, over / soft) * soft * 0.8)[:, None] * cut
            away = p / np.maximum(np.linalg.norm(p, axis=1, keepdims=True), 1e-6)
            p += away * (0.035 * self.size * fbm(p / (0.9 * self.size), 2, self.seed))[:, None]
            middle = self.at + self.normal * (self.level + self.show - deep)
        world = middle + p[:, :1] * self.a + p[:, 1:2] * self.b + p[:, 2:] * self.normal
        ends = [np.arange(columns)[None], np.arange((rows - 1) * columns, rows * columns)[::-1][None]]
        return world, _grid(rows, columns, wrap=True), ends


def _press(chunk, p, height, bake, crack):
    """Sink one chunk into the dough: a hole under it, a crease and a raised lip around it."""
    d = p - chunk.at
    u, v, w = d @ chunk.a, d @ chunk.b, d @ chunk.normal
    near = np.flatnonzero((u * u + v * v < (2.2 * chunk.size + 6) ** 2) & (np.abs(w) < 6 + chunk.size))
    angle = np.arctan2(v[near], u[near])
    gap = np.hypot(u[near], v[near]) - chunk.outline(angle) * chunk.waist
    gap += 0.22 * fbm(p[near] / 1.1, 2, chunk.seed)
    reach = 0.3 * chunk.size
    close = np.exp(-(np.maximum(gap, 0) / (1.3 * reach)) ** 2)
    h = height[near] * (1 - 0.45 * close) + chunk.level * 0.45 * close
    h += chunk.lip * (1 + 0.6 * np.cos(angle - chunk.lean)) * np.where(gap < reach, _bump(gap, reach, 0.8 * reach), _bump(gap, reach, 1.5 * reach))
    h -= (0.9 * chunk.deep + 0.8) * (1 - _step(-0.3 * reach - 0.6, -0.2, gap))
    height[near] = h
    bake[near] += 0.25 * _bump(gap, 0.0, 0.35) + 0.12 * _bump(gap, reach, 0.8 * reach)
    crack[near] *= 1 - 0.5 * close


def _shells(rng, kinds=7, ring=14):
    """A few lumpy crumb shapes of radius 1."""
    t, a = np.linspace(0.05, math.pi - 0.05, ring)[:, None], np.linspace(0, TAU, 2 * ring, endpoint=False)[None]
    ball = np.stack([np.sin(t) * np.cos(a), np.sin(t) * np.sin(a), np.broadcast_to(np.cos(t), (ring, 2 * ring))], -1).reshape(-1, 3)
    faces = [_grid(ring, 2 * ring, wrap=True)]
    out = []
    for k in range(kinds):
        s = int(rng.integers(1, 9999))
        lump = 1 + 0.55 * fbm(ball * 0.9 + 5 * k, 2, s) + 0.3 * fbm(ball * 2.6, 3, s + 1)
        out.append(ball * lump[:, None] * rng.uniform(0.65, 1.1, 3))
    return out, faces


def _strew(name, shapes, faces, at, normal, size, material, rng, smooth=True, sink=0.35, **attributes):
    """Many small shapes on a surface as one mesh."""
    if len(at) == 0:
        return None
    count = len(shapes[0])
    turn = rng.normal(size=(len(at), 4))
    turn /= np.linalg.norm(turn, axis=1, keepdims=True)
    w, x, y, z = turn.T
    spin = np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y),
                     2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x),
                     2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], -1).reshape(-1, 3, 3)
    pick = np.stack([shapes[k] for k in rng.integers(0, len(shapes), len(at))])
    co = np.einsum("nij,nkj->nki", spin, pick) * size[:, None, None] + (at + normal * (size * (1 - sink))[:, None])[:, None]
    step = (np.arange(len(at)) * count)[:, None, None]
    values = {k: np.repeat(v, count) for k, v in attributes.items()}
    spot = (pick * size[:, None, None] / size.mean() * 0.3).reshape(-1, 3) + np.repeat(rng.uniform(0, 90, (len(at), 3)), count, 0)
    return _mesh(name, co.reshape(-1, 3), [(f[None] + step).reshape(-1, f.shape[1]) for f in faces], material, smooth, spot=spot, **values)


def cookie(seed=1, radius=0.045, chips=26, size=1.0, detail=1200, crumbs=700, grains=120, materials=None):
    """A chocolate chip cookie, good enough for a macro shot of its rim.

    chips: how many, or a list of (x, y, size) in parts of the radius. size: how large the cookie feels; 2 halves its cracks,
    crumbs and chips (use four times as many), so it seems twice as big in the same place. detail: points along one side
    of its grid; 1200 for tests, 2400 for large pictures.
    """
    rng = np.random.default_rng(seed)
    skin, piece = materials or (_once("dough", dough), _once("chocolate", chocolate))
    R = 45.0 * size                                           # everything below is in millimetres of dough
    side = np.linspace(-1, 1, detail)
    a, b = np.meshgrid(side, side, indexing="ij")
    a, b = a.ravel(), b.ravel()
    wide = np.abs(a) > np.abs(b)                              # square grid to disc, without a pole
    r = np.where(wide, a, b)
    with np.errstate(divide="ignore", invalid="ignore"):
        angle = np.where(wide, math.pi / 4 * b / a, math.pi / 2 - math.pi / 4 * a / b)
    angle = np.nan_to_num(angle)
    x, y = np.sign(r) * np.cos(angle), np.sign(r) * np.sin(angle)

    # Cross section from the middle of the top, over the rim, to the underside
    t = np.linspace(0, 1, 1500)
    foot, dome = 4.6 * size ** 0.6, 9.0 * size ** 0.8
    top_r, top_z = R * np.sin(t * math.pi / 2), foot + dome * np.cos(t * math.pi / 2) ** 0.92
    low = np.linspace(0, math.pi / 2, 300)[1:]
    line_r = np.concatenate([top_r, R - foot + foot * np.cos(low), np.linspace(R - foot, R * 0.7, 200)[1:]])
    line_z = np.concatenate([top_z, foot - foot * np.sin(low), np.zeros(199)])
    length = np.concatenate([[0], np.cumsum(np.hypot(np.diff(line_r), np.diff(line_z)))])
    want = np.abs(r) ** 0.86 * length[-1]                     # denser towards the rim
    pr, pz = np.interp(want, length, line_r), np.interp(want, length, line_z)
    dr, dz = np.gradient(line_r, length), np.gradient(line_z, length)
    nr, nz = -np.interp(want, length, dz), np.interp(want, length, dr)
    long = np.hypot(nr, nz)
    normal = np.stack([x * nr / long, y * nr / long, nz / long], 1).astype(np.float32)
    ring = np.stack([x * 1.6, y * 1.6, np.full(len(x), seed * 3.7)], 1)
    wobble = 1 + (0.024 * noise(ring, seed) + 0.011 * noise(ring * 3.1, seed + 1)) / size ** 0.5
    p = np.stack([x * pr * wobble, y * pr * wobble, pz], 1).astype(np.float32)
    rim = np.where(pz > foot, pr / R, 1.0 + 0.1 * (foot - pz) / foot)

    height, bake, crack = _crust(p, rim, seed)
    chunks = []
    places = _spots(rng, chips, R * 0.9, 1.9, 5.2) if isinstance(chips, int) else [(q[0] * R, q[1] * R, q[2] * R) for q in chips]
    for cx, cy, reach in places:
        spot = int(np.argmin((p[:, 0] - cx) ** 2 + (p[:, 1] - cy) ** 2 + np.where(normal[:, 2] > 0.2, 0, 1e6)))
        chunk = _Chunk(rng, reach)
        chunk.place(p[spot].astype(np.float64), normal[spot].astype(np.float64), float(np.clip(height[spot], -0.6, 1.2)) * 0.7 + 0.2)
        _press(chunk, p, height, bake, crack)
        chunks.append(chunk)
    co = p + normal * height[:, None]
    border = np.concatenate([np.arange(detail), np.arange(2 * detail - 1, detail * detail, detail),
                             np.arange(detail * detail - 2, detail * (detail - 1) - 1, -1),
                             np.arange(detail * (detail - 2), 0, -detail)])
    k = radius / R
    body = _mesh("cookie", co * k, [_grid(detail, detail), border[::-1][None]], skin, bake=np.clip(bake, 0, 1), crack=crack, spot=co)

    parts = [chunk.mesh() for chunk in chunks]
    count = len(parts[0][0])
    where = np.concatenate([q[0] for q in parts])
    _parent(_mesh("chips", where * k, [np.concatenate([q[1] + i * count for i, q in enumerate(parts)]),
                                       np.concatenate([e + i * count for i, q in enumerate(parts) for e in q[2]])], piece,
                  bake=np.full(len(where), 0.8), spot=where), body)

    up = np.flatnonzero((normal[:, 2] > 0.2) & (height > -1.4))
    if crumbs:
        crumbs = int(crumbs * size ** 2)
        spot = rng.choice(up, crumbs)
        shapes, faces = _shells(rng)
        big = 0.05 + 0.42 * rng.random(crumbs) ** 5
        _parent(_strew("crumbs", shapes, faces, co[spot] * k, normal[spot], big * k, skin, rng,
                       bake=np.clip(bake[spot] + rng.uniform(-0.3, 0.3, crumbs), 0, 1), crack=rng.random(crumbs) * 0.3), body)
    if grains:
        spot = rng.choice(up, int(grains * size ** 2))
        shapes, faces = _shells(rng, ring=4)
        _parent(_strew("sugar", shapes, faces, co[spot] * k, normal[spot], rng.uniform(0.05, 0.15, len(spot)) * k,
                       _once("sugar", sugar), rng, smooth=False, sink=0.5), body)
    return body


def crumb(seed=1, radius=0.003, detail=260):
    """One broken piece of cookie for the foreground: crust on top, torn crumb where it broke."""
    t = np.linspace(0.02, math.pi - 0.02, detail)[:, None]
    a = np.linspace(0, TAU, 2 * detail, endpoint=False)[None]
    ball = np.stack([np.sin(t) * np.cos(a), np.sin(t) * np.sin(a), np.broadcast_to(np.cos(t), (detail, 2 * detail))], -1).reshape(-1, 3)
    shape = 1 + 0.5 * fbm(ball * 0.8 + 9 * seed, 2, seed) + 0.22 * fbm(ball * 2.1, 3, seed + 1)
    p = (ball * shape[:, None] * [4.2, 3.4, 2.3]).astype(np.float32)          # millimetres, a crumb of about 8 mm
    top = _step(-0.1, 0.5, ball[:, 2] + 0.3 * noise(ball * 2, seed + 2))
    height, bake, crack = _crust(p + 40 * seed, np.full(len(p), 0.5), seed + 3)
    torn = 0.75 * fbm(p / 1.3, 3, seed + 4) - 0.5 * (1 - _step(0.1, 0.5, cells(p / 1.1, seed + 5)[0]))
    co = p + ball * (top * 0.6 * height + (1 - top) * torn)[:, None]
    ends = [np.arange(2 * detail)[None], np.arange((detail - 1) * 2 * detail, 2 * detail * detail)[::-1][None]]
    return _mesh("crumb", co * radius / 4, [_grid(detail, 2 * detail, wrap=True)] + ends, _once("dough", dough),
                 bake=np.clip(bake * top + 0.18 * (1 - top), 0, 1), crack=np.maximum(crack * top, 0.75 * (1 - top)), spot=co)


# ---------------------------------------------------------------------------------------------- liquid glass

def glass(name="glass", tint="#DCE9FF", rough=0.0, dispersion=0.35):
    """Clear glass, tinted only where it is thick. The vertex attribute lit adds a thin bright line, used on rims."""
    def make(name):
        material, n, shader = _material(name, Roughness=rough, IOR=1.47, Transmission_Weight=1.0,
                                        Transmission_Dispersion_Scale=dispersion, Transmission_Dispersion_Abbe_Number=30.0,
                                        Emission_Color=rgb("#F3F7FF"))
        shader.inputs["Base Color"].default_value = tuple(0.75 + 0.25 * v for v in rgb(tint)[:3]) + (1.0,)
        n.put(shader.inputs["Emission Strength"], n.attribute("lit"))
        # Light passes to what is behind instead of a black shadow, a little darker at the rim
        path, edge = n("ShaderNodeLightPath"), n("ShaderNodeLayerWeight", {"Blend": 0.35})
        clear = n("ShaderNodeBsdfTransparent", {"Color": n.mix(edge.outputs["Facing"], (0.94, 0.96, 1.0, 1), (0.3, 0.33, 0.4, 1))})
        both = n("ShaderNodeMixShader", {0: path.outputs["Is Shadow Ray"], 1: shader, 2: clear})
        out = next(k for k in material.node_tree.nodes if k.type == "OUTPUT_MATERIAL")
        n.put(out.inputs["Surface"], both)
        material["glass"] = True
        return material
    return _once(name, make)


def picture(path):
    """A screen that shows an image in its own exact colours (see render); its alpha stays see-through."""
    material = bpy.data.materials.new("picture " + os.path.basename(path))
    n = Nodes(material.node_tree, clear=True)
    image = bpy.data.images.load(path, check_existing=True)
    image.colorspace_settings.name = "Non-Color"
    image.alpha_mode = "CHANNEL_PACKED"
    texture = n("ShaderNodeTexImage", image=image, extension="CLIP", interpolation="Cubic")
    light = n("ShaderNodeEmission", {"Color": n.mix(n("ShaderNodeValue", name="cover"), texture.outputs["Color"], (1, 1, 1, 1))})
    n("ShaderNodeOutputMaterial", {"Surface": n("ShaderNodeMixShader", {
        0: texture.outputs["Alpha"], 1: n("ShaderNodeBsdfTransparent"), 2: light})})
    return material


def _round_rect(width, height, radius, steps=30, power=2.5):
    """Outline and outward normals of a rectangle whose corners swing in softly, like a squircle."""
    t = np.linspace(0, math.pi / 2, steps)
    c, s = np.cos(t).clip(0), np.sin(t).clip(0)
    corner = np.stack([c ** (2 / power), s ** (2 / power)], 1)
    lean = np.stack([c ** (2 - 2 / power), s ** (2 - 2 / power)], 1)
    lean /= np.linalg.norm(lean, axis=1, keepdims=True)
    points, normals = [], []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        turn = np.array([[0, -1], [1, 0]]) if k % 2 else np.eye(2)
        flip = 1 if k < 2 else -1
        middle = np.array([sx * (width / 2 - radius), sy * (height / 2 - radius)])
        points.append(middle + flip * radius * corner @ turn.T)
        normals.append(flip * lean @ turn.T)
    return np.concatenate(points), np.concatenate(normals)


def _round_polygon(corners, radius, steps=16):
    """Outline and outward normals of a counterclockwise polygon with every corner rounded by an arc."""
    corners = [np.array(c, float) for c in corners]
    points, normals = [], []
    for k, at in enumerate(corners):
        back, on = corners[k - 1] - at, corners[(k + 1) % len(corners)] - at
        back, on = back / np.linalg.norm(back), on / np.linalg.norm(on)
        half = math.acos(np.clip(back @ on, -1, 1)) / 2
        middle = at + (back + on) / np.linalg.norm(back + on) * radius / math.sin(half)
        convex = back[0] * on[1] - back[1] * on[0] < 0
        first, last = at + back * radius / math.tan(half) - middle, at + on * radius / math.tan(half) - middle
        start, sweep = math.atan2(first[1], first[0]), math.atan2(last[1], last[0]) - math.atan2(first[1], first[0])
        sweep = (sweep + math.pi) % TAU - math.pi
        a = start + sweep * np.linspace(0, 1, steps)
        ray = np.stack([np.cos(a), np.sin(a)], 1)
        points.append(middle + radius * ray)
        normals.append(ray if convex else -ray)
    return np.concatenate(points), np.concatenate(normals)


def _even(outline, normals, step):
    """The same outline with extra points on its long straight parts."""
    after, turned = np.roll(outline, -1, 0), np.roll(normals, -1, 0)
    points, lean = [], []
    for a, b, m, n in zip(outline, after, normals, turned):
        t = np.linspace(0, 1, max(1, math.ceil(np.linalg.norm(b - a) / step)), endpoint=False)[:, None]
        points.append(a + (b - a) * t)
        lean.append(m + (n - m) * t)
    lean = np.concatenate(lean)
    return np.concatenate(points), lean / np.linalg.norm(lean, axis=1, keepdims=True)


def _fill(outline, step):
    """Well-shaped triangles over the inside of an outline: points and faces. Slivers would show as hairlines in glass."""
    low, high = outline.min(0), outline.max(0)
    x, y = np.meshgrid(np.arange(low[0] + step / 2, high[0], step), np.arange(low[1] + step / 2, high[1], step))
    p = np.stack([x.ravel(), y.ravel()], 1)
    a, b = outline, np.roll(outline, -1, 0)
    crossing = (a[None, :, 1] > p[:, None, 1]) != (b[None, :, 1] > p[:, None, 1])
    with np.errstate(divide="ignore", invalid="ignore"):
        at = a[None, :, 0] + (p[:, None, 1] - a[None, :, 1]) / (b - a)[None, :, 1] * (b - a)[None, :, 0]
    inside = (crossing & (p[:, None, 0] < at)).sum(1) % 2 == 1
    clear = np.linalg.norm(p[:, None] - outline[None], axis=2).min(1) > 0.6 * step
    points = np.concatenate([outline, p[inside & clear]])
    border = [(k, (k + 1) % len(outline)) for k in range(len(outline))]
    co, _, faces, *_ = geometry.delaunay_2d_cdt([Vector(q) for q in points], border, [], 1, step * 1e-4)
    faces = np.array([tuple(f) for f in faces])
    co = np.array([tuple(q) for q in co])
    u, v = co[faces[:, 1]] - co[faces[:, 0]], co[faces[:, 2]] - co[faces[:, 0]]
    back = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0] < 0
    faces[back] = faces[back][:, ::-1]
    return co, faces


def _plate(name, outline, normals, depth, edge, material, lit=0.0, steps=24):
    """Glass body over an outline: flat faces, and a rim that rounds over from front to back. edge: how far in it starts."""
    outline, normals = _even(outline, normals, depth * 0.6)
    t = np.linspace(0, math.pi, 2 * steps + 1)
    count = len(outline)
    flat = outline[None] - normals[None] * (edge * (1 - np.sin(t)))[:, None, None]
    z = np.broadcast_to((depth / 2 * np.cos(t))[:, None, None], flat.shape[:2] + (1,))
    co = np.concatenate([flat, z], -1).reshape(-1, 3)
    n = np.concatenate([np.broadcast_to(normals[None] * np.sin(t)[:, None, None] / edge, flat.shape),
                        np.broadcast_to((np.cos(t) / (depth / 2))[:, None, None], flat.shape[:2] + (1,))], -1).reshape(-1, 3)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    line = _bump(np.repeat(t, count), 0.95, 0.16) * (0.25 + 0.75 * np.abs(n[:, 0] * -0.45 + n[:, 1] * 0.89) ** 2)
    lid, tri = _fill(flat[0], depth * 0.6)
    up = np.zeros((len(lid), 3)) + [0, 0, 1]
    front = np.concatenate([lid, np.full((len(lid), 1), depth / 2)], 1)
    back = front * [1, 1, -1]
    return _mesh(name, np.concatenate([co, front, back]),
                 [_grid(2 * steps + 1, count, wrap=True), np.concatenate([tri + len(co), tri[:, ::-1] + len(co) + len(lid)])],
                 material, normals=np.concatenate([n, up, -up]), lit=np.concatenate([lit * line, np.zeros(2 * len(lid))]))


def slab(width, height, depth, picture=None, radius=None, edge=None, material=None, smoke=None, milk=None, frost=None, shine=1.0):
    """A liquid glass panel with a lit rim. picture: a PNG with alpha that sits just under the front surface.

    Without a picture the glass is clear all through, unless smoke is given.
    smoke (top, bottom), milk, frost: how much the glass darkens, whitens and blurs what is behind the picture, so that its
    lettering stays readable: smoky glass at night, white glass on a light page. The rim stays perfectly clear.
    shine: strength of the soft light cards around it, which only this slab sees.
    """
    night = bpy.context.scene.get("theme", "dark") == "dark"
    tinted = smoke is not None
    smoke = smoke or ((0.3, 0.78) if night else (0.15, 0.15))
    milk = (0.0 if night else 0.45) if milk is None else milk
    frost = (0.42 if night else 0.2) if frost is None else frost
    edge = edge or min(0.75 * depth, 0.12 * min(width, height))
    radius = max(radius or 0.13 * min(width, height), edge * 1.35)
    power = 2.0 if 2 * radius > 0.98 * max(width, height) else 2.5                             # a dot is a true circle
    outline, normals = _round_rect(width, height, radius, power=power)
    body = _plate("slab", outline, normals, depth, edge, material or glass())
    if picture or tinted:
        inset = 0.55 * edge
        if picture:
            _parent(_screen(picture, width - 2 * inset, height - 2 * inset, depth * 0.44), body)
        outline, normals = _round_rect(width - 2 * inset, height - 2 * inset, radius - inset, power=power)
        co, tri = _fill(_even(outline, normals, depth)[0], depth)
        sheet = _mesh("smoke", np.concatenate([co, np.full((len(co), 1), depth * 0.4)], 1), [tri], smoky(smoke, frost, milk),
                      low=0.5 - co[:, 1] / height)
        sheet["smoke"] = True
        _parent(sheet, body)
    if shine:
        w, h = width, height
        cool, warm = "#EEF4FF", "#FFD79A"
        front = [((-0.15, 0.95, 0.5), (1.7 * w, 0.09 * h), 80, cool), ((-1.5, 0.12, 0.5), (0.1 * h, 1.5 * h), 42, cool),
                 ((1.7, -0.1, 0.5), (0.1 * h, 1.4 * h), 26, cool), ((0.1, -1.0, 0.5), (1.6 * w, 0.09 * h), 34, warm)]
        back = [((-2.2, 0.0, -0.7), (0.3 * h, 1.9 * h), 13, warm), ((2.2, 0.0, -0.7), (0.3 * h, 1.9 * h), 8, cool),
                ((0.0, 1.25, -0.6), (2.4 * w, 0.22 * h), 8, cool)]
        if not night:                                         # on a white page an edge is drawn by cool shade, not by light
            back = [((-1.5, 0.05, -0.55), (0.5 * h, 2.0 * h), 1.6, "#B7D0FF"), ((1.5, 0.05, -0.55), (0.5 * h, 2.0 * h), 1.2, "#B7D0FF"),
                    ((0.0, 0.95, -0.5), (2.4 * w, 0.4 * h), 1.6, "#B7D0FF"), ((0.0, -1.0, -0.5), (2.4 * w, 0.4 * h), 0.9, "#E2C39B"),
                    ((-2.6, 0.0, -0.2), (0.3 * h, 2.4 * h), 0.12, "#5C8FEE"), ((2.6, 0.0, -0.2), (0.3 * h, 2.4 * h), 0.12, "#5C8FEE"),
                    ((0.0, 1.5, -0.15), (2.6 * w, 0.3 * h), 0.12, "#5C8FEE"), ((0.0, -1.5, -0.15), (2.6 * w, 0.3 * h), 0.12, "#5C8FEE")]
        for at, size, power, tone in front + back:
            _parent(card((at[0] * w, at[1] * h, at[2] * h), (0, 0, 0), size, power * shine, tone, only=body), body)
    return body


def card(at, look, size, power, colour="#FFFFFF", only=None):
    """A soft card of light that only reflections and glass can see, fading at its edges. power 0 makes a black card."""
    ob = _mesh("card", np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]]) * [size[0] / 2, size[1] / 2, 0], [np.array([[0, 1, 2, 3]])])
    ob.data.uv_layers.new(name="UVMap").uv.foreach_set("vector", np.array([-1, -1, 1, -1, 1, 1, -1, 1], np.float32))
    material = bpy.data.materials.new("card")
    n = Nodes(material.node_tree, clear=True)
    uv = n("ShaderNodeSeparateXYZ", {0: n("ShaderNodeTexCoord").outputs["UV"]})
    fade = 1.0
    for axis in ("X", "Y"):
        room = n.math("SUBTRACT", 1.0, n.math("POWER", n.math("ABSOLUTE", uv.outputs[axis]), 2.0), clamp=True)
        fade = n.math("MULTIPLY", fade, n.math("MULTIPLY", room, room))
    light = n("ShaderNodeEmission", {"Color": rgb(colour), "Strength": power}, name="light")
    n("ShaderNodeOutputMaterial", {"Surface": n("ShaderNodeMixShader", {0: fade, 1: n("ShaderNodeBsdfTransparent"), 2: light})})
    material.cycles.emission_sampling = "NONE"
    ob.data.materials.append(material)
    ob.location = at
    ob.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = ob.visible_diffuse = ob.visible_shadow = False
    ob["card"] = True
    if only and power:
        group = bpy.data.collections.new("only this glass")
        group.objects.link(only)
        ob.light_linking.receiver_collection = group
    return ob


def smoky(amount, frost=0.0, milk=0.0):
    """A dark or white layer inside the glass, amount at the top and at the bottom. frost softens what is behind it."""
    top, bottom = amount
    night = bpy.context.scene.get("theme", "dark") == "dark"

    def make(name):
        material = bpy.data.materials.new(name)
        n = Nodes(material.node_tree, clear=True)
        left = n("ShaderNodeMapRange", {"Value": n.attribute("low"), "From Min": 0.4, "From Max": 0.68, "To Min": 1 - top, "To Max": 1 - bottom},
                 interpolation_type="SMOOTHSTEP")
        cast = (0.94, 0.97, 1.0) if night else (1.0, 0.95, 0.86)      # a little cool at night, a little warm by day
        tint = n("ShaderNodeCombineColor", {k: n.math("MULTIPLY", left, c) for k, c in enumerate(cast)})
        # An index just above 1 bends nothing by itself, but its rough surface scatters by a degree or two
        layer = n("ShaderNodeBsdfRefraction", {"Color": tint, "Roughness": frost, "IOR": 1.06}) if frost else n("ShaderNodeBsdfTransparent", {"Color": tint})
        if milk:
            layer = n("ShaderNodeAddShader", {0: layer, 1: n("ShaderNodeEmission", {"Color": (0.9, 0.95, 1.0, 1) if night else (1.0, 0.86, 0.68, 1), "Strength": milk})})
        n("ShaderNodeOutputMaterial", {"Surface": layer})
        return material
    return _once(f"smoke {top:.2f} {bottom:.2f} {frost:.2f} {milk:.2f}", make)


def _screen(path, width, height, z):
    """The picture as a flat sheet, as large as fits, in its own proportions."""
    material = picture(path)
    image = next(n.image for n in material.node_tree.nodes if n.type == "TEX_IMAGE")
    fit = min(width / image.size[0], height / image.size[1])
    w, h = image.size[0] * fit / 2, image.size[1] * fit / 2
    sheet = _mesh("screen", np.array([[-w, -h, z], [w, -h, z], [w, h, z], [-w, h, z]]), [np.array([[0, 1, 2, 3]])], material)
    sheet.data.uv_layers.new(name="UVMap").uv.foreach_set("vector", np.array([0, 0, 1, 0, 1, 1, 0, 1], np.float32))
    sheet["graphic"] = True
    return sheet


def pointer(length=0.05, depth=None, material=None, lit=0.35):
    """The classic arrow in thick glass, its tip on the origin, pointing up and to the left."""
    arrow = [(0, 0), (0, -0.86), (0.2, -0.675), (0.335, -0.985), (0.475, -0.925), (0.342, -0.622), (0.615, -0.6)]
    outline, normals = _round_polygon([(x * length, y * length) for x, y in arrow], 0.05 * length)
    outline -= outline[np.argmax(outline @ np.array([-0.38, 0.92]))]
    return _plate("pointer", outline, normals, depth or 0.16 * length, 0.048 * length, material or glass(), lit)


# ---------------------------------------------------------------------------------------------- type

def typeface(weight=750, optical=32):
    """Adwaita Sans at one weight as a fixed font (Blender can't pick a weight). Made once, kept in the temp folder."""
    path = os.path.join(tempfile.gettempdir(), f"AdwaitaSans-{weight}-{optical}-{os.getuid()}.ttf")
    if not os.path.exists(path):
        subprocess.run(["uv", "run", "--no-project", "--with", "fonttools", "fonttools", "varLib.instancer", FONT_SOURCE,
                        f"wght={weight}", f"opsz={optical}", "-o", path], check=True, capture_output=True)
    return bpy.data.fonts.load(path, check_existing=True)


def ink(code="#FFFFFF"):
    """Type colour that arrives on the page exactly as written (see render)."""
    def make(name):
        material = bpy.data.materials.new(name)
        c = [int(code.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        n = Nodes(material.node_tree, clear=True)
        colour = n.mix(n("ShaderNodeValue", name="cover"), (*c, 1.0), (1, 1, 1, 1))
        n("ShaderNodeOutputMaterial", {"Surface": n("ShaderNodeEmission", {"Color": colour})})
        return material
    return _once("ink " + code, make)


def letters(text, size, material=None, depth=0.0, align="LEFT", tracking=-0.04, weight=750):
    """Type with its baseline on the origin. size: the em, in metres. material: a #RRGGBB or a material of your own.

    Large and heavy by default; for a small quiet line use weight=450 and tracking=-0.01.
    """
    curve = bpy.data.curves.new("letters", "FONT")
    curve.body, curve.font, curve.align_x = text, typeface(weight, 32 if weight > 600 else 20), align
    curve.size = size / 0.6843                                # Blender fits the font's full height, not its em, into size
    curve.space_character = 1 + 1.684 * tracking
    curve.extrude, curve.resolution_u = depth / 2, 24
    flat = material is None or isinstance(material, str)
    curve.materials.append(ink(material or "#FFFFFF") if flat else material)
    ob = bpy.data.objects.new("letters", curve)
    ob["graphic"] = flat
    bpy.context.collection.objects.link(ob)
    return ob


# ---------------------------------------------------------------------------------------------- camera, light, render

def clean():
    """An empty scene."""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def camera(at, look, lens=50, width=2560, height=1280, fstop=None, focus=None):
    """Camera at a point, looking at another. Sets the picture size, too. fstop and focus (metres) switch on the blur."""
    data = bpy.data.cameras.new("camera")
    data.lens, data.sensor_width, data.sensor_fit = lens, 36, "HORIZONTAL"
    data.clip_start, data.clip_end = 0.001, 100
    ob = bpy.data.objects.new("camera", data)
    bpy.context.collection.objects.link(ob)
    ob.location = at
    ob.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    if fstop:
        data.dof.use_dof, data.dof.aperture_fstop = True, fstop
        data.dof.focus_distance = focus or (Vector(look) - Vector(at)).length
    scene = bpy.context.scene
    scene.camera = ob
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = width, height, 100
    bpy.context.view_layer.update()
    return ob


def span(cam, distance):
    """Width of the view at this distance from the camera."""
    return distance * cam.data.sensor_width / cam.data.lens


def face(ob, cam, x, y, distance, turn=(0, 0, 0)):
    """Put something in front of the camera, facing it. x, y: 0 to 1 from the left and top. turn: degrees around X, Y, Z."""
    scene = bpy.context.scene
    w = span(cam, distance)
    h = w * scene.render.resolution_y / scene.render.resolution_x
    ob.matrix_world = (cam.matrix_world @ Matrix.Translation(((x - 0.5 + cam.data.shift_x) * w, (0.5 - y) * h + cam.data.shift_y * w, -distance))
                       @ Matrix.Rotation(math.radians(turn[1]), 4, "Y") @ Matrix.Rotation(math.radians(turn[0]), 4, "X")
                       @ Matrix.Rotation(math.radians(turn[2]), 4, "Z"))
    return ob


def ground(ob, cam, x, y):
    """The point of an object (and its normal and distance from the camera) that the camera sees at x, y of the picture."""
    scene = bpy.context.scene
    h = scene.render.resolution_y / scene.render.resolution_x
    zoom = cam.data.lens / cam.data.sensor_width
    ray = Vector((x - 0.5 + cam.data.shift_x, (0.5 - y) * h + cam.data.shift_y, -zoom))
    move = ob.matrix_world.inverted() @ cam.matrix_world
    hit, at, normal, _ = ob.ray_cast(move.translation, move.to_3x3() @ ray)
    if not hit:
        raise ValueError(f"nothing at {x}, {y}")
    at = ob.matrix_world @ at
    return at, (ob.matrix_world.to_3x3() @ normal).normalized(), -(cam.matrix_world.inverted() @ at).z


def lamp(name, at, look, size, power, colour="#FFFFFF", only=None, spread=180):
    """Area light. size: metres or (width, height). only: "glass" keeps it out of everything but reflections, an object
    makes it light that object alone."""
    data = bpy.data.lights.new(name, "AREA")
    data.shape = "RECTANGLE"
    data.size, data.size_y = size if isinstance(size, tuple) else (size, size)
    data.energy, data.color, data.spread = power, rgb(colour)[:3], math.radians(spread)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    ob.location = at
    ob.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
    ob.visible_camera = False
    if only == "glass":
        ob.visible_diffuse = False
    elif only:
        group = bpy.data.collections.new("only " + name)
        group.objects.link(only)
        ob.light_linking.receiver_collection = group
    return ob


def caustic(a, b, power, colour="#FFDFAE", bend=0.5, lift=0.05):
    """The bright curved line that the rim of a glass slab gathers on the ground, with a breath of colour at its edge.

    Real caustics take minutes per picture; this lamp projects the same shape: sharp on the outside, soft towards the slab.
    a, b: where the line starts and ends (left and right). bend: how far it bows towards the viewer.
    """
    data = bpy.data.lights.new("caustic", "SPOT")
    a, b = Vector(a), Vector(b)
    look, reach, far = (a + b) / 2, (b - a).length / 2, lift
    data.energy, data.color, data.shadow_soft_size = power, rgb(colour)[:3], 0.0003
    data.spot_size, data.spot_blend = 2.2 * math.atan(1.3 * reach / far), 0.4
    n = Nodes(data.node_tree, clear=True)
    way = n("ShaderNodeSeparateXYZ", {0: n("ShaderNodeTexCoord").outputs["Normal"]})
    depth = n.math("ABSOLUTE", way.outputs["Z"])
    u, v = (n.math("MULTIPLY", n.math("DIVIDE", way.outputs[k], depth), far / reach) for k in ("X", "Y"))
    wave = n.math("MULTIPLY", n.math("SINE", n.math("MULTIPLY_ADD", u, 5.0, 1.0)), 0.05)
    line = n.math("SUBTRACT", n.math("ADD", v, wave), n.math("MULTIPLY", n.math("MULTIPLY", u, u), bend))
    ends = n.math("SUBTRACT", 1.0, n.math("MULTIPLY", u, u), clamp=True)
    ends = n.math("MULTIPLY", ends, ends)
    parts = []
    for shift in (0.0, 0.022, 0.05):                          # red, green and blue meet at slightly different places
        e = n.math("MAXIMUM", n.math("SUBTRACT", line, shift), 0.0)
        soft = n.math("MULTIPLY", n.math("INVERSE_SQRT", n.math("ADD", e, 0.03)), n.math("EXPONENT", n.math("MULTIPLY", e, -5.0)))
        parts.append(n.math("MULTIPLY", n.math("MULTIPLY", soft, ends), n.math("GREATER_THAN", e, 0.0)))
    n("ShaderNodeOutputLight", {"Surface": n("ShaderNodeEmission", {"Color": n("ShaderNodeCombineColor", dict(enumerate(parts))), "Strength": 1.0})})
    ob = bpy.data.objects.new("caustic", data)
    bpy.context.collection.objects.link(ob)
    x = (b - a).normalized()
    z = (Vector((0, -0.25, 1)) - x * Vector((0, -0.25, 1)).dot(x)).normalized()
    ob.matrix_world = Matrix.LocRotScale(look + z * lift, Matrix((x, z.cross(x), z)).transposed(), None)
    ob.visible_glossy = ob.visible_transmission = False
    return ob


def flag(at, size):
    """A photographer's flag: a sheet nobody sees that only throws a shadow. size: along X and Y."""
    ob = _mesh("flag", np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]]) * [size[0] / 2, size[1] / 2, 0], [np.array([[0, 1, 2, 3]])])
    ob.location = at
    ob.visible_camera = ob.visible_diffuse = ob.visible_glossy = ob.visible_transmission = False
    ob["card"] = True
    return ob


def world(theme, ambient, power, shine=1.0):
    """Nothing for the eye and through glass, so that the page shows; a plain soft sky (bottom, top) for everything else.

    shine: brightness of that sky in reflections only.
    """
    sky = bpy.data.worlds.new("page " + theme)
    n = Nodes(sky.node_tree, clear=True)
    path = n("ShaderNodeLightPath")
    seen = n.math("MAXIMUM", path.outputs["Is Camera Ray"], path.outputs["Is Transmission Ray"])
    page = n("ShaderNodeBackground", {"Color": rgb("#000000") if theme == "dark" else (10.6, 11.2, 14.0, 1)})
    up = n("ShaderNodeSeparateXYZ", {0: n("ShaderNodeTexCoord").outputs["Generated"]}).outputs["Z"]
    air = n("ShaderNodeBackground", {"Color": n.ramp(n.math("MULTIPLY_ADD", up, 0.5, 0.5), [(0.35, rgb(ambient[0])), (0.75, rgb(ambient[1]))]),
                                     "Strength": n.math("MULTIPLY_ADD", path.outputs["Is Glossy Ray"], power * (shine - 1), power)})
    n("ShaderNodeOutputWorld", {"Surface": n("ShaderNodeMixShader", {0: seen, 1: air, 2: page})})
    bpy.context.scene.world = sky
    bpy.context.scene["theme"] = theme
    return sky


def airglow(cam, bodies, sun=0.62, distance=0.3, strength=1.0):
    """The thin bright line of a sunrise, drawn along the real outline of the bodies as this camera sees them.

    sun: where the light breaks over the edge, 0 to 1 from the left. Made of light only: it brightens, it never covers.
    """
    scene = bpy.context.scene
    ratio = scene.render.resolution_y / scene.render.resolution_x
    zoom = cam.data.lens / cam.data.sensor_width
    view = np.array(cam.matrix_world.inverted())
    columns = np.linspace(-0.15, 1.15, 700)
    line = np.full(len(columns), -np.inf)
    for ob in bodies:
        co = np.empty(len(ob.data.vertices) * 3, np.float32)
        ob.data.vertices.foreach_get("co", co)
        move = view @ np.array(ob.matrix_world)
        at = co.reshape(-1, 3) @ move[:3, :3].T + move[:3, 3]
        x = 0.5 + at[:, 0] / -at[:, 2] * zoom
        np.maximum.at(line, np.clip(np.searchsorted(columns, x), 0, len(columns) - 1), at[:, 1] / -at[:, 2] * zoom)
    good = np.isfinite(line)
    line = np.interp(columns, columns[good], line[good])
    soft = np.exp(-(np.arange(-90, 91) / 34.0) ** 2)
    line = np.convolve(np.pad(line, 90, mode="edge"), soft / soft.sum(), "valid")
    above = np.concatenate([[-0.06, -0.02], np.linspace(0, 1, 90) ** 2.4 * 0.9])
    up, x = np.meshgrid(above * ratio, columns, indexing="ij")
    w = distance / zoom
    co = np.stack([(x - 0.5) * w, (line[None] + up) * w, np.full(x.shape, -distance)], -1).reshape(-1, 3)
    material = bpy.data.materials.new("airglow")
    n = Nodes(material.node_tree, clear=True)
    high, side = n.math("MAXIMUM", n.attribute("above"), 0.0), n.math("ABSOLUTE", n.attribute("along"))
    power = n("ShaderNodeValue", name="power")                # only the hot line can breathe: slow changes in the wide, soft
    power.outputs[0].default_value = strength                 # air above it would turn into blocks in an animated WebP

    def layer(amount, tall, wide, slope):
        """Strong at the edge and at the sun, fading upwards and to the sides."""
        fall = n.math("EXPONENT", n.math("MULTIPLY", high, -1 / tall))
        drop = n.math("EXPONENT", n.math("MULTIPLY", n.math("POWER", n.math("DIVIDE", side, wide), slope), -1.0))
        return n.math("MULTIPLY", n.math("MULTIPLY", fall, drop), n.math("MULTIPLY", power, amount) if tall < 0.01 else strength * amount)
    glow = n("ShaderNodeBsdfTransparent")
    if scene["theme"] == "dark":                              # light upon light: a hot line, then ever wider and redder air
        for colour, *shape in (("#FFF0CC", 30.0, 0.007, 0.035), ("#FFD58C", 5.0, 0.0045, 0.15), ("#FFB454", 1.6, 0.03, 0.085),
                               ("#E8842E", 0.34, 0.09, 0.13), ("#A8501E", 0.07, 0.26, 0.17)):
            glow = n("ShaderNodeAddShader", {0: glow, 1: n("ShaderNodeEmission", {"Color": rgb(colour), "Strength": layer(*shape, 1.5)})})
    else:                                                     # a breath of warm morning on the white page
        veil = n.math("ADD", layer(0.5, 0.05, 0.2, 1.7), layer(0.42, 0.22, 0.26, 1.7), clamp=True)
        eye = n("ShaderNodeLightPath").outputs["Is Camera Ray"]
        morning = n("ShaderNodeEmission", {"Color": n.mix(eye, (1.0, 1.02, 1.15, 1), (1.0, 0.62, 0.22, 1)), "Strength": 9.0})
        glow = n("ShaderNodeMixShader", {0: veil, 1: glow, 2: morning})
    n("ShaderNodeOutputMaterial", {"Surface": glow})
    sheet = _mesh("airglow", co, [_grid(len(above), len(columns))], material, above=np.maximum(up / ratio, 0).ravel(), along=(x - sun).ravel())
    sheet.matrix_world = cam.matrix_world
    sheet.visible_diffuse = sheet.visible_shadow = False
    return sheet


def swing(target, path, index, size, turns=1, phase=0.0, loop=96):
    """Let a value swing smoothly and come back after `loop` frames. With phase 0 it is at rest in frame 1."""
    value = target.path_resolve(path)
    value = value if index < 0 else value[index]
    curve = target.driver_add(path) if index < 0 else target.driver_add(path, index)
    curve.driver.expression = f"{value:.8g} + {size:.8g} * sin({TAU:.8g} * ({turns} * (frame - 1) / {loop} + {phase:.5f}))"
    return curve


def glint(panel, start=16, end=80, power=150.0):
    """One soft light that runs along the upper edge of a slab, once per loop, and is dark in between."""
    w, h, _ = panel.dimensions / panel.matrix_world.to_scale().x
    ob = card((0, 0.8 * h, 0.55 * h), (0, 0, 0), (0.55 * w, 0.44 * h), 1.0, "#FFFFFF", only=panel)
    _parent(ob, panel)
    along = f"smoothstep({start}, {end}, frame)"
    ob.driver_add("location", 0).driver.expression = f"{-1.5 * w:.6g} + {3.0 * w:.6g} * {along}"
    light = ob.data.materials[0].node_tree.nodes["light"].inputs["Strength"]
    light.driver_add("default_value").driver.expression = f"{power:.6g} * pow(sin({math.pi:.6g} * {along}), 2)"
    return ob


def dust(cam, sun=0.6, horizon=0.65, count=46, seed=2, loop=96, strength=1.0):
    """Dust that hangs in the backlight: bright near the sun, nearly nothing elsewhere. It drifts, and loops."""
    rng = np.random.default_rng(seed)
    material = bpy.data.materials.new("dust")
    n = Nodes(material.node_tree, clear=True)
    uv = n("ShaderNodeSeparateXYZ", {0: n("ShaderNodeTexCoord").outputs["UV"]})
    far = n.math("ADD", n.math("MULTIPLY", uv.outputs["X"], uv.outputs["X"]), n.math("MULTIPLY", uv.outputs["Y"], uv.outputs["Y"]))
    soft = n.math("POWER", n.math("SUBTRACT", 1.0, far, clamp=True), 2.0)
    light = n("ShaderNodeEmission", {"Color": rgb("#FFCF87"), "Strength": n.math("MULTIPLY", soft, n("ShaderNodeObjectInfo").outputs["Alpha"])})
    n("ShaderNodeOutputMaterial", {"Surface": n("ShaderNodeAddShader", {0: n("ShaderNodeBsdfTransparent"), 1: light})})
    material.cycles.emission_sampling = "NONE"
    base = _mesh("mote", np.array([[-1.0, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]]), [np.array([[0, 1, 2, 3]])], material)
    base.data.uv_layers.new(name="UVMap").uv.foreach_set("vector", np.array([-1, -1, 1, -1, 1, 1, -1, 1], np.float32))
    motes = []
    for k in range(count):
        x = float(np.clip(rng.normal(sun, 0.13), 0.05, 0.95))
        y = float(horizon - abs(rng.normal(0.02, 0.2)))
        distance = float(rng.uniform(0.07, 0.2))
        ob = base if k == 0 else bpy.data.objects.new("mote", base.data)
        if k:
            bpy.context.collection.objects.link(ob)
        near = math.exp(-((x - sun) / 0.13) ** 2 - ((y - horizon) / 0.2) ** 2)
        size = span(cam, distance) * float(rng.uniform(0.00035, 0.0011)) * (1.6 if distance < 0.1 else 1)
        face(ob, cam, x, y, distance)
        ob.scale = (size,) * 3
        bright = strength * (0.05 + 1.1 * near) * float(rng.uniform(0.25, 1.0))
        ob.color = (1, 1, 1, bright)
        for axis, reach in ((0, 0.012), (1, 0.006), (2, 0.009)):
            swing(ob, "location", axis, span(cam, distance) * reach * float(rng.uniform(0.4, 1.0)), 1, float(rng.random()), loop)
        swing(ob, "color", 3, bright * 0.5, int(rng.integers(1, 3)), float(rng.random()), loop)
        ob.visible_diffuse = ob.visible_shadow = ob.visible_glossy = False
        ob["card"] = True
        motes.append(ob)
    return motes


def planet(theme, width=2560, height=1280, horizon=0.66, sun=0.62, lens=77, seed=3, detail=2000, fstop=420, focus=0.1):
    """The set of the hero pictures: a colossal cookie, its horizon low in the frame, and the light. Returns the camera."""
    chunks = [(-0.42, -0.12, 0.105), (0.08, 0.0, 0.085), (0.45, -0.08, 0.095), (-0.15, 0.34, 0.075), (0.33, 0.36, 0.08),
              (-0.56, 0.3, 0.08), (0.63, 0.32, 0.07), (0.2, 0.68, 0.065), (-0.32, 0.65, 0.06), (-0.7, 0.0, 0.07),
              (0.75, 0.06, 0.06), (-0.13, -0.21, 0.05), (0.27, 0.14, 0.036), (-0.27, 0.13, 0.042), (0.5, 0.63, 0.05)]
    crust = cookie(seed, 0.045, chips=chunks, size=1.5, detail=detail)
    # The camera sits far back and low. The far edge of the dome, seen at this angle, is the horizon.
    rise, reach = math.radians(21), 0.16
    limb = Vector((0, 0.041, 0.0075))
    at = limb + Vector((0, -math.cos(rise), math.sin(rise))) * reach
    cam = camera(at, limb, lens, width, height, fstop, focus)
    cam["ground"] = crust.name
    cam.data.shift_y = (horizon - 0.5) * height / width      # moves the horizon without tilting the camera
    bpy.context.view_layer.update()
    way = (sun - 0.5) * span(cam, reach) / reach              # sideways per metre, seen from the camera
    if theme == "dark":
        world(theme, ("#1A1009", "#0B1220"), 0.02)
        lamp("sun", (at.x + way * 0.26, 0.1, 0.0235), (at.x + way * 0.17, 0.0, 0.009), (0.022, 0.007), 0.042, "#FFCF80", spread=95)
        fill = lamp("fill", (-0.03, -0.05, 0.042), (0.004, -0.008, 0.01), 0.025, 0.004, "#FFDDB0", spread=75)
        fill.visible_glossy = fill.visible_transmission = False                               # flat glass would mirror it
        lamp("gloss", (-0.05, 0.02, 0.09), (0.0, 0.012, 0.01), (0.09, 0.03), 0.01, "#FFC583", only="glass")
        top = lamp("top", (at.x + way * 0.2, 0.035, 0.08), (0.012, -0.008, 0.012), 0.02, 0.0038, "#FFD9A6", spread=80)
        top.visible_glossy = top.visible_transmission = False
        airglow(cam, [crust], sun)
    else:
        world(theme, ("#FFEDC4", "#FFF7E2"), 0.95, shine=0.25)
        lamp("sun", (at.x + way * 0.26 - 0.03, 0.12, 0.07), (at.x + way * 0.1, 0.0, 0.009), 0.022, 0.75, "#FFE9BE")
        lamp("gloss", (-0.05, 0.02, 0.09), (0.0, 0.012, 0.01), (0.09, 0.03), 0.045, "#FFE0B4", only="glass")
        airglow(cam, [crust], sun)
    return cam


def _device(scene):
    """OptiX when there is one, else whatever Cycles finds."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
        try:
            prefs.compute_device_type = kind
            prefs.get_devices()
        except TypeError:
            continue
        found = [d for d in prefs.devices if d.type == kind]
        if found:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return kind
    scene.cycles.device = "CPU"
    return "CPU"


def _pixels(path):
    image = bpy.data.images.load(path)
    image.colorspace_settings.name = "Non-Color"
    w, h = image.size
    px = np.empty(w * h * 4, np.float32)
    image.pixels.foreach_get(px)
    bpy.data.images.remove(image)
    return px.reshape(h, w, 4)


def _finish(light, colour, cover, target, page, melt, quality, grit=0.9):
    """Lay the picture on the page colour, melt its edges, put type and screens on top, add a trace of grain, save."""
    px = _pixels(light)
    h, w = px.shape[:2]
    paper = np.array([int(page.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)
    dark = paper.mean() < 0.5
    left, right, top, bottom = melt
    x, y = (np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h

    def ease(distance, reach):
        t = np.clip((distance - 0.014) / max(reach, 1e-6), 0, 1)                             # the outermost pixels are pure page
        return t * t * t * (t * (t * 6 - 15) + 10)
    keep = (ease(x, left) * ease(1 - x, right))[None] * (ease(y, bottom) * ease(1 - y, top))[:, None]
    grey = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    px[..., :3] = np.clip(grey[..., None] + (px[..., :3] - grey[..., None]) * 1.14, 0, 1)      # AgX is a little pale for food
    if dark:                                                  # light on the page: what is black shows the page itself
        out = 1 - (1 - paper) * (1 - px[..., :3] * keep[..., None])
    else:
        out = paper + (px[..., :3] - paper) * (px[..., 3] * keep)[..., None]
    rng = np.random.default_rng(4)                            # fine grain hides the steps in soft gradients
    grain = (rng.random((h, w, 1)) - rng.random((h, w, 1))) * grit / 255
    out = out + grain * np.clip(np.abs(out - paper).max(-1, keepdims=True) * 170, 0, 1)        # none on the pure page
    if colour:
        out = out * (1 - np.clip(_pixels(cover)[..., :3], 0, 1)) + _pixels(colour)[..., :3]
    px[..., :3], px[..., 3] = np.clip(out, 0, 1), 1
    final = bpy.data.images.new("final", w, h)
    final.colorspace_settings.name = "Non-Color"
    final.pixels.foreach_set(px.ravel())
    final.filepath_raw = target
    final.file_format = "WEBP" if target.endswith(".webp") else "PNG"
    final.save(quality=quality)
    bpy.data.images.remove(final)


def _only_graphics(scene):
    """Show nothing but type and screens, as seen through the glass. Returns a function that puts everything back."""
    undo = [(scene, "world", scene.world)]
    scene.world = None
    clear, black = (_once(name, bpy.data.materials.new) for name in ("see-through", "nothing"))
    n = Nodes(clear.node_tree, clear=True)
    n("ShaderNodeOutputMaterial", {"Surface": n("ShaderNodeBsdfRefraction", {"IOR": 1.47, "Roughness": 0.0})})
    n = Nodes(black.node_tree, clear=True)
    n("ShaderNodeOutputMaterial", {"Surface": n("ShaderNodeEmission", {"Strength": 0.0})})
    for ob in scene.objects:
        if ob.type == "LIGHT" or ob.get("card"):
            undo.append((ob, "hide_render", ob.hide_render))
            ob.hide_render = True
        elif ob.type in {"MESH", "CURVE", "FONT"} and not ob.get("graphic") and not ob.get("smoke"):
            for slot in ob.material_slots:                    # what stands in front still covers, but gives no light
                undo.append((slot, "material", slot.material))
                slot.material = clear if slot.material and slot.material.get("glass") else black
    return lambda: [setattr(*step) for step in undo]


def render(path, width, height, samples=512, frames=None, melt=(0.1, 0.1, 0.08, 0.12), quality=93):
    """Cycles with OptiX, denoised, AgX. Writes one .webp or .png, or with frames=(first, last) a folder of PNGs.

    melt: how much of the picture fades into the page colour at the left, right, top and bottom.
    First light and glass through AgX, then type and screens in their exact colours, bent by the same glass.
    """
    scene = bpy.context.scene
    theme = scene.get("theme", "dark")
    scene.render.engine = "CYCLES"
    print("kit: rendering on", _device(scene), f"{width}x{height}", samples, "samples")
    c, r = scene.cycles, scene.render
    c.use_adaptive_sampling, c.adaptive_threshold = True, 0.01
    c.denoiser, c.denoising_input_passes = "OPENIMAGEDENOISE", "RGB_ALBEDO_NORMAL"
    c.denoising_prefilter, c.denoising_use_gpu = "ACCURATE", True
    c.max_bounces, c.diffuse_bounces, c.transparent_max_bounces = 40, 4, 24
    c.glossy_bounces = c.transmission_bounces = 40            # light runs a long way inside a slab; less turns its rim black
    c.caustics_reflective = c.caustics_refractive = False
    c.sample_clamp_indirect, c.blur_glossy = 90.0, 0.3        # a lower clamp cuts single colours of dispersed light
    c.film_transparent_glass = False
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
    r.use_persistent_data = bool(frames)
    r.dither_intensity = 0
    r.image_settings.media_type = "IMAGE"
    scene.display_settings.display_device = "sRGB"
    scene.view_settings.view_transform, scene.view_settings.look = "AgX", "None"
    scene.view_settings.exposure, scene.view_settings.gamma = 0, 1
    graphics = [ob for ob in scene.objects if ob.get("graphic") and not ob.hide_render]
    shots = range(frames[0], frames[1] + 1) if frames else [scene.frame_current]

    def shoot(folder, name, suffix):
        for shot in shots:
            scene.frame_set(shot)
            r.filepath = os.path.join(folder, f"{name}{shot:04d}{suffix}")
            bpy.ops.render.render(write_still=True)

    with tempfile.TemporaryDirectory() as folder:
        for ob in graphics:
            ob.hide_render = True
        c.samples, c.use_denoising, r.film_transparent = samples, True, theme == "light"
        r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGBA", "16"
        r.image_settings.compression = 15
        shoot(folder, "light", ".png")
        for ob in graphics:
            ob.hide_render = False
        if graphics:
            back = _only_graphics(scene)
            c.samples, c.use_denoising, r.film_transparent = 96, False, False
            r.image_settings.file_format, r.image_settings.color_depth = "OPEN_EXR", "16"
            smoke = [ob for ob in scene.objects if ob.get("smoke")]
            layers = [ob.data.materials[0] for ob in smoke]
            for ob in smoke:
                ob.data.materials[0] = smoky((0.35, 0.35))
            for k, name in enumerate(("colour", "cover")):
                for ob in smoke:
                    ob.hide_render = k == 1
                for material in {slot.material for ob in graphics for slot in ob.material_slots}:
                    material.node_tree.nodes["cover"].outputs[0].default_value = k
                shoot(folder, name, ".exr")
            for ob, layer in zip(smoke, layers):
                ob.hide_render, ob.data.materials[0] = False, layer
            back()
        for shot in shots:
            target = os.path.join(path, f"{shot:04d}.png") if frames else path
            os.makedirs(os.path.dirname(target), exist_ok=True)
            made = [os.path.join(folder, f"{name}{shot:04d}{end}") if graphics or name == "light" else None
                    for name, end in (("light", ".png"), ("colour", ".exr"), ("cover", ".exr"))]
            _finish(*made, target, PAGE[theme], melt, quality, 1.5 if frames else 0.9)
    return path


def loop(folder, target, rate=24, limit=6_000_000):
    """Join numbered PNGs into an endless WebP, at the best quality that stays under the limit (in bytes)."""
    for quality in range(96, 40, -2):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(rate), "-i", os.path.join(folder, "%04d.png"), "-c:v", "libwebp_anim",
                        "-quality", str(quality), "-compression_level", "6", "-loop", "0", target], check=True)
        if os.path.getsize(target) <= limit:
            break
    print("kit:", target, os.path.getsize(target) // 1000, "kB at quality", quality)
    return target
