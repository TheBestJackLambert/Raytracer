# Raytracer

A terminal-rendered 2D ray marcher and pseudo-3D raycaster, built from scratch in C++ with ncurses. No graphics libraries, no game engines — just math and colored terminal cells.

## What it does

Both programs render a first-person view of a 2D scene directly in your terminal. You walk around with WASD, look with arrow keys, and the scene redraws in real time using ncurses color pairs.

**Ray marcher** (`march.cpp`): Fires rays from the camera and steps them forward in fixed increments, testing for collision against circles and squares. On hit, the ray reflects off the surface (using computed normals) and keeps bouncing — accumulating color and losing intensity with each reflection. The result is a single-row render with blended reflected color.

**Raycaster** (`raycast.cpp`): Reads pre-computed line segments organized into layers and performs ray-line intersection to find the nearest wall at each pixel angle. Distance fog is applied via exponential decay. Each layer renders as its own row, so stacking multiple concentric shapes produces a layered depth effect.

## Architecture

```
objects.txt          → march.cpp        → ncurses display
(circles, squares)     (ray march + reflect)

lines.txt            → raycast.cpp      → ncurses display
(line segments/layers) (ray-line intersect)
```

### File format: `objects.txt`

```
|
name
type x y size angle color
|
```

Each object block is delimited by `|`. Supported types are `circle` and `square`. Color is an HSL hue value (0–360). Angle applies rotation to squares.

### File format: `lines.txt`

```
x1 y1 x2 y2 color
x1 y1 x2 y2 color
|
x1 y1 x2 y2 color
...
```

Line segments grouped into layers by `|` delimiters. Each layer renders independently as its own row.

## Technical details

**Reflection model** (ray marcher): Surface normals are computed per-shape — `atan2` for circles, axis-aligned with rotation correction for squares. Reflected ray angle is `2 * normal - incident + π`. Each bounce halves the ray's contribution weight (`stren *= 0.5`) and distance attenuates at `dist *= 0.975` per step, so nearby surfaces dominate the final color.

**Ray-line intersection** (raycaster): The `endpoint::dist()` method computes perpendicular distance from the viewer to a line segment using the triangle height formula with the law of sines, then adjusts for the ray angle via cosine correction. Lines are sorted by start angle and tested per-pixel.

**Color pipeline**: Both programs convert HSL hue values to RGB via a shared `hsl_to_rgb` implementation, then register ncurses color pairs on the fly. The raycaster quantizes RGB values (dividing by 8) and caches color pair IDs to stay within terminal limits.

## Controls

| Key | Action |
|---|---|
| `w` / `s` | Move forward / backward |
| `a` / `d` | Strafe left / right |
| `←` / `→` | Rotate camera |
| `q` | Quit |

## Building

Requires ncurses and a C++20-compatible compiler.

```bash
# Ray marcher
clang++ -std=c++2b -Wall -lncurses -o march march.cpp
./march

# Raycaster
clang++ -std=c++2b -Wall -lncurses -o raycast raycast.cpp
./raycast
```

Make sure `objects.txt` and `lines.txt` are in the working directory.

## Status

- [x] 2D ray marching with reflection
- [x] Circle and rotated-square collision
- [x] Ray-line intersection raycaster
- [x] HSL color with distance fog
- [x] Real-time ncurses rendering
- [ ] `objectstolines` converter (stub — parsing done, conversion logic TBD)
