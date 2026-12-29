"""Fetches every source that sources.json names into work/: skies, surfaces, scans and elevation data."""
import io, json, math, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np, tifffile
from common import ROOT, WORK

def get(url):
    for wait in (2, 5, 10, None):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'asset-kit'}), timeout=120).read()
        except OSError:
            if wait is None: raise
            time.sleep(wait)

def keep(path, url):
    if os.path.exists(path): return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = get(url)
    with open(path + '.part', 'wb') as f: f.write(data)
    os.replace(path + '.part', path)

def files(name): return json.loads(get(f'https://api.polyhaven.com/files/{name}'))

def sky(name): keep(f'{WORK}/hdri/{name}.hdr', files(name)['hdri']['8k']['hdr']['url'])

def surface(name):
    d = files(name)
    for part in ('Diffuse', 'Displacement', 'nor_gl'):
        if part in d:
            f = d[part]['2k']; f = f.get('jpg') or f['png']
            keep(f'{WORK}/tex/{name}_{part}.{f["url"].rsplit(".", 1)[1]}', f['url'])

def scan(name):
    g = files(name)['gltf']['2k']['gltf']
    keep(f'{WORK}/models/{name}/{name}.gltf', g['url'])
    for path, f in g['include'].items(): keep(f'{WORK}/models/{name}/{path}', f['url'])

def ground(name, lon, lat, km, pixels, **_):
    """Equal tiles, stitched. Web Mercator, so a kilometre there is one over the cosine of the latitude."""
    path = f'{WORK}/dem/{name}.npy'
    if os.path.exists(path): return
    n = 4; q = pixels // n
    x = lon * 20037508.342789 / 180; y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137
    half = km * 500 / math.cos(math.radians(lat)); side = 2 * half / n
    sheet = np.zeros((pixels, pixels), 'f4')
    def tile(at):
        i, j = at
        box = f'{x - half + i * side:f},{y + half - (j + 1) * side:f},{x - half + (i + 1) * side:f},{y + half - j * side:f}'
        url = (f'https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage?bbox={box}'
               f'&bboxSR=3857&imageSR=3857&size={q},{q}&format=tiff&pixelType=F32&interpolation=RSP_BilinearInterpolation&f=image')
        sheet[j * q:(j + 1) * q, i * q:(i + 1) * q] = tifffile.imread(io.BytesIO(get(url)))
    with ThreadPoolExecutor(3) as pool: list(pool.map(tile, [(i, j) for i in range(n) for j in range(n)]))
    os.makedirs(f'{WORK}/dem', exist_ok=True)
    np.save(path, sheet)

if __name__ == '__main__':
    s = json.load(open(f'{ROOT}/sources.json'))
    with ThreadPoolExecutor(6) as pool:
        jobs = [pool.submit(sky, n) for n in s['sky']['of'].values()] + [pool.submit(surface, n) for n in s['surfaces']['of']] + [pool.submit(scan, n) for n in s['scans']['of'] + s['plants']['of']]
        for j in jobs: j.result()
    for name, of in s['land']['of'].items(): ground(name, **of)
