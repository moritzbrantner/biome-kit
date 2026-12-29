"""Turns the bakes into the pictures the game shows: exposed, seen through the air, eight bits.

Writes work/out/<biome>/{land,sky}.jpg, the environment's cubes and biome.json."""
import json, os, struct, sys
import cv2, numpy as np
from common import BIOMES, WORK
import look

AIR = {'sea': 26_000, 'canyon': 30_000, 'snow': 34_000}

def srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= .0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - .055)

def write(path, linear, most, quality):
    """An sRGB JPEG of linear light, 1 being `most`; a little noise against bands in the sky."""
    rng = np.random.default_rng(1)
    v = srgb(linear / most) * 255 + rng.uniform(-.5, .5, linear.shape)
    ok = cv2.imwrite(path, np.clip(np.round(v), 0, 255).astype('u1')[..., ::-1],
                     [cv2.IMWRITE_JPEG_QUALITY, quality, cv2.IMWRITE_JPEG_PROGRESSIVE, 1, cv2.IMWRITE_JPEG_OPTIMIZE, 1])
    assert ok
    print(os.path.basename(path), linear.shape[1::-1], round(os.path.getsize(path) / 1e6, 2), 'MB')

# The sky's picture: rows from below the horizon up to the zenith, closer together where one looks.
LOW, BEND, ROWS = -6.0, 26.0, 1024
def elevation(v):
    """Degrees over the horizon at v = 0 (the lowest row) to 1."""
    return np.where(v < .7, LOW + (BEND - LOW) * v / .7, BEND + (90 - BEND) * (np.maximum(v - .7, 0) / .3) ** 1.35)

def calm(light, size):
    """The light without its noise: smoothed where it hardly changes, left alone at its edges."""
    tone = np.log(np.maximum(light, 1e-3))
    return np.exp(cv2.bilateralFilter(tone, size, .35, size / 3.2))

def grown(land):
    """The shores' colours carried out over the dark sea floor, so that no filtered shore has a black rim."""
    there = cv2.erode((land.sum(-1) > .05).astype('u1'), np.ones((3, 3), 'u1')).astype('f4')
    full = land * there[..., None]; left = there < .5
    for sigma in (1.5, 4, 12, 40, 160):
        w = cv2.GaussianBlur(there, (0, 0), sigma); v = cv2.GaussianBlur(land * there[..., None], (0, 0), sigma)
        now = left & (w > 1e-3)
        full[now] = (v / np.maximum(w, 1e-3)[..., None])[now]; left &= ~now
    return full

