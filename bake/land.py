"""Makes a biome's land from elevation data: a ring around the track, dense for the bake and light
for the game, both with the same picture coordinates.

The ring is a grid over azimuth and ln(distance), so everything is as fine as it is seen from the
middle. Its picture runs once around; across, a cliff gets the room it takes up in the view and level
ground a quarter of its own. Writes work/land/<biome>-dense.npz and -light.npz.

x is east, y up, z south, in metres about the track's middle."""
import os, sys, time
import cv2, numpy as np, tifffile
import fast_simplification
from scipy import ndimage as nd
from common import BIOMES, WORK, COLUMNS, ROWS

def noise(shape, cell, seed, octaves=4, gain=.5):
    """Smooth noise about 0, one in amplitude, on a sheet; `cell` in pixels."""
    rng = np.random.default_rng(seed)
    out, amp, total = np.zeros(shape, 'f4'), 1.0, 0.0
    for o in range(octaves):
        n = [max(2, int(np.ceil(s / cell)) + 3) for s in shape]
        g = rng.standard_normal(n).astype('f4')
        yy, xx = np.meshgrid(np.arange(shape[0], dtype='f4') / cell + 1, np.arange(shape[1], dtype='f4') / cell + 1, indexing='ij')
        out += amp * cv2.remap(g, xx, yy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
        total += amp * amp
        amp *= gain
        cell /= 2
        if cell < 1.5: break
    return out / np.sqrt(total)

def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)

def elevation(b):
    """The heights as a sheet of equal pixels, the size of a pixel (after scaling) and the middle."""
    name, km = b['dem']
    p = f'{WORK}/dem/{name}'
    h = (np.load(p) if p.endswith('npy') else tifffile.imread(p)).astype('f4')
    h[h < -500] = 0
    size = 4096
    if h.shape[0] != size:
        h = cv2.resize(h, (size, size), interpolation=cv2.INTER_CUBIC)
    px = km * 1000 / size
    if b['floor'] == 'low':
        # What the hills stand on: the lowest ground around, smoothed.
        small = cv2.resize(h, (512, 512), interpolation=cv2.INTER_AREA)
        k = int(1300 / (px * 8))
        disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
        low = cv2.GaussianBlur(cv2.erode(cv2.GaussianBlur(small, (0, 0), 3), disc), (0, 0), k / 1.6, borderType=cv2.BORDER_REPLICATE)
        h = h - cv2.resize(low, (size, size), interpolation=cv2.INTER_CUBIC)
    return (h * b['scale'] * b.get('tall', 1)).astype('f4'), px * b['scale'], (b['middle'][0] * 1000 / px * 1.0, b['middle'][1] * 1000 / px)

def walls(h, px, reach, least):
    """Makes steep places stand upright: what ten metres of elevation data smeared over `reach`
    metres becomes a wall, with the flat above it and the slope below."""
    k = 2 * int(round(reach / px / 2)) + 1
    disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    low = cv2.GaussianBlur(cv2.erode(h, disc), (0, 0), k / 6)
    high = cv2.GaussianBlur(cv2.dilate(h, disc), (0, 0), k / 6)
    drop = high - low
    t = np.clip((h - low) / np.maximum(drop, 1), 0, 1)
    steep = smooth(least, least * 1.8, drop / reach)
    return h + steep * drop * (smooth(.3, .62, t) - t)

