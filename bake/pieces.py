"""What stands near the road: photogrammetry of Poly Haven (CC0), cut to size.

`of`: the scan; `long`: metres it is long; `tall`: stretched upwards; `sunk`: the share of its height
under the ground; `twin`: closed with a second one behind it, for scans that have no back; `faces`: the
triangles close up; `size`: its picture. `far`: how far from the road it may stand at the nearest."""
CANYON = {
    'fin': dict(of='namaqualand_cliff_02', long=52, tall=1.25, sunk=.10, twin=.42, faces=5200, size=2048),
    'dome': dict(of='namaqualand_cliff_01', long=34, tall=1.1, sunk=.12, twin=.5, faces=4200, size=2048),
    'block': dict(of='namaqualand_boulder_04', long=17, tall=1.15, sunk=.16, faces=2400, size=1024),
    'slab': dict(of='namaqualand_boulder_03', long=14, tall=1.0, sunk=.14, faces=2000, size=1024),
    'pillars': dict(of='namaqualand_boulder_02', long=21, tall=1.7, sunk=.06, faces=3600, size=1024),
    'boulder': dict(of='boulder_01', long=7.5, tall=1.0, sunk=.2, faces=1300, size=512),
    'stone': dict(of='namaqualand_boulder_06', long=4.2, tall=1.0, sunk=.22, faces=800, size=512),
}
SNOW = {
    'skerry': dict(of='namaqualand_cliff_01', long=42, tall=.8, sunk=.12, twin=.5, faces=4200, size=2048),
    'crag': dict(of='namaqualand_cliff_02', long=48, tall=1.1, sunk=.10, twin=.42, faces=5200, size=2048),
    'block': dict(of='namaqualand_boulder_04', long=15, tall=1.0, sunk=.2, faces=2400, size=1024),
    'slab': dict(of='rock_face_01', long=20, tall=.9, sunk=.16, twin=.5, faces=2600, size=1024),
    'boulder': dict(of='boulder_01', long=8, tall=1.0, sunk=.25, faces=1300, size=512),
    'stone': dict(of='namaqualand_boulder_03', long=5, tall=.9, sunk=.25, faces=800, size=512),
}
NEAR = {'canyon': CANYON, 'snow': SNOW}

"""Plants, as flat pictures. `high`: metres; `size`: the atlas; `snow`: how white what looks up is;
`grown`: how much larger it stands than it was photographed;
`part`: which of the plants in the file."""
PLANTS = {
    'canyon': {
        'tree': dict(of='searsia_burchellii', part='large', high=5.5, size=2048),
        'bush': dict(of='wild_rooibos_bush', part='bush_c', high=1.5, size=1024),
    },
    'snow': {
        'fir': dict(of='fir_tree_01', part='_a_', high=15, size=2048, snow=.85, grown=1.6),
        'sapling': dict(of='fir_sapling_medium', part='_b_', high=5, size=1024, snow=.8, grown=1.8),
    },
}
