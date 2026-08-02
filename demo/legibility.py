"""Scores a marcher scene on whether a person could read its output.

The marcher writes one averaged hue per column. Every bounce folds another
surface's hue into that average, so a scene where rays can reach a second
surface comes back as intermediate colours with no black between them, which
is the definition of noise here. This measures that directly: how many flat
runs the row breaks into, how wide they are, how bright, and how much of the
frame is empty.

    python3 legibility.py m1 m2 m3
"""

import math
import sys

import numpy as np

import renderers as R


def runs(hue, light, hue_tol=6.0, light_tol=0.05):
    """Group the 60 columns into flat bands a viewer would see as one block."""
    out = []
    for i in range(len(hue)):
        lit = light[i] > 0.02
        h = round(float(hue[i]), 1)
        l = round(float(light[i]), 3)
        if out and out[-1]['lit'] == lit and (not lit or (
                abs(out[-1]['hue'] - h) < hue_tol and abs(out[-1]['light'] - l) < light_tol)):
            out[-1]['w'] += 1
        else:
            out.append({'hue': h, 'light': l, 'lit': lit, 'w': 1})
    return out


def score(shapes, cams, label):
    worst = None
    rows = []
    for x, y, f in cams:
        hue, light, _, count = R.march_calculate(shapes, x, y, f)
        r = runs(hue, light)
        bands = [b for b in r if b['lit']]
        dark = sum(b['w'] for b in r if not b['lit'])
        thin = sum(1 for b in bands if b['w'] < 3)
        maxlight = max((b['light'] for b in bands), default=0)
        rows.append((len(r), len(bands), thin, dark, maxlight))
        if worst is None or len(r) > worst[0]:
            worst = (len(r), x, y, f, r)

    a = np.array(rows, dtype=float)
    print(f'{label:14s} runs/frame {a[:,0].mean():5.1f} (worst {int(a[:,0].max()):2d})   '
          f'lit bands {a[:,1].mean():4.1f}   thin(<3col) {a[:,2].mean():4.1f}   '
          f'black cols {a[:,3].mean():4.1f}   peak light {a[:,4].max():.2f}')
    strip = ''.join(('#' if b['lit'] else '.') * b['w'] for b in worst[4])
    print(f'   worst frame: {strip}')
    return a[:, 0].mean()


if __name__ == '__main__':
    import make_demo as M

    for key in (sys.argv[1:] or ['m1', 'm2', 'm3']):
        spec = M.SCENES[key]
        shapes = R.load_objects(f"{M.HERE}/scenes/{spec['id']}/objects.txt")
        score(shapes, list(spec['path'](shapes)), f"{key} {spec['id']}")
