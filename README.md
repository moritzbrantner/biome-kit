# Biome kit

Lands for games, rendered ahead of time in Blender. Everything that never moves already has its light and shadow in its pictures, so a game only draws what does, and a cheap graphics chip shows what a path tracer worked out.

![The three lands in Race Master: the red canyon, the frozen fjord and the shallow sea](docs/lands.jpg)

**[Open the showcase](https://moritzbrantner.github.io/biome-kit/)**: stand in the middle of each land and look around.

[Pictures from the game](docs/review/README.md) show each land from the same three views, and what is weak in them.

| Land | What it is | For |
| --- | --- | --- |
| **Red canyon** (`canyon.glb`) | Buttes and mesas of red rock in a low evening sun, sand with sage between them | dirt |
| **Frozen fjord** (`snow.glb`) | White mountains with bare rock and spruce around a level field of snow | ice |
| **Shallow sea** (`sea.glb`) | Green islands on the horizon under fair-weather clouds. The water is the game's own | tarmac |

The hills are real ones: elevation of Monument Valley, of Aialik Bay in Alaska and of Pillsbury Sound in the Virgin Islands, cut, stretched and set around a level middle where the game takes place.

## What is in a file

Each land is one glTF 2.0 file in metres, Y up, −Z north, with JPEG pictures and no required extension.

| Node | |
| --- | --- |
| `sky` | A dome of radius 1 with the panorama. Keep it around the camera, however large. |
| `land` | The ring of hills from the edge of the level middle to the horizon, as real geometry under one 360° picture. It shifts as one drives. |
| `ground`, `seam` | The level middle: a tiling photograph coloured by the sheet's vertices, to be lit live so that a car can throw a shadow on it, and the rim of the picture that fades over it. A land with water has neither. |
| `haze` | Over water instead: a ring that fades the sea into the sky at the horizon. |
| `near.<name>`, `near.<name>.far` | Rocks for beside the road, in two levels of detail, with their light in them. **Place them, scale them, but never turn them.** |

The scene's `extras` say the rest:

- `sun.to`, `sun.light`, `level_sky`: where the sun stands and how bright it and the sky are, so that what is drawn live gets the same light and throws its shadow the same way.
- `environment`: a buffer view with cube maps (diffuse 16², specular 64² with 6 levels, RGB9E5) of the land itself, for paint and glass to mirror.
- `…_most`: what a picture's white stands for. Colours are light, not paint: multiply a texel by it and show it unlit.
- `flat`, `reach`: how far the level middle and the hills go. `near`: every rock's radius and height.
- `plants`: trees and bushes as flat pictures from 8 × 8 sides (octahedral impostors): one picture with the light, one with coverage in red and depth in green.
- `water`: the middle is sea. The game draws the water, and the node `haze` lays the air over it.

## Get one

Files are in the [releases](https://github.com/moritzbrantner/biome-kit/releases), with their hashes in `SHA256SUMS`. A release never changes, so a game pins the hash of that list.

## Bake one

```sh
pip install -r requirements.txt
BLENDER=blender PY=python3 scripts/bake.sh canyon --width 2048 --samples 8   # a look, in minutes
BLENDER=blender PY=python3 scripts/bake.sh canyon                            # the real one, about half an hour on eight cores
```

`bake/common.py` describes the lands: which hills, how large, which sky, how much light. `bake/materials.py` has their surfaces, `bake/pieces.py` their rocks and plants.

1. `fetch.py` gets the sources, `sky.py` finds the sun in the sky's panorama and measures it, `land.py` shapes the hills.
2. `scene.py` lets Cycles work out the light on the hills: colour and light apart, seen from the middle, so that detail goes where one looks.
3. `near.py` closes the scans of rocks, cuts them down and bakes their light. `plants.py` photographs plants from all sides.
4. `finish.py` exposes everything alike and lays the air over it. `pack.py` writes the file.

## Credits

Code is MIT, see [LICENSE](LICENSE). The baked lands may be used by anyone for anything, like their sources:

- Skies, surfaces and scans of rocks and plants: [Poly Haven](https://polyhaven.com), CC0 1.0. [sources.json](sources.json) lists each by name.
- Elevation: U.S. Geological Survey, 3D Elevation Program, public domain.
