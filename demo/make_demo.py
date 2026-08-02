"""Records the two renderers into the GIFs used on the portfolio page.

Each frame is two panels side by side: the scene from above, with the rays
drawn where they actually went, and the cell grid the terminal actually
prints. Drawing the rays is the point -- the output is sixty columns of flat
colour, and it only reads as a render once you can see the ray that produced
each column.

    python3 make_demo.py            # everything
    python3 make_demo.py m1 r3      # just those scenes

Scene geometry lives in scenes/<id>/, and is the same objects.txt / lines.txt
format the C++ reads.
"""

import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

import renderers as R

HERE = os.path.dirname(os.path.abspath(__file__))

# The portfolio's own tokens, so a recording sits on the page as if it were
# drawn there rather than pasted in.
BG = (14, 13, 12)
PANEL = (18, 17, 16)
SUNKEN = (8, 8, 7)
FG = (244, 241, 236)
MUTED = (165, 160, 154)
FAINT = (132, 127, 120)
LINE = (46, 44, 42)
ACCENT = (255, 90, 31)

W = 845
SS = 3  # supersampling for the scene panel; the terminal grid stays crisp
MAX_BOUNCES_DRAWN = 2   # enough to read "it reflected"; more is just a scribble
REFLECT_TAIL = 14       # samples of reflected ray drawn past the first bounce

# ---------------------------------------------------------------------------
# scene panel: the view from above, with the rays drawn in
# ---------------------------------------------------------------------------
def scene_panel(size, draw_world):
    """Supersample so the ray polylines and circles come out smooth."""
    w, h = size
    img = Image.new('RGB', (w * SS, h * SS), PANEL)
    d = ImageDraw.Draw(img, 'RGBA')
    draw_world(d, SS)
    return img.resize((w, h), Image.LANCZOS)


def projector(cx, cy, half, w, h, ss):
    """World units to panel pixels, y up, square aspect, centred."""
    s = min(w, h) * ss / (2 * half)
    ox, oy = w * ss / 2, h * ss / 2

    def to_px(x, y):
        return (ox + (x - cx) * s, oy - (y - cy) * s)

    return to_px, s


