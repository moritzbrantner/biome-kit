# biome-kit

Lands for games, rendered ahead of time in Blender. The README says what a file holds and how to bake one.

- `bake/common.py` is the only place that describes a land. A change there means its steps run anew, from `sky.py` on.
- A picture holds light, not colour: what a level white square metre in the sun shows is `white`. The sky, the
  land, the rocks and the environment cubes come from the same sky and the same sun, or the parts do not belong together.
- The bake lights the side a face looks to. A mesh whose faces look down is lit from below the horizon, and looks
  plausible: brown, soft and without a sun. `scene.py` checks for it.
- Rocks have their light in them. Whoever places them must not turn them.
- `work/` holds sources and results and is not kept. `sources.json` says where every source comes from.
- A release never changes. Another look is another release: `scripts/release.sh`.
- Look at the pictures, near and far, in a game's camera, before a release. Bake small first (`--width 2048`).
