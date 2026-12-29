"""Blender: flat pictures of plants, each with the biome's sun and sky on it.

blender -b -P bake/plants.py -- <biome> [--samples 48] [--only fir] [--scale 1.0]
Writes work/plants/<biome>/<name>.npz: an atlas of views from the upper half of a sphere
(hemi-octahedral, as render-engine and asset-tooling lay them out), light and coverage, and depth."""
import argparse, glob, math, os, sys, time
import bpy, numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import WORK
from pieces import PLANTS
from scene import empty, light
import materials
from look import GROUND

FRAMES = 8

def direction(col, row):
    """Towards the viewer of a frame: x east, y up, z south."""
    u, v = (col + .5) / FRAMES * 2 - 1, (row + .5) / FRAMES * 2 - 1
    x, z = (u + v) / 2, (u - v) / 2
    return Vector((x, 1 - abs(x) - abs(z), z)).normalized()

def blender(v): return Vector((v[0], -v[2], v[1]))

def grow(spec):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glob.glob(f'{WORK}/models/{spec["of"]}/*.gltf')[0])
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    parts = [o for o in new if o.type == 'MESH']
    # Some files hold several plants, or several levels of one: the named one, or the first.
    if spec.get('part') is not None:
        roots = sorted({o.name for o in parts}); keep = [n for n in roots if spec['part'] in n]
        for o in list(parts):
            if o.name not in keep: parts.remove(o); bpy.data.objects.remove(o)
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in parts:
        for c in o.bound_box:
            p = o.matrix_world @ Vector(c)
            lo = Vector(map(min, lo, p)); hi = Vector(map(max, hi, p))
    s = spec['high'] / (hi.z - lo.z)
    move = Matrix.Scale(s, 4) @ Matrix.Translation((-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z - .02 * (hi.z - lo.z)))
    for o in parts:
        m = move @ o.matrix_world; o.parent = None; o.matrix_world = m
    return parts, (hi - lo) * s

def snowed(parts, spec):
    """Snow on what looks up, more of it higher on the plant."""
    for mat in {m for o in parts for m in o.data.materials if m}:
        t = mat.node_tree; shader = next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED')
        n = materials.Nodes.__new__(materials.Nodes); n.mat, n.tree = mat, t
        n.geometry = t.nodes.new('ShaderNodeNewGeometry'); n.at = n.geometry.outputs['Position']
        up = n.new('ShaderNodeSeparateXYZ'); n.put(up.inputs[0], n.geometry.outputs['Normal'])
        way = n.math('ABSOLUTE', up.outputs[2])
        lies = n.ramp(n.math('ADD', way, n.math('MULTIPLY', n.math('SUBTRACT', n.noise(.7, 5), .5), 1.3)), .35, .75, (0, spec['snow']))
        base = shader.inputs['Base Color']
        old = base.links[0].from_socket if base.links else tuple(base.default_value)[:3]
        n.put(base, n.mix(lies, old, (.80, .84, .89)))

def main():
    p = argparse.ArgumentParser(); p.add_argument('biome'); p.add_argument('--samples', type=int, default=48)
    p.add_argument('--only', default=''); p.add_argument('--scale', type=float, default=1)
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
    s = empty(); light(s, a.biome, GROUND[a.biome])
    s.cycles.samples = a.samples; s.render.film_transparent = True; s.cycles.transparent_max_bounces = 24
    s.render.image_settings.media_type = 'MULTI_LAYER_IMAGE'
    s.render.image_settings.file_format = 'OPEN_EXR_MULTILAYER'
    s.view_layers[0].use_pass_z = True
    me = bpy.data.meshes.new('ground'); q = 300
    me.from_pydata([(-q, -q, 0), (q, -q, 0), (q, q, 0), (-q, q, 0)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new('ground', me); s.collection.objects.link(ground)
    me.materials.append(materials.Nodes('ground').finish(GROUND[a.biome])); ground.visible_camera = False
    cam = bpy.data.cameras.new('eye'); cam.type = 'ORTHO'; eye = bpy.data.objects.new('eye', cam); s.collection.objects.link(eye); s.camera = eye
    out = f'{WORK}/plants/{a.biome}'; os.makedirs(out, exist_ok=True)
    for name, spec in PLANTS[a.biome].items():
        if a.only and name not in a.only.split(','): continue
        start = time.time()
        parts, size = grow(spec)
        if spec.get('snow'): snowed(parts, spec)
        n = int(spec['size'] * a.scale) // FRAMES
        centre = Vector((0, size.z / 2, 0)); radius = size.length / 2 * .96
        s.render.resolution_x = s.render.resolution_y = n
        cam.ortho_scale = 2 * radius; cam.clip_start = .01; cam.clip_end = 8 * radius
        color = np.zeros((n * FRAMES, n * FRAMES, 4), 'f2'); depth = np.zeros((n * FRAMES, n * FRAMES), 'f2')
        path = f'{WORK}/plants/{a.biome}-{name}.exr'
        for row in range(FRAMES):
            for col in range(FRAMES):
                view = direction(col, row)
                right = Vector((0, 1, 0)).cross(view).normalized(); up = view.cross(right)
                m = Matrix((blender(right), blender(up), blender(view))).transposed().to_4x4()
                m.translation = blender(centre + view * radius * 3)
                eye.matrix_world = m
                s.render.filepath = path; bpy.ops.render.render(write_still=True)
                got = read(path, n)
                at = np.s_[row * n:(row + 1) * n, col * n:(col + 1) * n]
                color[at] = got[0]; depth[at] = np.where(got[0][..., 3] > .01, np.clip(1 - (got[1] - 2 * radius) / (2 * radius), 0, 1), .5)
        os.remove(path)
        np.savez(f'{out}/{name}.npz', color=color, depth=depth, centre=np.array(centre), radius=radius)
        print(name, 'box', tuple(round(x, 1) for x in size), n, 'px a view', round(time.time() - start), 's', flush=True)
        for o in parts: bpy.data.objects.remove(o)

def read(path, n):
    """Colour with coverage (not multiplied into it) and distance of a render, first row on top."""
    import OpenImageIO as oiio
    f = oiio.ImageInput.open(path); names, layers, part = [], [], 0
    while f.seek_subimage(part, 0):
        spec = f.spec(); names += [c.lower() for c in spec.channelnames]
        layers.append(np.asarray(f.read_image(part, 0, 0, spec.nchannels, 'float')).reshape(n, n, -1)); part += 1
    f.close(); px = np.concatenate(layers, -1)
    pick = lambda end: px[..., next(i for i, c in enumerate(names) if c.endswith(end))]
    rgba = np.stack([pick('combined.' + c) for c in 'rgba'], -1)
    rgba[..., :3] /= np.maximum(rgba[..., 3:], 1e-3)
    assert any('depth' in c for c in names), names
    z = [i for i, c in enumerate(names) if 'depth' in c or c.endswith('.z')]
    return rgba, px[..., z[0]]

main()
