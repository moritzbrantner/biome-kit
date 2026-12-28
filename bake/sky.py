"""Takes a Poly Haven sky apart: the sun as a lamp of its own, the rest without it.

Writes work/sky/<biome>.npy (linear RGB, 8192 x 4096, x to the east in the middle, the sun where the
biome wants it) and work/sky/<biome>.json: where the sun stands, what it and the sky give a level
square metre. Azimuth is measured from north (-z) over east (+x)."""
import json, os, sys
import cv2, numpy as np
from common import BIOMES, WORK

def ways(h, w):
    """Direction (x east, y up, z south) of every pixel's middle; the first column is north."""
    az = (np.arange(w) + .5) / w * 2 * np.pi
    el = np.pi / 2 - (np.arange(h) + .5) / h * np.pi
    return az, el

def main(name):
    b = BIOMES[name]
    img = cv2.imread(f'{WORK}/hdri/{b["sky"]}.hdr', cv2.IMREAD_UNCHANGED)[..., ::-1].astype('f4')
    h, w, _ = img.shape
    az, el = ways(h, w)
    area = (np.cos(el) * (np.pi / h) * (2 * np.pi / w))[:, None]
    lum = img @ np.array([.2126, .7152, .0722], 'f4')
    row, col = np.unravel_index(np.argmax(cv2.GaussianBlur(lum, (0, 0), 6)), lum.shape)
    # What lies above the glow around the sun is the sun.
    dy, dx = np.ogrid[:h, :w]
    dx = (dx - col + w // 2) % w - w // 2
    away = np.hypot((dy - row) * np.pi / h, dx * np.cos(el[row]) * 2 * np.pi / w)
    near = away < np.radians(4)
    ring = (away > np.radians(4)) & (away < np.radians(5))
    glow = np.array([np.median(img[..., c][ring]) for c in range(3)])
    limit = glow * b.get('glow', 6)
    over = np.where(near[..., None], np.clip(img - limit, 0, None), 0)
    flux = (over * area[..., None]).sum((0, 1))
    weight = (over.sum(-1) * area)
    turn = np.roll(np.arange(w), 0)
    sun_el = float((weight * el[:, None]).sum() / weight.sum())
    sun_az = float(az[col])
    img = img - over
    # The sun to its place.
    shift = int(round((np.radians(b['sun']) - sun_az) / (2 * np.pi) * w))
    img = np.roll(img, shift, 1)
    if b.get('sun_color') is not None:
        c = np.array(b['sun_color']); flux = c / c.mean() * flux.mean()
    up = np.clip(np.sin(el), 0, None)[:, None]
    level = (img * (area * up)[..., None]).sum((0, 1))
    os.makedirs(f'{WORK}/sky', exist_ok=True)
    np.save(f'{WORK}/sky/{name}.npy', img.astype('f2'))
    sun = {'azimuth': b['sun'], 'elevation': float(np.degrees(sun_el)), 'irradiance': flux.tolist(),
           'level_sun': (flux * np.sin(sun_el)).tolist(), 'level_sky': level.tolist()}
    white = (np.array(sun['level_sun']) + level) / np.pi
    sun['exposure'] = float(b['white'] / (white @ [.2126, .7152, .0722]))
    json.dump(sun, open(f'{WORK}/sky/{name}.json', 'w'), indent=1)
    print(name, json.dumps(sun))
    show = np.clip(img[::8, ::8] * sun['exposure'], 0, None)
    show = show * (2.51 * show + .03) / (show * (2.43 * show + .59) + .14)
    cv2.imwrite(f'{WORK}/prev/sky-{name}.jpg', (np.clip(show, 0, 1) ** (1 / 2.2) * 255)[..., ::-1])

for name in sys.argv[1:]:
    main(name)
