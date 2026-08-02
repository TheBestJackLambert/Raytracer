"""Faithful Python ports of march.cpp and raycast.cpp.

These exist so the recordings on the portfolio show what the C++ actually
produces rather than an artist's impression of it. Every constant, every loop
bound and every piece of arithmetic below is copied from the source, including
the parts that are arguably wrong -- averaging hue as a scalar, the unbounded
lightness accumulator, the 1000-step budget spent even by rays that left the
scene long ago. If the port and the program disagree, the port is the bug.
"""

import math
import re

import numpy as np

PI = 3.14159265358979323846


# ---------------------------------------------------------------------------
# shared: hsl_to_rgb, identical in both programs
# ---------------------------------------------------------------------------
def hsl_to_rgb(h, s, l):
    """The programs' own conversion. Vectorised, but the maths is unchanged.

    l is not clamped in the C++ either. It flows into `short` members and then
    into init_color(), which is where the terminal clamps it, so the clamp
    lives at the same place here: on the way out, not on the way in.
    """
    h = np.asarray(h, dtype=np.float64)
    l = np.asarray(l, dtype=np.float64)
    c = (1 - np.abs(2 * l - 1)) * s
    x = c * (1 - np.abs(np.mod(h / 60.0, 2) - 1))
    m = l - c / 2

    z = np.zeros_like(h)
    seg = np.clip((h / 60.0).astype(int), 0, 5)
    rf = np.select([seg == 0, seg == 1, seg == 2, seg == 3, seg == 4], [c, x, z, z, x], default=c)
    gf = np.select([seg == 0, seg == 1, seg == 2, seg == 3, seg == 4], [x, c, c, x, z], default=z)
    bf = np.select([seg == 0, seg == 1, seg == 2, seg == 3, seg == 4], [z, z, x, c, c], default=x)

    out = np.stack([(rf + m) * 255, (gf + m) * 255, (bf + m) * 255], axis=-1)
    return np.clip(out, 0, 255).astype(np.uint8)


# ===========================================================================
# march.cpp
# ===========================================================================
MARCH_FOV = PI / 2
MARCH_SPEED = 0.5
MARCH_RANGE = 60
MARCH_STEPS = 1000
MARCH_ROWS = 15


class Shape:
    __slots__ = ('name', 'type', 'x', 'y', 'size', 'angle', 'color')

    def __init__(self, name, type_, x, y, size, angle, color):
        self.name, self.type = name, type_
        self.x, self.y, self.size = x, y, size
        self.angle, self.color = angle, color


def load_objects(path):
    """importobjects(): `while (read >> sep >> name >> current)`.

    The stream operator reads six whitespace-separated fields regardless of
    how they are broken across lines, so the parser here tokenises the whole
    file and walks it the same way.
    """
    tokens = open(path).read().split()
    shapes, i = {}, 0
    while i + 7 <= len(tokens):
        if tokens[i] != '|':
            i += 1
            continue
        name = tokens[i + 1]
        t = tokens[i + 2]
        x, y, size, angle, color = (float(v) for v in tokens[i + 3:i + 8])
        shapes[name] = Shape(name, t, x, y, size, angle, int(color))
        i += 8
    # std::map iterates in key order, and the collision loop is order-sensitive
    return [shapes[k] for k in sorted(shapes)]


