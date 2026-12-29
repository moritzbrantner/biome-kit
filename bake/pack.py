"""Puts a biome into one plain glTF file: work/out/<biome>.glb.

Nodes: `land` (the ring), `seam` (its inner rim, which fades over the live ground), `sky` (a dome of
radius 1), `ground` (what the live light falls on), and `near.<piece>` with `near.<piece>.far`. The
light, the seams' colours and the sizes are in the scene's `extras`; the environment's cubes
(RGB9E5: the diffuse one, then the specular one's levels, six faces each) are the buffer view that
`extras.environment.view` names. A picture's white is `extras.<picture>.most` times white."""
import json, os, struct, sys
import cv2, numpy as np
from common import BIOMES, WORK
from finish import calm, elevation, srgb, LOW, BEND
import look

class Glb:
    def __init__(self, extras):
        self.bin = bytearray()
        self.json = dict(asset=dict(version='2.0', generator='biome-kit', copyright='CC0 1.0'), scene=0,
                         scenes=[dict(nodes=[], extras=extras)], nodes=[], meshes=[], accessors=[], bufferViews=[],
                         images=[], textures=[], samplers=[dict(magFilter=9729, minFilter=9987, wrapS=10497, wrapT=33071), dict(magFilter=9729, minFilter=9987)],
                         materials=[], extensionsUsed=['KHR_materials_unlit'])

    def view(self, data, target=None):
        while len(self.bin) % 4: self.bin.append(0)
        v = dict(buffer=0, byteOffset=len(self.bin), byteLength=len(data))
        if target: v['target'] = target
        self.bin += data
        self.json['bufferViews'].append(v)
        return len(self.json['bufferViews']) - 1

    def accessor(self, a, kind, target, normalized=False):
        a = np.ascontiguousarray(a)
        types = {np.dtype('f4'): 5126, np.dtype('u4'): 5125, np.dtype('u2'): 5123, np.dtype('u1'): 5121}
        c = dict(bufferView=self.view(a.tobytes(), target), componentType=types[a.dtype], count=len(a), type=kind)
        if normalized: c['normalized'] = True
        if kind == 'VEC3' and a.dtype == np.dtype('f4'): c |= dict(min=a.min(0).tolist(), max=a.max(0).tolist())
        self.json['accessors'].append(c)
        return len(self.json['accessors']) - 1

    def picture(self, path, sampler=0):
        self.json['images'].append(dict(mimeType='image/jpeg', bufferView=self.view(open(path, 'rb').read())))
        self.json['textures'].append(dict(source=len(self.json['images']) - 1, sampler=sampler))
        return len(self.json['textures']) - 1

    def material(self, name, color, normal=None, unlit=True, blend=False):
        m = dict(name=name, pbrMetallicRoughness=dict(baseColorTexture=dict(index=color), metallicFactor=0, roughnessFactor=.95))
        if unlit: m['extensions'] = dict(KHR_materials_unlit={})
        if normal is not None: m['normalTexture'] = dict(index=normal)
        if blend: m['alphaMode'] = 'BLEND'
        self.json['materials'].append(m)
        return len(self.json['materials']) - 1

    def node(self, name, pos, uv, tris, material, colors=None):
        tris = np.asarray(tris).ravel()
        index = tris.astype('u2') if len(pos) < 65535 else tris.astype('u4')
        at = dict(POSITION=self.accessor(pos.astype('f4'), 'VEC3', 34962), TEXCOORD_0=self.accessor(uv.astype('f4'), 'VEC2', 34962))
        if colors is not None: at['COLOR_0'] = self.accessor(colors, 'VEC4', 34962, True)
        self.json['meshes'].append(dict(name=name, primitives=[dict(attributes=at, indices=self.accessor(index, 'SCALAR', 34963), material=material)]))
        self.json['nodes'].append(dict(name=name, mesh=len(self.json['meshes']) - 1))
        self.json['scenes'][0]['nodes'].append(len(self.json['nodes']) - 1)

    def save(self, path):
        while len(self.bin) % 4: self.bin.append(0)
        self.json['buffers'] = [dict(byteLength=len(self.bin))]
        text = json.dumps({k: v for k, v in self.json.items() if v != []}, separators=(',', ':')).encode()
        text += b' ' * (-len(text) % 4)
        with open(path, 'wb') as f:
            f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(text) + len(self.bin)))
            f.write(struct.pack('<II', len(text), 0x4E4F534A) + text)
            f.write(struct.pack('<II', len(self.bin), 0x004E4942) + self.bin)
        print(os.path.basename(path), round(os.path.getsize(path) / 1e6, 2), 'MB')

