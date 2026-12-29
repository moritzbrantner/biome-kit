"""Blender: a biome's land, lit by its sky and its sun. Looked at from the track's middle, or baked.

blender -b -P bake/scene.py -- <biome> look <out.png> [--turn 0] [--size 1600x600] [--samples 32]
blender -b -P bake/scene.py -- <biome> floor <out.npy>
blender -b -P bake/scene.py -- <biome> bake <out> [--samples 48] [--width 8192]"""
import argparse, json, math, os, sys, time
import bpy, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import BIOMES, WORK, HEIGHT, WIDTH
import materials

def args():
    a = argparse.ArgumentParser()
    a.add_argument('biome'); a.add_argument('mode'); a.add_argument('out')
    a.add_argument('--turn', type=float, default=0)
    a.add_argument('--pitch', type=float, default=4)
    a.add_argument('--fov', type=float, default=80)
    a.add_argument('--size', default='1600x600')
    a.add_argument('--samples', type=int, default=32)
    a.add_argument('--width', type=int, default=WIDTH)
    a.add_argument('--part', default='color,light')
    return a.parse_args(sys.argv[sys.argv.index('--') + 1:])

def empty():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.use_adaptive_sampling = True
    s.cycles.adaptive_threshold = .03
    s.cycles.max_bounces = 4
    s.cycles.diffuse_bounces = 3
    s.cycles.use_denoising = True
    s.cycles.denoiser = 'OPENIMAGEDENOISE'
    s.render.threads_mode = 'FIXED'
    s.render.threads = int(os.environ.get('BAKE_THREADS', '6'))
    s.view_settings.view_transform = 'Standard'
    return s

def image(name, array, space='Linear Rec.709'):
    """A float image in Blender, first row on top."""
    h, w = array.shape[:2]
    img = bpy.data.images.new(name, w, h, float_buffer=True, alpha=False)
    img.colorspace_settings.name = space
    rgba = np.ones((h, w, 4), 'f4')
    rgba[..., :3] = array[::-1]
    img.pixels.foreach_set(rgba.ravel())
    img.pack()
    return img

def light(scene, biome, ground=(.3, .2, .12)):
    """The sky without its sun, the sun as a lamp. Below the horizon lies the biome's ground."""
    sun = json.load(open(f'{WORK}/sky/{biome}.json'))
    sky = np.load(f'{WORK}/sky/{biome}.npy').astype('f4')
    sky = sky.reshape(2048, 2, 4096, 2, 3).mean((1, 3))
    level = np.array(sun['level_sun']) + np.array(sun['level_sky'])
    sky[1024:] = level / np.pi * np.array(ground)
    w = bpy.data.worlds.new('sky')
    scene.world = w
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    n.clear()
    env = n.new('ShaderNodeTexEnvironment')
    env.image = image('sky', sky)
    # Turned so that the picture's first column is north, +y.
    turn = n.new('ShaderNodeMapping'); turn.inputs['Rotation'].default_value[2] = math.pi / 2
    way = n.new('ShaderNodeTexCoord')
    back = n.new('ShaderNodeBackground'); out = n.new('ShaderNodeOutputWorld')
    l.new(way.outputs['Generated'], turn.inputs['Vector']); l.new(turn.outputs['Vector'], env.inputs['Vector'])
    l.new(env.outputs['Color'], back.inputs['Color']); l.new(back.outputs['Background'], out.inputs['Surface'])
    w.cycles.sampling_method = 'MANUAL'; w.cycles.sample_map_resolution = 1024
    lamp = bpy.data.lights.new('sun', 'SUN')
    e = np.array(sun['irradiance'])
    lamp.energy = float(e.max()); lamp.color = (e / e.max()).tolist()
    lamp.angle = math.radians(.6)
    o = bpy.data.objects.new('sun', lamp)
    az, el = math.radians(sun['azimuth']), math.radians(sun['elevation'])
    # Towards the sun: x east, y north, z up.
    o.rotation_mode = 'QUATERNION'
    from mathutils import Vector
    to = Vector((math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)))
    o.rotation_quaternion = to.to_track_quat('Z', 'Y')
    scene.collection.objects.link(o)
    return sun

def land(scene, biome):
    d = np.load(f'{WORK}/land/{biome}-dense.npz')
    pos, uv = d['pos'], d['uv']
    rows, cols = pos.shape[:2]
    co = np.stack([pos[..., 0], -pos[..., 2], pos[..., 1]], -1).reshape(-1, 3).astype('f4')
    index = np.arange(rows * cols, dtype='i4').reshape(rows, cols)
    quads = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1).reshape(-1, 4)
    # Azimuth runs clockwise seen from above: this way round the quads look up.
    me = bpy.data.meshes.new('land')
    me.vertices.add(len(co)); me.vertices.foreach_set('co', co.ravel())
    me.loops.add(quads.size); me.loops.foreach_set('vertex_index', quads.ravel())
    me.polygons.add(len(quads))
    me.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype='i4'))
    me.update(calc_edges=True)
    # The bake lights the side a face looks to: downwards it would be the light from under the horizon.
    assert me.polygons[0].normal.z > 0
    me.polygons.foreach_set('use_smooth', np.ones(len(quads), bool))
    layer = me.uv_layers.new(name='ring')
    flat = uv.reshape(-1, 2)[quads.ravel()].copy()
    flat[:, 1] = 1 - flat[:, 1]
    layer.data.foreach_set('uv', flat.ravel())
    for key in ('slope', 'hollow'):
        at = me.attributes.new(key, 'FLOAT', 'POINT'); at.data.foreach_set('value', d[key].ravel())
    o = bpy.data.objects.new('land', me)
    scene.collection.objects.link(o)
    o.data.materials.append(materials.LAND[biome]())
    return o