def main(name):
    b = BIOMES[name]
    out = f'{WORK}/out/{name}'
    os.makedirs(out, exist_ok=True)
    sun = json.load(open(f'{WORK}/sky/{name}.json'))
    E = sun['exposure']
    sky = np.load(f'{WORK}/sky/{name}.npy').astype('f4') * E * b['shade']
    if b.get('pale'): sky += (sky @ np.array([.2126, .7152, .0722], 'f4')[:, None] - sky) * b['pale']
    h, w, _ = sky.shape
    # The air's colour by azimuth: the sky just over the horizon, blurred along it.
    row = lambda el: int((90 - el) / 180 * h)
    air = sky[row(5):row(.7)].mean(0)
    air = cv2.GaussianBlur(np.concatenate([air, air, air])[None], (0, 0), w / 28)[0, w:2 * w]
    level = np.array(sun['level_sun']) + np.array(sun['level_sky'])
    ground = level / np.pi * np.array(look.GROUND[name]) * E

    # The sky, and under the horizon the far ground in the air.
    v = 1 - (np.arange(ROWS) + .5) / ROWS
    el = elevation(v)
    at = (90 - el) / 180 * h - .5
    lo = np.floor(at).astype(int).clip(0, h - 2); f = (at - lo)[:, None, None]
    pan = sky[lo] * (1 - f) + sky[lo + 1] * f
    under = np.clip(-el / 1.5, 0, 1)[:, None, None]
    pan = np.where(el[:, None, None] < .15, air[None] * (1 - under * .5) + ground * under * .5, pan)
    most_sky = float(min(np.percentile(pan, 99.7), 5.0))
    write(f'{out}/sky.jpg', pan, most_sky, 84)

    look_up = {}
    if b.get('dem'):
        color = np.load(f'{WORK}/baked/{name}-color.npy').astype('f4')
        light = np.load(f'{WORK}/baked/{name}-light.npy').astype('f4')
        land = color * calm(light, 5) * E
        if b.get('water'): land = grown(land)
        H, W, _ = land.shape
        d = np.load(f'{WORK}/land/{name}-dense.npz')
        away = np.hypot(d['pos'][..., 0], d['pos'][..., 2])
        # Distance over the picture: every column's own rows, stretched onto v.
        cols = np.linspace(0, away.shape[1] - 1, 256).astype(int)
        vv = (np.arange(H) + .5) / H
        dist = np.stack([np.interp(vv, d['uv'][:, c, 1], away[:, c]) for c in cols], 1).astype('f4')
        dist = cv2.resize(dist, (W, H), interpolation=cv2.INTER_LINEAR)
        left = np.exp(-np.maximum(dist - b['flat'], 0) / AIR[name])[..., None]
        shown = cv2.resize(air[None], (W, 1), interpolation=cv2.INTER_AREA)
        land = land * left + shown * (1 - left)
        most = float(np.percentile(land, 99.9))
        write(f'{out}/land.jpg', land, most, 64 if name == 'snow' else 74)
        edge = land[: max(2, H // 200)].mean((0, 1))
        look_up |= dict(land_most=most, edge=edge.tolist())

    # What the car and the road mirror: the sky and the ground below it, without the sun.
    env = np.empty((256, 512, 3), 'f4')
    small = cv2.resize(sky, (512, 256), interpolation=cv2.INTER_AREA) / b['shade']
    env[:] = small
    # The shallows about the road throw back more than the deep water far out.
    env[128:] = level / np.pi * np.array(look.SHALLOWS) * E if b.get('water') else ground
    if b.get('dem'):
        # The land as it stands before the sky, from the track's middle.
        p = d['pos']; top = np.degrees(np.arctan2(p[..., 1], away)).max(0)
        tops = np.interp(np.arange(512) / 512, np.linspace(0, 1, len(top)), top)
        mean = cv2.resize(land, (512, 64), interpolation=cv2.INTER_AREA)[20:44].mean(0)
        els = 90 - (np.arange(256) + .5) / 256 * 180
        mask = (els[:, None] < tops[None]) & (els[:, None] > 0)
        env = np.where(mask[..., None], mean[None], env)
    cubes(f'{out}/environment.bin', env)
    az, elv = np.radians(sun['azimuth']), np.radians(sun['elevation'])
    to = [np.sin(az) * np.cos(elv), np.sin(elv), -np.cos(az) * np.cos(elv)]
    if b.get('water'): look_up['water'] = True
    info = dict(name=name, sun=dict(to=to, light=(np.array(sun['irradiance']) * E).tolist()),
                level_sky=(np.array(sun['level_sky']) * E).tolist(), ground=ground.tolist(), air=air.mean(0).tolist(),
                sky=dict(most=most_sky, low=LOW, bend=BEND, at=.7, power=1.35), environment=dict(diffuse=DIFFUSE, specular=SPECULAR, levels=LEVELS), **look_up)
    json.dump(info, open(f'{out}/biome.json', 'w'), indent=1)
    print(json.dumps(info))

DIFFUSE, SPECULAR, LEVELS = 16, 64, 6

def faces(n):
    """Ways of a cube's texels in the order +X -X +Y -Y +Z -Z; the engine looks cubes up with z negated."""
    a = (np.arange(n) + .5) / n * 2 - 1
    u, v = np.meshgrid(a, a)
    o = np.ones_like(u)
    f = [(o, -v, -u), (-o, -v, u), (u, o, v), (u, -o, -v), (u, -v, o), (-u, -v, -o)]
    d = np.stack([np.stack(x, -1) for x in f])
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    return d * np.array([1, 1, -1])

def shared(rgb):
    """RGB9E5."""
    rgb = np.clip(rgb, 0, 65408)
    m = np.maximum(rgb.max(-1), 1e-9)
    e = np.maximum(-16, np.floor(np.log2(m))) + 1 + 15
    d = 2.0 ** (e - 15 - 9)
    up = np.floor(m / d + .5) == 512
    e = e + up; d = np.where(up, d * 2, d)
    q = np.floor(rgb / d[..., None] + .5).astype('u4')
    return (q[..., 0] | q[..., 1] << 9 | q[..., 2] << 18 | e.astype('u4') << 27).astype('<u4')

def cubes(path, env):
    h, w, _ = env.shape
    el = np.pi / 2 - (np.arange(h) + .5) / h * np.pi
    az = (np.arange(w) + .5) / w * 2 * np.pi
    way = np.stack([np.cos(el)[:, None] * np.sin(az), np.broadcast_to(np.sin(el)[:, None], (h, w)), -np.cos(el)[:, None] * np.cos(az)], -1)
    area = np.broadcast_to(np.cos(el)[:, None], (h, w))
    k = 4
    small = env.reshape(h // k, k, w // k, k, 3).mean((1, 3)).reshape(-1, 3)
    sway = way.reshape(h // k, k, w // k, k, 3).mean((1, 3)).reshape(-1, 3); sway /= np.linalg.norm(sway, axis=1, keepdims=True)
    sarea = area.reshape(h // k, k, w // k, k).mean((1, 3)).ravel()
    def lobe(to, weight):
        out = np.empty((len(to), 3))
        for i in range(0, len(to), 512):
            c = weight(np.clip(to[i:i + 512] @ sway.T, 0, 1)) * sarea
            out[i:i + 512] = c @ small / c.sum(1, keepdims=True)
        return out
    out = [shared(lobe(faces(DIFFUSE).reshape(-1, 3), lambda c: c))]
    for m in range(LEVELS):
        n = SPECULAR >> m
        to = faces(n).reshape(-1, 3)
        rough = m / (LEVELS - 1)
        if m == 0:
            u = (np.arctan2(to[:, 0], -to[:, 2]) / (2 * np.pi) % 1) * w - .5; v = (np.pi / 2 - np.arcsin(to[:, 1].clip(-1, 1))) / np.pi * h - .5
            wrap = np.concatenate([env[:, -1:], env, env[:, :1]], 1)
            got = cv2.remap(wrap, (u + 1).astype('f4')[None], v.astype('f4')[None], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0]
        else:
            a2 = max(rough ** 4, 2e-4)
            # The lobe about the mirrored way, for n = v = r: D(half way) (n . l).
            def ggx(c):
                nh2 = (1 + c) / 2
                return a2 / (nh2 * (a2 - 1) + 1) ** 2 * c
            got = lobe(to, ggx)
        out.append(shared(got))
    np.concatenate(out).tofile(path)

if __name__ == '__main__':
    for name in sys.argv[1:]:
        main(name)