def draw_march_scene(d, ss, shapes, cam, paths, hues, counts, w, h, view):
    cx, cy, half = view
    to_px, s = projector(cx, cy, half, w, h, ss)

    for shape in shapes:
        rgb = tuple(int(v) for v in R.hsl_to_rgb(np.array([shape.color]), 1, np.array([0.5]))[0])
        if shape.type == 'circle':
            px, py = to_px(shape.x, shape.y)
            r = shape.size * s
            d.ellipse([px - r, py - r, px + r, py + r], fill=rgb + (150,), outline=rgb + (235,), width=ss)
        else:
            hs = shape.size
            corners = []
            for dx, dy in ((-hs, -hs), (hs, -hs), (hs, hs), (-hs, hs)):
                ca, sa = math.cos(shape.angle), math.sin(shape.angle)
                corners.append(to_px(shape.x + dx * ca - dy * sa, shape.y + dx * sa + dy * ca))
            d.polygon(corners, fill=rgb + (150,), outline=rgb + (235,))

    # Rays, in the colour each one ended up contributing. A ray that hit
    # nothing has no colour to show, so it is drawn as a faint grey rather
    # than as hue 0, which is red and would read as a hit that never happened.
    step = max(1, len(hues) // len(paths)) if paths else 1
    for i, path in enumerate(paths):
        k = min(i * step, len(hues) - 1)
        if counts[k] > 0:
            rgb = tuple(int(v) for v in R.hsl_to_rgb(np.array([hues[k]]), 1, np.array([0.62]))[0])
            alpha, width = 190, ss + 1
        else:
            rgb, alpha, width = (150, 146, 140), 55, ss
        for run in _clip_run([to_px(x, y) for x, y in _trim(path)], w * ss, h * ss):
            if len(run) > 1:
                d.line(run, fill=rgb + (alpha,), width=width)

    px, py = to_px(*cam)
    r = 3 * ss
    d.ellipse([px - r, py - r, px + r, py + r], fill=FG, outline=BG, width=ss)


def draw_cast_scene(d, ss, layers, cam, facing, w, h, view):
    cx, cy, half = view
    to_px, s = projector(cx, cy, half, w, h, ss)

    # field of view, so the orbit reads as a camera going round the object
    px, py = to_px(*cam)
    span = R.CAST_FOV / 2
    reach = half * 4 * s
    wedge = [(px, py)]
    for k in range(13):
        a = facing - span + (2 * span) * k / 12
        wedge.append((px + math.cos(a) * reach, py - math.sin(a) * reach))
    d.polygon(wedge, fill=(255, 255, 255, 16))

    for li, layer in enumerate(layers):
        fade = 125 + int(105 * li / max(1, len(layers) - 1))
        for seg in layer:
            rgb = tuple(int(v) for v in R.hsl_to_rgb(np.array([seg.color]), 1, np.array([0.55]))[0])
            d.line([to_px(seg.x1, seg.y1), to_px(seg.x2, seg.y2)], fill=rgb + (fade,), width=ss + 1)

    r = 3 * ss
    d.ellipse([px - r, py - r, px + r, py + r], fill=FG, outline=BG, width=ss)


def _trim(path):
    """Full incoming ray, then a short stub of where it went after bouncing.

    The reflected leg runs until it leaves the scene, and drawn in full it
    crosses the whole panel and turns the fan into a scribble. A stub is
    enough to read the reflection off the surface, which is the thing the
    picture is for.
    """
    kept, tail = [], None
    for x, y, b in path[::2]:
        if b > MAX_BOUNCES_DRAWN:
            break
        if b > 0:
            tail = 0 if tail is None else tail + 1
            if tail > REFLECT_TAIL:
                break
        kept.append((x, y))
    return kept


def _clip_run(pts, w, h, m=2):
    """Split a polyline wherever it leaves the panel, so a ray that flies off
    does not get drawn as a chord straight back across the scene."""
    runs, cur = [], []
    for p in pts:
        if -m < p[0] < w + m and -m < p[1] < h + m:
            cur.append(p)
        else:
            if len(cur) > 1:
                runs.append(cur)
            cur = []
    if len(cur) > 1:
        runs.append(cur)
    return runs


# ---------------------------------------------------------------------------
# terminal panel: the cell grid, exactly as many cells as the program writes
# ---------------------------------------------------------------------------
def terminal_panel(size, hues, lights):
    """hues/lights are (rows, cols). One rectangle per character cell."""
    w, h = size
    img = Image.new('RGB', (w, h), SUNKEN)
    d = ImageDraw.Draw(img)
    rows, cols = hues.shape
    cw, ch = w / cols, h / rows
    rgb = R.hsl_to_rgb(hues, 1, np.clip(lights, 0, 1))
    for r in range(rows):
        for c in range(cols):
            d.rectangle([round(c * cw), round(r * ch), round((c + 1) * cw) - 1, round((r + 1) * ch) - 1],
                        fill=tuple(int(v) for v in rgb[r, c]))
    return img


# ---------------------------------------------------------------------------
# frame assembly
# ---------------------------------------------------------------------------
def compose(scene_img, term_img):
    """Two panels and nothing else.

    Everything that used to be burned into the frame -- the program name, the
    scene description, the panel labels -- is text, and the page can set it as
    text. Baked in, it could not be selected, searched, translated or read out,
    it did not scale with the reader's type size, and it duplicated captions the
    page was already showing underneath. The per-frame x/y/facing readout went
    with it: there is no way to keep an HTML line in step with a GIF's current
    frame, and the moving camera dot says the same thing without lying.

    The panel widths are fixed fractions of the image (see *_FRAC) so the
    labels in the markup line up with the panels at any rendered size.
    """
    h = max(scene_img.height, term_img.height)
    img = Image.new('RGB', (W, h), BG)
    img.paste(scene_img, (0, 0))
    ImageDraw.Draw(img).rectangle([0, 0, scene_img.width - 1, h - 1], outline=LINE)
    img.paste(term_img, (W - term_img.width, 0))
    return img


def save_gif(path, frames, hold_first=1000, hold_last=700, frame_ms=90):
    durations = [hold_first] + [frame_ms] * (len(frames) - 2) + [hold_last]
    # One palette built from a sample of every frame, so nothing shifts colour
    # mid-loop. 128 entries is indistinguishable here and meaningfully smaller.
    step = max(1, len(frames) // 12)
    sample = frames[::step]
    mont = Image.new('RGB', (W, frames[0].height * len(sample)))
    for i, f in enumerate(sample):
        mont.paste(f, (0, i * frames[0].height))
    base = mont.quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE)
    out = [f.quantize(palette=base, dither=Image.NONE) for f in frames]
    out[0].save(path, save_all=True, append_images=out[1:], duration=durations,
                loop=0, optimize=True, disposal=1)
    return os.path.getsize(path)


# ---------------------------------------------------------------------------
# scenes
# ---------------------------------------------------------------------------
# Panel widths are fractions of the image, and the page's label row uses the
# same fractions, so the labels stay over their panels at every rendered size.
SCENE_FRAC = 0.40
GAP_FRAC = 0.02
SCENE_W = round(W * SCENE_FRAC)
TERM_W = W - SCENE_W - round(W * GAP_FRAC)
MARCH_H, CAST_H = 258, 340


def render_march(scene_id, desc, cam_path, out, view_override=None):
    shapes = R.load_objects(os.path.join(HERE, 'scenes', scene_id, 'objects.txt'))
    pts = []
    for s in shapes:
        pts += [(s.x - s.size * 1.5, s.y - s.size * 1.5), (s.x + s.size * 1.5, s.y + s.size * 1.5)]
    frames = []
    cams = list(cam_path(shapes))
    # One framing for the whole loop, so the scene does not swim around under
    # the camera as the bounds change frame to frame. A scene can override it:
    # the mirror room's walls are solid size-10 squares, so fitting all of them
    # shrinks the room you are standing in to a few dozen pixels.
    view = view_override or R.scene_bounds(pts + [(x, y) for x, y, _ in cams], pad=1.10)
    for x, y, facing in cams:
        hue, light, paths, counts = R.march_calculate(shapes, x, y, facing, trace_every=3)
        scene = scene_panel((SCENE_W, MARCH_H),
                            lambda d, ss, v=view, p=paths, hu=hue, ct=counts, c=(x, y):
                            draw_march_scene(d, ss, shapes, c, p, hu, ct, SCENE_W, MARCH_H, v))
        grid = np.tile(hue, (R.MARCH_ROWS, 1)), np.tile(light, (R.MARCH_ROWS, 1))
        term = terminal_panel((TERM_W, MARCH_H), *grid)
        frames.append(compose(scene, term))
    size = save_gif(out, frames)
    print(f'  {os.path.basename(out):28s} {len(frames):3d} frames  {size/1024:6.0f}KB')


def render_cast(scene_id, desc, cam_path, out, view_override=None):
    layers = R.load_lines(os.path.join(HERE, 'scenes', scene_id, 'lines.txt'))
    pts = [(s.x1, s.y1) for l in layers for s in l] + [(s.x2, s.y2) for l in layers for s in l]
    frames = []
    cams = list(cam_path(layers))
    view = view_override or R.scene_bounds(pts + [(x, y) for x, y, _ in cams], pad=1.10)
    for x, y, facing in cams:
        hues, lights = R.cast_frame(layers, x, y, facing)
        scene = scene_panel((SCENE_W, CAST_H),
                            lambda d, ss, v=view, c=(x, y), f=facing:
                            draw_cast_scene(d, ss, layers, c, f, SCENE_W, CAST_H, v))
        term = terminal_panel((TERM_W, CAST_H), hues, lights)
        frames.append(compose(scene, term))
    size = save_gif(out, frames)
    print(f'  {os.path.basename(out):28s} {len(frames):3d} frames  {size/1024:6.0f}KB')


def orbit(cx, cy, radius, n=40, turns=1.0, start=0.0):
    """Circle the point, always looking at it. This is what 'show the model'
    means for a renderer whose camera is a position and a bearing."""
    for k in range(n):
        a = start + turns * 2 * math.pi * k / n
        x, y = cx + math.cos(a) * radius, cy + math.sin(a) * radius
        yield x, y, math.atan2(cy - y, cx - x)


def fit_spiral(layers, n=40, turns=1.0, start=0.0, tight=1.06, loose=2.05):
    """Spiral sized so the model always fits the caster's 30° field of view.

    The caster's FOV is narrow, and these scenes are bigger than they look:
    the shipped sphere has a radius of 3, which needs 11 units of standoff
    before it fits on screen at all. Guessed distances put the camera inside
    that limit and the render came out as rows chopped off at the edges. So
    the standoff is computed from the geometry -- tight enough at one end to
    fill the frame, loose enough at the other for the fog to show.
    """
    pts = [(s.x1, s.y1) for l in layers for s in l] + [(s.x2, s.y2) for l in layers for s in l]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    radius = max(math.hypot(p[0] - cx, p[1] - cy) for p in pts)
    need = radius / math.tan(R.CAST_FOV / 2)
    return spiral(cx, cy, need * tight, need * loose, n=n, turns=turns, start=start)


def fit_orbit(layers, n=40, standoff=1.25, start=0.0):
    """Circle at a fixed range, sized to keep the model in frame.

    For a scene built out of separated pillars rather than concentric rings,
    the angle is the interesting axis on its own: going round makes the near
    pillar sweep across and cover the far one, which is the nearest-wall test
    made visible. Adding a dolly on top would only muddle that.
    """
    pts = [(s.x1, s.y1) for l in layers for s in l] + [(s.x2, s.y2) for l in layers for s in l]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    radius = max(math.hypot(p[0] - cx, p[1] - cy) for p in pts)
    return orbit(cx, cy, radius / math.tan(R.CAST_FOV / 2) * standoff, n=n, start=start)


def spiral(cx, cy, near, far, n=40, turns=1.0, start=0.0):
    """Orbit and dolly at once.

    Every scene the caster ships is a stack of concentric rings, which is
    rotationally symmetric: going round it shows the same picture from every
    angle. Changing range is what actually reveals the stack, because each
    layer's ring subtends a different angle as you approach and the silhouette
    opens up. The helix is the one scene where the angle matters on its own,
    and it gets both.
    """
    for k in range(n):
        t = k / n
        a = start + turns * 2 * math.pi * t
        radius = near + (far - near) * (0.5 - 0.5 * math.cos(2 * math.pi * t))
        x, y = cx + math.cos(a) * radius, cy + math.sin(a) * radius
        yield x, y, math.atan2(cy - y, cx - x)


def pan(x, y, facing, sweep, n=40):
    """Stand still and look side to side.

    For a scene built to be read rather than flown through, a full turn is the
    wrong move: it sweeps the subject out of frame for most of the loop. A
    sweep narrower than the field of view keeps everything on screen and lets
    the bands slide across the output instead of appearing and vanishing.
    """
    for k in range(n):
        yield x, y, facing + sweep * math.sin(2 * math.pi * k / n)


def walk(x, y, facing, distance, n=40):
    """Move forward and back along the way you are looking."""
    for k in range(n):
        t = 0.5 - 0.5 * math.cos(2 * math.pi * k / n)
        yield x + math.cos(facing) * distance * t, y + math.sin(facing) * distance * t, facing


def spin(x, y, n=40, turns=1.0, start=0.0, drift=0.0):
    """Turn on the spot, optionally wandering on a small circle while doing it.

    The wander matters inside the mirrored scenes. Dead centre in a ring of
    mirrors every ray bounces until the step budget runs out, the lightness
    accumulator climbs past 1 on every column, and the whole frame clips to
    off-white. A couple of units off centre and the same scene renders in
    colour.
    """
    for k in range(n):
        t = 2 * math.pi * k / n
        yield x + math.cos(t) * drift, y + math.sin(t) * drift, start + turns * t


def safe_orbit(shapes, n=40, start=0.0, margin=1.45):
    """Orbit the scene's centre at a radius that clears every shape.

    Worth computing rather than guessing: the shipped scene is a radius-9
    circle, and orbiting it at a hand-picked 15.5 put the camera inside that
    circle for a third of the loop, which renders as a screen of flat purple.
    """
    cx = sum(s.x for s in shapes) / len(shapes)
    cy = sum(s.y for s in shapes) / len(shapes)
    clearance = max(math.hypot(s.x - cx, s.y - cy) + s.size for s in shapes)
    return orbit(cx, cy, clearance * margin, n=n, start=start)


# Every path takes the loaded geometry, so a camera can be derived from the
# scene instead of hand-tuned against it.
SCENES = {
    'm1': dict(kind='march', id='m1_stock',
               desc='the scene that ships in objects.txt',
               path=lambda shapes: safe_orbit(shapes, n=40, start=math.pi * 0.9, margin=1.8)),
    'm2': dict(kind='march', id='m2_pillars',
               desc='same shape twice, at 9 units and at 21',
               path=lambda shapes: pan(0.0, 0.0, 0.12, 0.26, n=40),
               view=(10.0, 1.0, 14.0)),
    'm3': dict(kind='march', id='m3_approach',
               desc='walking up to a flat face',
               path=lambda shapes: walk(0.0, 0.0, 0.12, 8.5, n=40),
               view=(8.0, 2.0, 12.0)),
    'r1': dict(kind='cast', id='r1_stock',
               desc='the 16-slice sphere that ships in lines.txt',
               path=lambda layers: fit_spiral(layers, n=40)),
    'r2': dict(kind='cast', id='r2_towers',
               desc='three pillars of different heights, circled',
               path=lambda layers: fit_orbit(layers, n=40, standoff=1.08)),
    'r3': dict(kind='cast', id='r3_helix',
               desc='sixteen discs corkscrewed around the view axis',
               path=lambda layers: fit_spiral(layers, n=40)),
}

OUT_NAMES = {'m1': 'march-stock', 'm2': 'march-pillars', 'm3': 'march-approach',
             'r1': 'raycast-stock', 'r2': 'raycast-towers', 'r3': 'raycast-helix'}


def main(which):
    print('rendering:')
    for key in which:
        spec = SCENES[key]
        out = os.path.join(HERE, OUT_NAMES[key] + '.gif')
        if spec['kind'] == 'march':
            render_march(spec['id'], spec['desc'], spec['path'], out, spec.get('view'))
        else:
            render_cast(spec['id'], spec['desc'], spec['path'], out, spec.get('view'))


if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if a in SCENES]
    main(args or list(SCENES))