def canyon(h, px):
    """Steps in the slopes and flutes in the walls that ten metres of elevation data do not show."""
    s = h.shape
    h = walls(h, px, 75, .9)
    # Flutes: the edge of a wall is pushed in and out along itself.
    wx, wy = ((noise(s, 26 / px, seed, 3, .6) * 7 / px).astype('f4') for seed in (1, 2))
    yy, xx = np.meshgrid(np.arange(s[0], dtype='f4'), np.arange(s[1], dtype='f4'), indexing='ij')
    h = cv2.remap(h, xx + wx, yy + wy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    gy, gx = np.gradient(cv2.GaussianBlur(h, (0, 0), 1), px)
    slope = np.hypot(gx, gy)
    steep = smooth(.35, .8, slope)
    # Hard beds stand out, soft ones wear back.
    t = h + 5 * noise(s, 300 / px, 5, 3)
    step = 17.0
    f = t / step - np.floor(t / step)
    h = h + steep * step * .55 * (smooth(.25, .75, f) - f)
    h = h + noise(s, 60 / px, 7, 5, .55) * (1.0 + 2.2 * smooth(.1, .5, slope))
    return h

def snow(h, px):
    s = h.shape
    wx, wy = ((noise(s, 120 / px, seed, 5, .6) * 16 / px).astype('f4') for seed in (1, 2))
    yy, xx = np.meshgrid(np.arange(s[0], dtype='f4'), np.arange(s[1], dtype='f4'), indexing='ij')
    h = np.where(h > .5, cv2.remap(h, xx + wx, yy + wy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), h)
    gy, gx = np.gradient(cv2.GaussianBlur(h, (0, 0), 1.5), px)
    slope = np.hypot(gx, gy)
    rough = 1 - 2 * np.abs(noise(s, 170 / px, 3, 6, .56))
    h = h + rough * 22 * smooth(.35, 1.0, slope) * smooth(8, 90, h)
    return h + noise(s, 90 / px, 9, 4) * 1.5 * smooth(5, 60, h)

def sea(h, px):
    """Cliffs where the hills meet the water, coves between them, and the ground falling away below."""
    s = h.shape
    wx, wy = ((noise(s, 90 / px, seed, 5, .6) * 14 / px).astype('f4') for seed in (1, 2))
    yy, xx = np.meshgrid(np.arange(s[0], dtype='f4'), np.arange(s[1], dtype='f4'), indexing='ij')
    h = cv2.remap(h, xx + wx, yy + wy, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    dry = (h > 1.2).astype('u1')
    # Not the smallest scraps of land.
    dry = cv2.morphologyEx(dry, cv2.MORPH_OPEN, np.ones((3, 3), 'u1'))
    inland = cv2.distanceTransform(dry, cv2.DIST_L2, 5) * px
    out = cv2.distanceTransform(1 - dry, cv2.DIST_L2, 5) * px
    # Beaches in some places, rock up to forty metres in others.
    wild = smooth(-.7, .9, noise(s, 420 / px, 4, 3))
    edge = smooth(0, 26, inland)
    cliff = edge * (2 + 30 * wild)
    gy, gx = np.gradient(cv2.GaussianBlur(h, (0, 0), 2), px)
    slope = np.hypot(gx, gy)
    rough = 1 - 2 * np.abs(noise(s, 110 / px, 3, 6, .58))
    up = np.maximum(h, 0) + cliff + edge * rough * (3 + 12 * smooth(.2, .8, slope)) + edge * noise(s, 26 / px, 8, 3) * 1.6
    return np.where(dry > 0, np.maximum(up, .4), -.4 - 14 * smooth(0, 90, out))

SHAPES = {'sea': sea, 'canyon': canyon, 'snow': snow}

def main(name):
    b = BIOMES[name]
    start = time.time()
    h, px, middle = elevation(b)
    h = SHAPES[name](h, px).astype('f4')
    near, far = b['flat'] * .72, b['far']
    th = np.arange(COLUMNS + 1) / COLUMNS * 2 * np.pi
    u = np.linspace(np.log(near), np.log(far), ROWS)
    r = np.exp(u)[:, None]
    x, z = (r * np.sin(th)).astype('f4'), (-r * np.cos(th)).astype('f4')
    # Averaged over what a cell of the grid covers, so that the far end is not a comb.
    levels = [h]
    y = np.zeros_like(x)
    cell = r * 2 * np.pi / COLUMNS / px
    for i, sigma in enumerate([0, .8, 1.6, 3.2]):
        sheet = h if sigma == 0 else cv2.GaussianBlur(h, (0, 0), sigma)
        got = cv2.remap(sheet, x / px + middle[0], z / px + middle[1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        want = np.clip(np.log2(np.maximum(cell, .5)) + 1, 0, 3)
        y += got * np.clip(1 - np.abs(want - i), 0, 1)
    # Level where the track is, and falling away behind the last ridge.
    if b.get('water'): y = np.where(r < b['flat'], np.minimum(y, -8), y)
    else: y = y * smooth(b['flat'], b['flat'] * 1.45, r)
    y[-1] = np.minimum(y[-1], -40)
    y = y.astype('f4')
    # Pictures: room for what is seen.
    du = u[1] - u[0]
    dy = np.gradient(y, axis=0) / r / du
    outward = np.where(dy > 0, dy, dy * .35)
    way = np.sqrt((.24 * np.ones_like(dy)) ** 2 + outward ** 2)
    way = nd.maximum_filter(way, size=(3, 41), mode=('nearest', 'wrap'))
    way = nd.gaussian_filter1d(nd.gaussian_filter1d(way, 14, axis=1, mode='wrap'), 2, axis=0)
    way[:, -1] = way[:, 0]
    v = np.cumsum(way, axis=0)
    total = v[-1] * du
    v = (v - v[0]) / (v[-1] - v[0])
    uv = np.stack([np.broadcast_to(np.linspace(0, 1, COLUMNS + 1), v.shape), v], -1).astype('f4')
    print(name, 'rows wanted', float(total.max() * 8192 / 2 / np.pi), 'height', float(y.max()), 'steepest view', float(np.degrees(np.arctan((y / r).max()))))
    # What the colours need: how steep, how hollow.
    gx = np.gradient(y, axis=1) / (r * 2 * np.pi / COLUMNS)
    slope = np.hypot(gx, dy)
    hollow = (nd.gaussian_filter(y, 6, mode=('nearest', 'wrap')) - y) / (r * .012)
    pos = np.stack([x, y, z], -1)
    os.makedirs(f'{WORK}/land', exist_ok=True)
    np.savez(f'{WORK}/land/{name}-dense.npz', pos=pos, uv=uv, slope=slope.astype('f4'), hollow=hollow.astype('f4'))
    # The light one: made simpler as it is seen, in azimuth, ln(distance) and height by distance.
    t2 = th * 1.0
    seen = np.stack([np.broadcast_to(t2, y.shape), np.broadcast_to(u[:, None] * .5, y.shape), y / r], -1).astype('f4')
    index = np.arange((COLUMNS + 1) * ROWS).reshape(ROWS, COLUMNS + 1)
    a, bb, c, d = index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]
    faces = np.concatenate([np.stack([a, bb, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
    count = b.get('triangles', 60_000)
    points, tris = fast_simplification.simplify(seen.reshape(-1, 3), faces, target_count=count, agg=4)
    pt, pu, ph = points[:, 0], points[:, 1] / .5, points[:, 2]
    pt = np.clip(pt, 0, 2 * np.pi)
    pr = np.exp(pu)
    lpos = np.stack([pr * np.sin(pt), ph * pr, -pr * np.cos(pt)], -1).astype('f4')
    at = [(pu - u[0]) / du, pt / (2 * np.pi) * COLUMNS]
    lv = nd.map_coordinates(v, at, order=1, mode='nearest')
    luv = np.stack([pt / (2 * np.pi), lv], -1).astype('f4')
    np.savez(f'{WORK}/land/{name}-light.npz', pos=lpos, uv=luv, faces=tris.astype('i4'))
    print(name, 'light', len(lpos), len(tris), f'{time.time() - start:.0f} s')

for name in sys.argv[1:]:
    main(name)