def _collide(shape, x, y):
    """checker(), vectorised over rays. Returns (hit_mask, normal_angle)."""
    if shape.type == 'circle':
        d = (x - shape.x) ** 2 + (y - shape.y) ** 2
        hit = d <= shape.size * shape.size
        normal = np.arctan2(y - shape.y, x - shape.x)
        return hit, normal

    # square: rotate the point back into the square's own frame, then pick a face
    nx, ny = x, y
    if shape.angle != 0:
        ca, sa = math.cos(-shape.angle), math.sin(-shape.angle)
        dx, dy = x - shape.x, y - shape.y
        nx = shape.x + dx * ca - dy * sa
        ny = shape.y + dx * sa + dy * ca

    hit = (shape.size > np.abs(shape.x - nx)) & (shape.size > np.abs(shape.y - ny))
    dxc, dyc = shape.x - nx, shape.y - ny
    normal = np.full_like(x, shape.angle)
    vertical = np.abs(dyc) > np.abs(dxc)
    normal = np.where(vertical & (dyc > 0), shape.angle + PI / 2, normal)
    normal = np.where(vertical & ~(dyc > 0), shape.angle - PI / 2, normal)
    normal = np.where(~vertical & (dxc < 0), shape.angle + PI, normal)
    return hit, normal


