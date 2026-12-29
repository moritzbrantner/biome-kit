"""Blender: bakes the pieces beside the road, each with the biome's sun and sky on it, on its ground.

blender -b -P bake/near.py -- <biome> [--samples 48] [--only fin,dome] [--scale 1.0]
Writes work/near/<biome>/<piece>.npz: positions and picture coordinates of two levels, and the
light that leaves it."""
import argparse, glob, math, os, sys, time
import bpy, bmesh, numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import WORK
from pieces import NEAR
from scene import empty, light
import materials
from look import GROUND

def scan(spec):
    """The scan as one object: `long` metres long, on the ground, its base sunk into it."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=glob.glob(f'{WORK}/models/{spec["of"]}/*.gltf')[0])
    new = [o for o in bpy.data.objects if o not in before]
    parts = [o for o in new if o.type == 'MESH']
    for o in new:
        if o.type != 'MESH': continue
        m = o.matrix_world.copy(); o.parent = None; o.data.transform(m); o.matrix_world = Matrix()
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts: o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    if len(parts) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    for x in new:
        if x.name in bpy.data.objects and x is not o and x.type != 'MESH': bpy.data.objects.remove(x)
    co = np.empty(len(o.data.vertices) * 3, 'f4'); o.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    size = co.max(0) - co.min(0)
    if size[1] > size[0]:
        o.data.transform(Matrix.Rotation(math.pi / 2, 4, 'Z')); size = size[[1, 0, 2]]
    own_sheet(o, 2 if spec.get('twin') else 1)
    s = spec['long'] / size[0]
    o.data.transform(Matrix.Diagonal((s, s, s * spec['tall'], 1)))
    co = np.empty(len(o.data.vertices) * 3, 'f4'); o.data.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    low, high = co.min(0), co.max(0)
    o.data.transform(Matrix.Translation((-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2] - spec['sunk'] * (high[2] - low[2]))))
    if spec.get('twin'):
        # The same again, turned, behind it.
        back = o.copy(); back.data = o.data.copy(); bpy.context.scene.collection.objects.link(back)
        shift(back)
        d = (high[1] - low[1]) * spec['twin']
        o.data.transform(Matrix.Translation((0, -d * .62, 0)))
        back.data.transform(Matrix.Translation((spec['long'] * .04, -d * .62, 0))); back.data.transform(Matrix.Rotation(math.pi, 4, 'Z'))
        back.data.transform(Matrix.Diagonal((.97, 1, .93, 1)))
        bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); back.select_set(True)
        bpy.context.view_layer.objects.active = o; bpy.ops.object.join()
    return o

def own_sheet(o, copies):
    """Lays the pictures of all its materials, once for every copy, beside each other in one: the
    scan's own seams are few and lie well."""
    me = o.data; n = max(1, len(me.materials)) * copies
    cols, rows = (1, 1) if n == 1 else (2, 1) if n == 2 else (2, 2) if n <= 4 else (3, 3)
    first = me.uv_layers.active; first.active_render = True
    uv = np.empty(len(me.loops) * 2, 'f4'); first.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    of = np.empty(len(me.polygons), 'i4'); me.polygons.foreach_get('material_index', of)
    count = np.empty(len(me.polygons), 'i4'); me.polygons.foreach_get('loop_total', count)
    k = np.repeat(of, count)
    uv = (uv % 1.0001 + np.stack([k % cols, k // cols], -1)) / [cols, rows]
    layer = me.uv_layers.new(name='own'); layer.data.foreach_set('uv', uv.astype('f4').ravel())
    me.uv_layers.active = first; first.active_render = True
    o['tiles'] = [cols, rows, len(me.materials)]

def shift(o):
    """A copy's part of the sheet."""
    cols, rows, by = o['tiles']; layer = o.data.uv_layers['own']
    uv = np.empty(len(o.data.loops) * 2, 'f4'); layer.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    uv += np.array([by % cols / cols, by // cols / rows], 'f4'); layer.data.foreach_set('uv', uv.ravel())

def dress(o, biome):
    """The scan's photograph in the biome's colour, the ground creeping up its foot, or snow on it."""
    pictures = {}
    for slot in o.data.materials:
        img = next((n.image for n in slot.node_tree.nodes if n.type == 'TEX_IMAGE' and 'nor' not in n.image.name and 'arm' not in n.image.name and 'rough' not in n.image.name), None)
        nor = next((n.image for n in slot.node_tree.nodes if n.type == 'TEX_IMAGE' and 'nor' in n.image.name), None)
        pictures[slot.name] = (img, nor)
    for i, slot in enumerate(list(o.data.materials)):
        img, nor = pictures[slot.name]
        n = materials.Nodes('near')
        tex = n.new('ShaderNodeTexImage'); tex.image = img
        small = img.copy(); small.scale(16, 16); px = np.empty(16 * 16 * 4, 'f4'); small.pixels.foreach_get(px)
        srgb = px.reshape(-1, 4)[:, :3]; lin = np.where(srgb < .04, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4)
        mean = float((lin @ [.2126, .7152, .0722]).mean())
        z = n.axis(2)
        up = n.new('ShaderNodeSeparateXYZ'); n.put(up.inputs[0], n.geometry.outputs['Normal']); up = up.outputs[2]
        rough = n.math('SUBTRACT', n.noise(3.2, 6), .5)
        if biome == 'canyon':
            own = n.tinted(tex.outputs['Color'], mean, (.47, .20, .095), 1.05)
            color = n.mix(.35, own, n.times(tex.outputs['Color'], (1.5, .95, .7)))
            beds = n.noise(4.5, 4, (.12, .12, 1.4))
            color = n.times(color, n.mix(n.ramp(beds, .38, .62), (.74, .66, .64), (1.14, 1.12, 1.12)))
            ground = (.50, .245, .12)
            foot = n.ramp(n.math('ADD', z, n.math('MULTIPLY', rough, 3.0)), 1.3, .05)
            dust = n.math('MULTIPLY', n.ramp(n.math('ADD', up, rough), .72, 1.0), .75)
            color = n.mix(n.math('MAXIMUM', foot, dust), color, ground)
        else:
            own = n.tinted(tex.outputs['Color'], mean, (.125, .118, .115), 1.15)
            snow = n.mix(n.noise(6, 4), (.76, .81, .87), (.87, .885, .90))
            foot = n.ramp(n.math('ADD', z, n.math('MULTIPLY', rough, 3.5)), 1.5, .3)
            lies = n.ramp(n.math('ADD', up, n.math('MULTIPLY', rough, .8)), .42, .62)
            color = n.mix(n.math('MAXIMUM', foot, lies), own, snow)
        mat = n.finish(color)
        if nor:
            d = next(x for x in mat.node_tree.nodes if x.type == 'BSDF_DIFFUSE')
            t = n.new('ShaderNodeTexImage'); t.image = nor; nor.colorspace_settings.name = 'Non-Color'
            m = n.new('ShaderNodeNormalMap'); n.put(m.inputs['Color'], t.outputs['Color']); n.put(d.inputs['Normal'], m.outputs[0])
        o.data.materials[i] = mat

def lighter(o, faces, name):
    low = o.copy(); low.data = o.data.copy(); low.name = name
    bpy.context.scene.collection.objects.link(low)
    bpy.ops.object.select_all(action='DESELECT'); low.select_set(True); bpy.context.view_layer.objects.active = low
    bm = bmesh.new(); bm.from_mesh(low.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=.004)
    # Nothing that lies deep under the ground.
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if max(v.co.z for v in f.verts) < -.4], context='FACES')
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(low.data); bm.free()
    m = low.modifiers.new('fewer', 'DECIMATE'); m.ratio = min(1, faces / max(1, len(low.data.polygons)))
    bpy.ops.object.modifier_apply(modifier='fewer')
    return low

def mesh_of(o):
    me = o.data; me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3, 'f4'); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    uv = np.empty(len(me.loops) * 2, 'f4'); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    li = np.empty(len(me.loop_triangles) * 3, 'i4'); me.loop_triangles.foreach_get('loops', li)
    vi = np.empty(len(me.loop_triangles) * 3, 'i4'); me.loop_triangles.foreach_get('vertices', vi)
    corners = np.concatenate([co[vi][:, [0, 2, 1]] * [1, 1, -1], uv[li] * [1, -1] + [0, 1]], 1).astype('f4')
    got, index = np.unique(corners.round(5), axis=0, return_inverse=True)
    return got.astype('f4'), index.reshape(-1, 3).astype('i4')

def main():
    p = argparse.ArgumentParser(); p.add_argument('biome'); p.add_argument('--samples', type=int, default=48)
    p.add_argument('--only', default=''); p.add_argument('--scale', type=float, default=1)
    a = p.parse_args(sys.argv[sys.argv.index('--') + 1:])
    start = time.time()
    s = empty(); light(s, a.biome, GROUND[a.biome])
    s.cycles.samples = a.samples
    me = bpy.data.meshes.new('ground'); q = 400
    me.from_pydata([(-q, -q, 0), (q, -q, 0), (q, q, 0), (-q, q, 0)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new('ground', me); s.collection.objects.link(ground)
    n = materials.Nodes('ground'); me.materials.append(n.finish(GROUND[a.biome]))
    out = f'{WORK}/near/{a.biome}'; os.makedirs(out, exist_ok=True)
    for name, spec in NEAR[a.biome].items():
        if a.only and name not in a.only.split(','): continue
        high = scan(spec); dress(high, a.biome)
        low = lighter(high, spec['faces'], name)
        for layer in [l.name for l in low.data.uv_layers if l.name != 'own']: low.data.uv_layers.remove(low.data.uv_layers[layer])
        low.data.uv_layers.active = low.data.uv_layers['own']
        for poly in low.data.polygons: poly.use_smooth = True
        size = int(spec['size'] * a.scale)
        img = bpy.data.images.new(name, size, size, float_buffer=True, alpha=False)
        img.colorspace_settings.name = 'Linear Rec.709'
        low.data.materials.clear(); mat = bpy.data.materials.new('target'); mat.use_nodes = True
        node = mat.node_tree.nodes.new('ShaderNodeTexImage'); node.image = img; mat.node_tree.nodes.active = node
        low.data.materials.append(mat)
        low.hide_render = False
        bpy.ops.object.select_all(action='DESELECT'); high.select_set(True); low.select_set(True)
        bpy.context.view_layer.objects.active = low
        r = s.render.bake; r.use_selected_to_active = True; r.cage_extrusion = spec['long'] * .012; r.max_ray_distance = spec['long'] * .05; r.margin = 12
        got = {}
        # The light one must not stand in the light of the scan it takes its picture from.
        for key in ('visible_diffuse', 'visible_shadow', 'visible_glossy', 'visible_transmission'): setattr(low, key, False)
        for part, passes, samples in (('color', {'COLOR'}, 4), ('light', {'DIRECT', 'INDIRECT'}, a.samples)):
            s.cycles.samples = samples
            for x in ('color', 'direct', 'indirect'): setattr(r, f'use_pass_{x}', x.upper() in passes)
            bpy.ops.object.bake(type='DIFFUSE', pass_filter=passes)
            px = np.empty(size * size * 4, 'f4'); img.pixels.foreach_get(px)
            got[part] = px.reshape(size, size, 4)[::-1, :, :3].astype('f2')
        v0, f0 = mesh_of(low)
        less = low.modifiers.new('less', 'DECIMATE'); less.ratio = .22
        bpy.ops.object.modifier_apply(modifier='less')
        v1, f1 = mesh_of(low)
        np.savez(f'{out}/{name}.npz', color=got['color'], light=got['light'], v0=v0, f0=f0, v1=v1, f1=f1)
        print(name, len(f0), len(f1), 'box', v0[:, :3].min(0).round(1), v0[:, :3].max(0).round(1), round(time.time() - start), 's', flush=True)
        for o in (high, low): bpy.data.objects.remove(o)

main()