def grid(rows, cols):
    i = np.arange(rows * cols).reshape(rows, cols)
    return i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()

def dome():
    """Seen from inside, x east, z south; the picture begins in the north and runs over the east."""
    cols, rows = 96, 40
    v = np.linspace(0, 1, rows + 1); az = np.linspace(0, 2 * np.pi, cols + 1)
    el = np.radians(elevation(v))[:, None]
    p = np.stack([np.cos(el) * np.sin(az), np.broadcast_to(np.sin(el), (rows + 1, cols + 1)), -np.cos(el) * np.cos(az)], -1).reshape(-1, 3)
    uv = np.stack(np.broadcast_arrays(az / (2 * np.pi), 1 - v[:, None]), -1).reshape(-1, 2)
    a, b, c, d = grid(rows + 1, cols + 1)
    return p, uv, np.concatenate([np.stack([a, b, c], -1), np.stack([a, c, d], -1)])

def main(name):
    b = BIOMES[name]
    out = f'{WORK}/out/{name}'
    info = json.load(open(f'{out}/biome.json'))
    g = Glb(info)
    env = open(f'{out}/environment.bin', 'rb').read()
    info['environment']['view'] = g.view(env)
    p, uv, t = dome()
    sky = g.picture(f'{out}/sky.jpg')
    g.node('sky', p, uv, t, g.material('sky', sky))
    if b.get('dem'):
        flat = b['flat']
        l = np.load(f'{WORK}/land/{name}-light.npz')
        pos, uv, tris = l['pos'], l['uv'], l['faces']
        # Up is where a triangle that lies has to look.
        n = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
        if n[:, 1].sum() < 0: tris = tris[:, ::-1]
        land = g.picture(f'{out}/land.jpg')
        r = np.hypot(pos[:, 0], pos[:, 2])
        inner = (r[tris].max(1) < flat * .86)
        if b.get('water'): inner |= pos[tris, 1].max(1) < -1
        # What reaches in under the live ground lies below it.
        pos = pos.copy(); pos[r < flat * .86, 1] -= 1
        used, new = np.unique(tris[~inner], return_inverse=True)
        g.node('land', pos[used], uv[used], new.reshape(-1, 3), g.material('land', land))
        info['flat'] = flat
        info['reach'] = b['far']
        if b.get('water'): haze(b, g, sky)
        else: ground(name, b, g, info, out, land)
    near_pieces(name, g, info, out)
    plants(name, g, info, out)
    g.save(f'{WORK}/out/{name}.glb')

def haze(b, g, sky):
    """The air over the water: a ring that takes on the colour of the sky behind it."""
    ring = np.geomspace(b['flat'] * .6, 58_000, 24); cols = 96; az = np.linspace(0, 2 * np.pi, cols + 1)
    p = np.stack([ring[:, None] * np.sin(az), np.zeros((24, cols + 1)), -ring[:, None] * np.cos(az)], -1).reshape(-1, 3)
    row = 1 - np.interp(1.0, elevation(np.linspace(0, 1, 2000)), np.linspace(0, 1, 2000))
    uv = np.stack(np.broadcast_arrays(az / (2 * np.pi), np.full((24, 1), row)), -1).reshape(-1, 2)
    alpha = 1 - np.exp(-(np.maximum(ring - ring[0], 0) / 4500) ** 1.5)
    color = np.full((24, cols + 1, 4), 255, 'u1'); color[..., 3] = (alpha * 255).round()[:, None]
    a, bb, c, e = grid(24, cols + 1)
    tris = np.concatenate([np.stack([a, bb, c], -1), np.stack([a, c, e], -1)])[:, ::-1]
    g.node('haze', p, uv, tris, g.material('haze', sky, blend=True), color.reshape(-1, 4))