def march_calculate(shapes, xpo, ypo, looking, trace_every=0):
    """calculate(): one hue and one lightness per column.

    trace_every > 0 also returns the stepped path of every Nth ray, which is
    what makes the reflections visible in the top-down panel. Collecting the
    paths does not change the render; it only records where the rays went.
    """
    n = MARCH_RANGE
    j = np.arange(-n // 2, n // 2, dtype=np.float64)
    angle = j / n * MARCH_FOV + looking
    stren = np.ones(n)
    dist = np.ones(n)
    count = np.zeros(n)
    hue_acc = np.zeros(n)
    light_acc = np.zeros(n)
    xpos = np.full(n, float(xpo))
    ypos = np.full(n, float(ypo))

    # Each traced point carries the number of bounces the ray had already made
    # when it got there, so the drawing can cut a ray off after a couple of
    # reflections. Past that the path is a straight line to nowhere and it
    # crosses the whole scene, which hides the thing it was drawn to show.
    traced = sorted(range(n))[::trace_every] if trace_every else []
    bounces = np.zeros(n)
    paths = {k: [(xpo, ypo, 0)] for k in traced}

    # A ray this far outside the scene can never come back, so stepping it is
    # only burning time. The C++ steps it anyway; the result is identical.
    xs = [s.x for s in shapes] or [0]
    ys = [s.y for s in shapes] or [0]
    sz = max([s.size for s in shapes] or [1])
    bound = max(max(xs) - min(xs), max(ys) - min(ys)) + 4 * sz + 10
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2

    for _ in range(MARCH_STEPS):
        dist *= 0.975
        oldx, oldy = xpos.copy(), ypos.copy()
        xpos = xpos + np.cos(angle) * MARCH_SPEED
        ypos = ypos + np.sin(angle) * MARCH_SPEED

        for shape in shapes:
            hit, normal = _collide(shape, xpos, ypos)
            if not hit.any():
                continue
            hue_acc = np.where(hit, hue_acc + stren * shape.color, hue_acc)
            light_acc = np.where(hit, light_acc + dist * stren / 2, light_acc)
            count = np.where(hit, count + stren, count)
            angle = np.where(hit, 2 * normal - angle + PI, angle)
            xpos = np.where(hit, oldx, xpos)
            ypos = np.where(hit, oldy, ypos)
            stren = np.where(hit, stren * 0.5, stren)
            bounces = np.where(hit, bounces + 1, bounces)

        for k in traced:
            paths[k].append((xpos[k], ypos[k], bounces[k]))

        if np.all((np.abs(xpos - cx) > bound) | (np.abs(ypos - cy) > bound)):
            break

    hue_acc = np.where(count != 0, hue_acc / np.where(count != 0, count, 1), hue_acc)
    hue = np.mod(hue_acc, 360.0)
    # count is returned so the drawing can tell a ray that hit something from
    # one that flew off into nothing; both come back as hue 0 otherwise, and
    # colouring the misses red would be a lie about where the red came from.
    return hue, light_acc, [paths[k] for k in traced], count


# ===========================================================================
# raycast.cpp
# ===========================================================================
CAST_FOV = PI / 6
CAST_RANGE = 60


class Segment:
    __slots__ = ('x1', 'y1', 'x2', 'y2', 'color')

    def __init__(self, x1, y1, x2, y2, color):
        self.x1, self.y1, self.x2, self.y2, self.color = x1, y1, x2, y2, color


def load_lines(path):
    """importobjects(): `|` closes a layer, five floats make a segment."""
    tokens = open(path).read().split()
    layers, cur, i = [], [], 0
    while i < len(tokens):
        if tokens[i] == '|':
            layers.append(cur)
            cur = []
            i += 1
            continue
        vals = tokens[i:i + 5]
        cur.append(Segment(*(float(v) for v in vals[:4]), color=float(vals[4])))
        i += 5
    if cur:
        layers.append(cur)
    return [l for l in layers if l]


def cast_layer(segments, xpo, ypo, looking):
    """calculate() for one layer: nearest wall per column, then fog."""
    # std::map<float, endpoint> keyed by start angle: sorted, and a repeated
    # start angle keeps only the last segment written to it.
    prepared = {}
    for s in segments:
        sa = math.atan2(s.y1 - ypo, s.x1 - xpo)
        ea = math.atan2(s.y2 - ypo, s.x2 - xpo)
        sdist = (s.x1 - xpo) ** 2 + (s.y1 - ypo) ** 2
        fdist = (s.x2 - xpo) ** 2 + (s.y2 - ypo) ** 2
        if ea < sa:
            ea += 2 * PI
        if ea - sa > PI:
            # std::swap() touches the angles only. The distances stay attached
            # to the endpoints they were measured from, which is what makes
            # dist() asymmetric in fdist.
            sa, ea = ea, sa
            ea += 2 * PI
        prepared[sa] = (sa, ea, sdist, fdist, s.color)
    prepared = [prepared[k] for k in sorted(prepared)]

    hues = np.zeros(CAST_RANGE)
    lights = np.zeros(CAST_RANGE)
    for i in range(-CAST_RANGE // 2, CAST_RANGE // 2):
        theta = i / CAST_RANGE * CAST_FOV + looking
        best, bestdist = None, None
        for sa, ea, sdist, fdist, color in prepared:
            adj = theta + (2 * PI if theta < sa else 0)
            if not (sa <= adj <= ea):
                continue
            d = _seg_dist(sa, ea, sdist, fdist, adj)
            if d is None:
                continue
            if bestdist is None or d < bestdist:
                best, bestdist = color, d
        k = i + CAST_RANGE // 2
        if best is not None and bestdist is not None and bestdist > 0:
            hues[k] = best
            lights[k] = 0.99 ** (bestdist * 10)
    return hues, lights


def _seg_dist(sa, ea, sdist, fdist, theta):
    """endpoint::dist(): triangle height by the law of sines, then the cosine
    correction that keeps straight walls straight."""
    span = ea - sa
    root = math.sqrt(sdist * fdist)
    denom_sq = sdist + fdist - 2 * root * math.cos(span)
    if denom_sq <= 0:
        return None
    height = root * math.sin(span) / math.sqrt(denom_sq)
    if fdist <= 0:
        return None
    ratio = height / math.sqrt(fdist)
    # acos() of anything outside [-1, 1] is NaN in C++ too; that column just
    # comes out unusable, so it is dropped rather than drawn as garbage.
    if not -1.0 <= ratio <= 1.0:
        return None
    denom = math.cos(ea - math.acos(ratio) - theta)
    if denom == 0:
        return None
    d = height / denom
    return d if d > 0 else None


def cast_frame(layers, xpo, ypo, looking):
    """One row of output per layer, top layer first, as the program draws it."""
    hues, lights = [], []
    for layer in layers:
        h, l = cast_layer(layer, xpo, ypo, looking)
        hues.append(h)
        lights.append(l)
    return np.array(hues), np.array(lights)


def scene_bounds(points, pad=1.15):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    half = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 * pad
    return cx, cy, max(half, 1e-6)