def floor(s, a):
    """The colour of the level ground in the middle, for the sheet the live light falls on."""
    half = BIOMES[a.biome]['flat'] * .92
    me = bpy.data.meshes.new('floor')
    me.from_pydata([(-half, -half, 0), (half, -half, 0), (half, half, 0), (-half, half, 0)], [], [(0, 1, 2, 3)])
    layer = me.uv_layers.new(name='all'); layer.data.foreach_set('uv', [0, 0, 1, 0, 1, 1, 0, 1])
    o = bpy.data.objects.new('floor', me); s.collection.objects.link(o)
    me.materials.append(materials.FLOOR[a.biome]())
    img = bpy.data.images.new('bake', 1024, 1024, float_buffer=True, alpha=False)
    img.colorspace_settings.name = 'Linear Rec.709'
    tree = me.materials[0].node_tree
    node = tree.nodes.new('ShaderNodeTexImage'); node.image = img; tree.nodes.active = node
    bpy.context.view_layer.objects.active = o; o.select_set(True)
    s.cycles.samples = 4; r = s.render.bake
    r.use_pass_color, r.use_pass_direct, r.use_pass_indirect = True, False, False
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'})
    px = np.empty(1024 * 1024 * 4, 'f4'); img.pixels.foreach_get(px)
    np.save(a.out, px.reshape(1024, 1024, 4)[::-1, :, :3].astype('f2'))

def main():
    a = args()
    start = time.time()
    s = empty()
    sun = light(s, a.biome, materials.GROUND[a.biome])
    if a.mode == 'floor':
        return floor(s, a)
    o = land(s, a.biome)
    s.cycles.samples = a.samples
    print('ready', round(time.time() - start), flush=True)
    if a.mode == 'look':
        me = bpy.data.meshes.new('plain')
        q = 20000; level = 0 if BIOMES[a.biome].get('water') else -.4
        me.from_pydata([(-q, -q, level), (q, -q, level), (q, q, level), (-q, q, level)], [], [(0, 1, 2, 3)])
        plain = bpy.data.objects.new('plain', me); s.collection.objects.link(plain)
        me.materials.append(materials.FLOOR[a.biome]())
        cam = bpy.data.cameras.new('eye'); cam.clip_end = 1e5; cam.angle = math.radians(a.fov)
        c = bpy.data.objects.new('eye', cam); s.collection.objects.link(c); s.camera = c
        c.location = (0, 0, 14)
        c.rotation_euler = (math.radians(90 + a.pitch), 0, -math.radians(a.turn))
        if a.fov >= 360:
            # All around, from a little below the horizon to 32 degrees above it.
            cam.type = 'PANO'; cam.panorama_type = 'EQUIRECTANGULAR'
            cam.latitude_min, cam.latitude_max = math.radians(-8), math.radians(32)
            c.rotation_euler[0] = math.radians(90)
        w, h = map(int, a.size.split('x'))
        s.render.resolution_x, s.render.resolution_y = w, h
        s.view_settings.exposure = math.log2(sun['exposure'])
        s.view_settings.view_transform = 'AgX'
        s.render.filepath = os.path.abspath(a.out)
        bpy.ops.render.render(write_still=True)
    else:
        w, h = a.width, a.width * HEIGHT // WIDTH
        if BIOMES[a.biome].get('water'):
            q = 20000; me = bpy.data.meshes.new('water')
            me.from_pydata([(-q, -q, 0), (q, -q, 0), (q, q, 0), (-q, q, 0)], [], [(0, 1, 2, 3)])
            me.materials.append(materials.water()); s.collection.objects.link(bpy.data.objects.new('water', me))
        target = bpy.data.images.new('bake', w, h, float_buffer=True, alpha=False)
        target.colorspace_settings.name = 'Linear Rec.709'
        for m in o.data.materials:
            node = m.node_tree.nodes.new('ShaderNodeTexImage'); node.image = target
            m.node_tree.nodes.active = node
        bpy.context.view_layer.objects.active = o; o.select_set(True)
        s.render.bake.margin = 8
        s.render.bake.use_clear = True
        # What it is and how it is lit apart: only the light is noisy, and only it is smoothed.
        for part, passes, samples in (('color', {'COLOR'}, 4), ('light', {'DIRECT', 'INDIRECT'}, a.samples)):
            if part not in a.part.split(','): continue
            s.cycles.samples = samples
            for p in ('color', 'direct', 'indirect'):
                setattr(s.render.bake, f'use_pass_{p}', p.upper() in passes)
            bpy.ops.object.bake(type='DIFFUSE', pass_filter=passes)
            px = np.empty(w * h * 4, 'f4'); target.pixels.foreach_get(px)
            np.save(f'{a.out}-{part}.npy', px.reshape(h, w, 4)[::-1, :, :3].astype('f2'))
            print(part, round(time.time() - start), flush=True)
    print('done', round(time.time() - start), flush=True)

if __name__ == '__main__':
    main()