def ground(name, b, g, info, out, land):
    """The live ground, and the rim of the picture that fades over it."""
    flat = b['flat']
    d = np.load(f'{WORK}/land/{name}-dense.npz')
    rr = np.hypot(d['pos'][..., 0], d['pos'][..., 2])
    near, far = flat * .725, flat * .90
    rows, cols = 10, 192
    ring = np.linspace(near, far, rows); az = np.linspace(0, 2 * np.pi, cols + 1)
    vv = np.stack([np.interp(ring, rr[:, int(round(c * (rr.shape[1] - 1) / cols))], d['uv'][:, int(round(c * (rr.shape[1] - 1) / cols)), 1]) for c in range(cols + 1)], 1)
    yy = np.linspace(.04, .10, rows)[:, None] * np.ones(cols + 1)
    sp = np.stack([ring[:, None] * np.sin(az), yy, -ring[:, None] * np.cos(az)], -1).reshape(-1, 3)
    suv = np.stack([np.broadcast_to(az / (2 * np.pi), vv.shape), vv], -1).reshape(-1, 2)
    a, bb, c, e = grid(rows, cols + 1)
    alpha = np.clip((ring - near) / (flat * .85 - near), 0, 1); alpha = alpha * alpha * (3 - 2 * alpha)
    color = np.full((rows, cols + 1, 4), 255, 'u1'); color[..., 3] = (alpha * 255).round()[:, None]
    st = np.concatenate([np.stack([a, bb, c], -1), np.stack([a, c, e], -1)])[:, ::-1]
    g.node('seam', sp, suv, st, g.material('seam', land, blend=True), color.reshape(-1, 4))
    # The live ground: a sheet of eight-metre squares coloured like the baked ground beside it.
    macro = np.load(f'{WORK}/baked/{name}-floor.npy').astype('f4')
    half = flat * .92; n = int(half * 2 / 9)
    s = np.linspace(-half, half, n + 1)
    x, z = np.meshgrid(s, s)
    at = ((np.stack([x, z], -1) / half + 1) / 2 * macro.shape[0] - .5).astype('f4')
    c = cv2.remap(cv2.GaussianBlur(macro, (0, 0), macro.shape[0] / n / 1.2), at[..., 0], at[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    most = float(np.percentile(c, 99.8)); info['ground_most'] = most
    a, bb, cc, dd = grid(n + 1, n + 1)
    mid = lambda k: np.hypot(x.ravel()[k], z.ravel()[k])
    keep = np.minimum(np.minimum(mid(a), mid(bb)), np.minimum(mid(cc), mid(dd))) < flat * .90
    tr = np.concatenate([np.stack([a, dd, cc], -1)[keep], np.stack([a, cc, bb], -1)[keep]])
    used, new = np.unique(tr, return_inverse=True)
    col = np.concatenate([(np.clip(c / most, 0, 1) * 255).round(), np.full((*c.shape[:2], 1), 255)], -1).reshape(-1, 4).astype('u1')
    gp = np.stack([x, np.zeros_like(x), z], -1).reshape(-1, 3)
    tile = b['tile']; info['tile'] = tile['metres']
    color, normal, mean = tiles(name, tile, out)
    info['tile_mean'] = mean
    g.node('ground', gp[used], gp[used][:, [0, 2]] / tile['metres'], new.reshape(-1, 3),
           g.material('ground', g.picture(color, 1), g.picture(normal, 1), unlit=False), col[used])

def tiles(name, tile, out):
    """The ground's repeating photograph, grey and even enough to be coloured by the sheet."""
    import glob
    im = cv2.imread(glob.glob(f'{WORK}/tex/{tile["of"]}_Diffuse.*')[0])[..., ::-1]
    size = tile.get('size', 1024)
    im = cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA).astype('f4') / 255
    lin = np.where(im < .04045, im / 12.92, ((im + .055) / 1.055) ** 2.4)
    mean = lin.mean((0, 1))
    grey = lin @ np.array([.2126, .7152, .0722], 'f4')
    v = np.clip(grey / grey.mean(), .2, 3)[..., None] * .5 + (lin / mean) * .5
    v = v ** tile.get('contrast', 1.0); v /= v.mean((0, 1))
    most = float(np.percentile(v, 99.7))
    cv2.imwrite(f'{out}/ground.jpg', (srgb(v / most) * 255).round().astype('u1')[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 82])
    nor = cv2.resize(cv2.imread(glob.glob(f'{WORK}/tex/{tile["of"]}_nor_gl.*')[0]), (size, size), interpolation=cv2.INTER_AREA)
    cv2.imwrite(f'{out}/ground-normal.jpg', nor, [cv2.IMWRITE_JPEG_QUALITY, 78, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
    return f'{out}/ground.jpg', f'{out}/ground-normal.jpg', 1 / most

def near_pieces(name, g, info, out):
    from pieces import NEAR
    specs = {k: v for k, v in NEAR.get(name, {}).items() if os.path.exists(f'{WORK}/near/{name}/{k}.npz')}
    if not specs: return
    E = json.load(open(f'{WORK}/sky/{name}.json'))['exposure']
    # One sheet for all: rows of 4096.
    x = y = row = 0; places = {}
    for k, s in sorted(specs.items(), key=lambda i: -i[1]['size']):
        if x + s['size'] > 4096: x, y, row = 0, y + row, 0
        places[k] = (x, y); x += s['size']; row = max(row, s['size'])
    high = y + row; high = 1 << int(np.ceil(np.log2(high)))
    sheet = np.zeros((high, 4096, 3), 'f4')
    info['near'] = {}
    parts = []
    for k, (x, y) in places.items():
        d = np.load(f'{WORK}/near/{name}/{k}.npz'); size = specs[k]['size']
        color = d['color'].astype('f4'); im = color * calm(d['light'].astype('f4'), 5) * E
        if im.shape[0] != size: im = cv2.resize(im, (size, size), interpolation=cv2.INTER_LINEAR)
        sheet[y:y + size, x:x + size] = im
        place = lambda v: np.stack([(v[:, 3] * size + x) / 4096, (v[:, 4] * size + y) / high], -1)
        parts.append((k, d, place(d['v0']), place(d['v1'])))
        lo, hi = d['v0'][:, :3].min(0), d['v0'][:, :3].max(0)
        info['near'][k] = dict(radius=float(np.hypot(*np.abs(d['v0'][:, [0, 2]]).max(0))), height=float(hi[1]))
    lit = sheet[sheet.sum(-1) > 0]
    most = float(np.percentile(lit, 99.9)); info['near_most'] = most
    v = np.clip(srgb(sheet / most) * 255, 0, 255).round().astype('u1')
    cv2.imwrite(f'{out}/near.jpg', v[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 80, cv2.IMWRITE_JPEG_OPTIMIZE, 1])
    print('near', sheet.shape, round(os.path.getsize(f'{out}/near.jpg') / 1e6, 2), 'MB')
    m = g.material('near', g.picture(f'{out}/near.jpg'))
    for k, d, u0, u1 in parts:
        g.node(f'near.{k}', d['v0'][:, :3], u0, d['f0'], m)
        g.node(f'near.{k}.far', d['v1'][:, :3], u1, d['f1'], m)

def plants(name, g, info, out):
    """Flat pictures of plants: one JPEG with what they look like, one with coverage and depth."""
    from pieces import PLANTS
    E = json.load(open(f'{WORK}/sky/{name}.json'))['exposure']
    info['plants'] = {}
    for k in PLANTS.get(name, {}):
        path = f'{WORK}/plants/{name}/{k}.npz'
        if not os.path.exists(path): continue
        d = np.load(path); c = d['color'].astype('f4'); a = np.clip(c[..., 3], 0, 1); rgb = c[..., :3] * E
        # Colour grows out over the edge, so that what is filtered there is not black.
        weight = (a > .3).astype('f4'); fill = np.zeros_like(rgb); left = np.ones_like(a)
        for sigma in (0, 1.2, 3, 9):
            w = weight if sigma == 0 else cv2.GaussianBlur(weight, (0, 0), sigma)
            v = rgb * weight[..., None] if sigma == 0 else cv2.GaussianBlur(rgb * weight[..., None], (0, 0), sigma)
            there = (left > 0) & (w > 1e-3)
            fill[there] = (v / np.maximum(w, 1e-3)[..., None])[there]; left[there] = 0
        most = float(np.percentile(fill[a > .5], 99.7))
        color = (srgb(fill / most) * 255).round().astype('u1')
        mask = np.stack([np.zeros_like(a), d['depth'].astype('f4'), a], -1)
        cv2.imwrite(f'{out}/{k}.jpg', color[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 82, cv2.IMWRITE_JPEG_OPTIMIZE, 1])
        # Coverage in red, depth in green.
        cv2.imwrite(f'{out}/{k}-mask.jpg', (mask * 255).round().astype('u1'), [cv2.IMWRITE_JPEG_QUALITY, 66, cv2.IMWRITE_JPEG_OPTIMIZE, 1, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_444])
        at = []; grown = PLANTS[name][k].get('grown', 1)
        for f in (f'{out}/{k}.jpg', f'{out}/{k}-mask.jpg'):
            g.json['images'].append(dict(mimeType='image/jpeg', bufferView=g.view(open(f, 'rb').read()))); at.append(len(g.json['images']) - 1)
        info['plants'][k] = dict(centre=(d['centre'] * grown).tolist(), radius=float(d['radius']) * grown, frames=8, most=most, color=at[0], mask=at[1])

if __name__ == '__main__':
    for name in sys.argv[1:]:
        main(name)
