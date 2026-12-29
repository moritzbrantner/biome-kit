"""What the land is made of: photographed CC0 surfaces of Poly Haven, laid by slope and height."""
import glob
import bpy
from common import WORK

from look import GROUND

class Nodes:
    """A small shorthand over a material's nodes."""
    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        self.mat.use_nodes = True
        self.tree = self.mat.node_tree
        self.tree.nodes.clear()
        self.geometry = self.tree.nodes.new('ShaderNodeNewGeometry')
        self.at = self.geometry.outputs['Position']

    def new(self, kind, **settings):
        n = self.tree.nodes.new(kind)
        for k, v in settings.items():
            setattr(n, k, v)
        return n

    def put(self, socket, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        elif isinstance(value, (tuple, list)) and socket.type == 'RGBA' and len(value) == 3:
            socket.default_value = (*value, 1)
        else:
            socket.default_value = value

    def math(self, op, a, b=0.0, clamp=False):
        n = self.new('ShaderNodeMath', operation=op, use_clamp=clamp)
        self.put(n.inputs[0], a); self.put(n.inputs[1], b)
        return n.outputs[0]

    def ramp(self, x, low, high, to=(0, 1)):
        n = self.new('ShaderNodeMapRange', interpolation_type='SMOOTHSTEP')
        for i, v in enumerate((x, low, high, *to)):
            self.put(n.inputs[i], v)
        return n.outputs[0]

    def mix(self, t, a, b, how='MIX'):
        n = self.new('ShaderNodeMix', data_type='RGBA', blend_type=how)
        self.put(n.inputs[0], t); self.put(n.inputs[6], a); self.put(n.inputs[7], b)
        return n.outputs[2]

    def times(self, a, b):
        return self.mix(1.0, a, b, 'MULTIPLY')

    def attribute(self, name):
        return self.new('ShaderNodeAttribute', attribute_name=name).outputs['Fac']

    def where(self, scale, squash=(1, 1, 1), turn=0.0):
        n = self.new('ShaderNodeMapping')
        self.put(n.inputs['Vector'], self.at)
        n.inputs['Rotation'].default_value[2] = turn
        n.inputs['Scale'].default_value = tuple(s / scale for s in squash)
        return n.outputs[0]

    def photo(self, name, metres, part='Diffuse', turn=0.0):
        """A photographed surface from all three sides, `metres` to a repeat."""
        n = self.new('ShaderNodeTexImage', projection='BOX', projection_blend=.3)
        path = glob.glob(f'{WORK}/tex/{name}_{part}.*')[0]
        n.image = bpy.data.images.load(path, check_existing=True)
        if part != 'Diffuse':
            n.image.colorspace_settings.name = 'Non-Color'
        self.put(n.inputs['Vector'], self.where(metres, turn=turn))
        return n.outputs['Color']

    def tinted(self, photo, mean, color, contrast=1.0):
        """The photograph's pattern in another colour."""
        grey = self.new('ShaderNodeRGBToBW'); self.put(grey.inputs[0], photo)
        g = self.math('DIVIDE', grey.outputs[0], mean)
        g = self.math('POWER', g, contrast)
        n = self.new('ShaderNodeCombineColor')
        for i in range(3): self.put(n.inputs[i], g)
        return self.times(n.outputs[0], color)

    def noise(self, metres, detail=4.0, squash=(1, 1, 1), rough=.55):
        n = self.new('ShaderNodeTexNoise')
        self.put(n.inputs['Vector'], self.where(metres, squash))
        n.inputs['Scale'].default_value = 1; n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = rough
        return n.outputs['Fac']

    def ribs(self, metres, squash=(1, 1, 1), detail=6):
        """Sharp crests between hollows, 0 to 1."""
        x = self.noise(metres, detail, squash, .6)
        return self.math('SUBTRACT', 1.0, self.math('MULTIPLY', self.math('ABSOLUTE', self.math('SUBTRACT', x, .5)), 4), True)

    def bend(self, metres, by):
        """Every lookup after this is pushed about by up to `by` metres, so that nothing repeats."""
        t = self.new('ShaderNodeTexNoise'); self.put(t.inputs['Vector'], self.where(metres))
        t.inputs['Scale'].default_value = 1; t.inputs['Detail'].default_value = 3
        off = self.new('ShaderNodeVectorMath', operation='SUBTRACT')
        self.put(off.inputs[0], t.outputs['Color']); off.inputs[1].default_value = (.5, .5, .5)
        far = self.new('ShaderNodeVectorMath', operation='SCALE')
        self.put(far.inputs[0], off.outputs[0]); far.inputs['Scale'].default_value = 2 * by
        sum_ = self.new('ShaderNodeVectorMath', operation='ADD')
        self.put(sum_.inputs[0], self.at); self.put(sum_.inputs[1], far.outputs[0])
        self.at = sum_.outputs[0]

    def axis(self, i):
        n = self.new('ShaderNodeSeparateXYZ'); self.put(n.inputs[0], self.at)
        return n.outputs[i]

    def finish(self, color, height=None, depth=1.0, normal=None):
        d = self.new('ShaderNodeBsdfDiffuse')
        self.put(d.inputs['Color'], color)
        if height is not None:
            b = self.new('ShaderNodeBump'); b.inputs['Strength'].default_value = 1
            b.inputs['Distance'].default_value = depth
            self.put(b.inputs['Height'], height); self.put(d.inputs['Normal'], b.outputs[0])
        out = self.new('ShaderNodeOutputMaterial')
        self.put(out.inputs['Surface'], d.outputs[0])
        return self.mat

def plants(n, density, size, seed=0.0):
    """Bushes as seen from afar: dots of all sizes, thick here and thin there."""
    v = n.new('ShaderNodeTexVoronoi', feature='F1', voronoi_dimensions='2D')
    m = n.where(size); n.put(v.inputs['Vector'], m)
    v.inputs['Scale'].default_value = 1; v.inputs['Randomness'].default_value = 1
    pick = n.new('ShaderNodeSeparateColor'); n.put(pick.inputs[0], v.outputs['Color'])
    there = n.math('GREATER_THAN', density, pick.outputs[0])
    radius = n.math('ADD', n.math('MULTIPLY', pick.outputs[1], .22), .12)
    return n.math('MULTIPLY', there, n.math('LESS_THAN', v.outputs['Distance'], radius))

def canyon_sand(n):
    """The valley floor: red sand blown over older, darker ground, with sage on it."""
    broad = n.noise(520, 5)
    fine = n.noise(70, 5)
    a = n.tinted(n.photo('dirt_aerial_02', 90), .17, (.44, .205, .095), .9)
    c = n.tinted(n.photo('dirt_aerial_03', 60, turn=.6), .13, (.54, .285, .145), .8)
    sand = n.mix(n.ramp(broad, .42, .6), a, c)
    sand = n.times(sand, n.mix(n.ramp(fine, .35, .65), (.86, .84, .82), (1.1, 1.1, 1.1)))
    here = n.math('MULTIPLY', n.ramp(n.noise(260, 4), .4, .66), .75)
    bush = plants(n, here, 7.5)
    small = plants(n, n.math('MULTIPLY', here, .8), 3.4)
    any_ = n.math('MAXIMUM', bush, small)
    return n.mix(n.math('MULTIPLY', any_, .85), sand, (.085, .088, .045)), any_

def canyon():
    n = Nodes('canyon')
    slope, hollow, z = n.attribute('slope'), n.attribute('hollow'), n.axis(2)
    sand, bush = canyon_sand(n)
    # Beds of rock by height, a little bent.
    bent = n.math('ADD', z, n.math('MULTIPLY', n.math('SUBTRACT', n.noise(500, 3), .5), 40))
    beds = n.new('ShaderNodeCombineXYZ'); n.put(beds.inputs[2], bent)
    def bed(metres, detail=3):
        t = n.new('ShaderNodeTexNoise', noise_dimensions='1D')
        n.put(t.inputs['W'], n.math('DIVIDE', bent, metres)); t.inputs['Scale'].default_value = 1
        t.inputs['Detail'].default_value = detail
        return t.outputs['Fac']
    broad, thin = bed(60), bed(9, 5)
    # Walls: tall, fluted, orange; the varnish runs down them.
    wall = n.mix(.5, n.tinted(n.photo('marble_cliff_03', 75), .22, (.56, .235, .105), 1.15),
                 n.tinted(n.photo('cliff_side', 48), .105, (.56, .235, .105), .9))
    streak = n.noise(26, 5, (1, 1, .06))
    wall = n.times(wall, n.mix(n.ramp(streak, .36, .62), (.42, .38, .40), (1.12, 1.1, 1.08)))
    wall = n.times(wall, n.mix(n.ramp(broad, .35, .65), (.80, .72, .68), (1.12, 1.12, 1.15)))
    # Slopes below: soft red shale in thin beds under rubble.
    shale = n.tinted(n.photo('dry_ground_rocks', 34), .17, (.40, .165, .085), 1.1)
    shale = n.times(shale, n.mix(n.ramp(thin, .36, .64), (.62, .54, .54), (1.25, 1.2, 1.18)))
    rubble = n.tinted(n.photo('cliff_side', 30, turn=1.0), .105, (.42, .19, .10), 1.2)
    shale = n.mix(n.math('MULTIPLY', n.ramp(n.noise(45, 5), .5, .62), .7), shale, rubble)
    grown = plants(n, .28, 6.0)
    shale = n.mix(n.math('MULTIPLY', grown, .7), shale, (.10, .10, .052))
    rough = n.math('MULTIPLY', n.math('SUBTRACT', n.noise(40, 4), .5), .3)
    s = n.math('ADD', slope, rough)
    color = n.mix(n.ramp(s, .10, .26), sand, shale)
    color = n.mix(n.ramp(s, .72, 1.0), color, wall)
    color = n.times(color, n.mix(n.ramp(hollow, -.2, .5), (1.06, 1.06, 1.06), (.8, .78, .78)))
    relief = n.math('ADD', n.math('MULTIPLY', n.photo('marble_cliff_03', 75, 'Displacement'), n.ramp(s, .6, 1.0, (0, 5))),
                    n.math('MULTIPLY', n.photo('cliff_side', 48, 'Displacement'), n.ramp(s, .1, .8, (.3, 3))))
    relief = n.math('ADD', relief, n.math('MULTIPLY', n.math('MAXIMUM', bush, grown), 1.0))
    relief = n.math('ADD', relief, n.math('MULTIPLY', n.ribs(30, (1, 1, .12)), n.ramp(s, .6, 1.0, (0, 6))))
    return n.finish(color, relief, 1.0)

def canyon_floor():
    n = Nodes('floor')
    sand, bush = canyon_sand(n)
    return n.finish(sand)

def snow():
    n = Nodes('snow')
    slope, hollow, z = n.attribute('slope'), n.attribute('hollow'), n.axis(2)
    n.bend(240, 45)
    broad = n.noise(700, 5)
    white = n.mix(broad, (.74, .79, .85), (.86, .875, .89))
    drift = n.photo('snow_field_aerial', 260, 'Displacement')
    ribs, small = n.ribs(150, (1, 1, .55)), n.ribs(38, (1, 1, .5), 5)
    rock = n.mix(n.ramp(n.noise(300, 4), .4, .6), n.tinted(n.photo('marble_cliff_05', 170), .27, (.105, .10, .102), 1.3),
                 n.tinted(n.photo('marble_cliff_03', 130, turn=.8), .22, (.12, .108, .10), 1.2))
    rock = n.times(rock, n.mix(small, (.6, .6, .64), (1.3, 1.27, 1.22)))
    rough = n.math('MULTIPLY', n.math('SUBTRACT', n.noise(120, 8, rough=.7), .5), 1.6)
    s = n.math('ADD', slope, rough)
    # It holds on ledges, in gullies and high up.
    s = n.math('ADD', s, n.math('MULTIPLY', n.math('SUBTRACT', ribs, .5), .7))
    s = n.math('ADD', s, n.math('MULTIPLY', n.math('SUBTRACT', small, .5), .5))
    s = n.math('SUBTRACT', s, n.ramp(z, 500, 1700, (0, .4)))
    s = n.math('SUBTRACT', s, n.ramp(hollow, -.1, .6, (0, .6)))
    bare = n.ramp(s, 1.2, 1.36)
    color = n.mix(bare, white, rock)
    # Dark spruce on the lower slopes, in stands.
    low = n.math('MULTIPLY', n.ramp(z, 420, 120), n.ramp(z, 5, 22))
    stand = n.math('MULTIPLY', n.ramp(n.noise(420, 6), .40, .54), low)
    stand = n.math('MULTIPLY', stand, n.ramp(slope, 3.0, 1.9))
    tree = plants(n, n.math('MULTIPLY', stand, .97), 8.0)
    tree2 = plants(n, n.math('MULTIPLY', stand, .95), 4.5)
    wood = n.math('MAXIMUM', tree, tree2)
    color = n.mix(n.math('MULTIPLY', wood, .93), color, (.022, .034, .026))
    relief = n.math('ADD', n.math('MULTIPLY', drift, 2.5), n.math('MULTIPLY', ribs, 16))
    relief = n.math('ADD', relief, n.math('MULTIPLY', small, n.math('MULTIPLY', bare, 7)))
    relief = n.math('ADD', relief, n.math('MULTIPLY', wood, 5))
    return n.finish(color, relief, 1.0)

def snow_floor():
    n = Nodes('floor')
    drift = n.photo('snow_field_aerial', 160, 'Displacement')
    white = n.mix(n.noise(700, 5), (.74, .79, .85), (.86, .875, .89))
    return n.finish(white, drift, 1.5)

def sea():
    n = Nodes('sea')
    slope, hollow, z = n.attribute('slope'), n.attribute('hollow'), n.axis(2)
    broad, mid = n.noise(420, 5), n.noise(60, 5)
    grass = n.mix(n.ramp(broad, .38, .62), n.tinted(n.photo('aerial_rocks_02', 70), .15, (.115, .125, .045), .7),
                  n.tinted(n.photo('aerial_rocks_02', 55, turn=.7), .15, (.185, .165, .065), .8))
    here = n.ramp(n.noise(240, 5), .34, .54, (.45, 1))
    wood, scrub = plants(n, n.math('MULTIPLY', here, .95), 9.0), plants(n, n.math('MULTIPLY', here, .9), 5.0)
    tree = n.math('MAXIMUM', wood, scrub)
    leaf = n.mix(n.ramp(mid, .35, .65), (.028, .052, .016), (.06, .085, .022))
    green = n.mix(n.math('MULTIPLY', tree, .92), grass, leaf)
    rock = n.mix(n.ramp(broad, .4, .6), n.tinted(n.photo('marble_cliff_04', 60), .25, (.20, .165, .122), 1.3),
                 n.tinted(n.photo('cliff_side', 42), .105, (.165, .135, .10), 1.1))
    rough = n.math('MULTIPLY', n.math('SUBTRACT', n.noise(34, 6, rough=.65), .5), .8)
    s = n.math('ADD', slope, rough)
    color = n.mix(n.ramp(s, 1.55, 2.15), green, rock)
    # The surf keeps the foot bare; sand where it is level.
    low = n.ramp(n.math('ADD', z, n.math('MULTIPLY', rough, 6)), 7, 3)
    sand = n.tinted(n.photo('aerial_beach_01', 45), .4, (.62, .53, .38), .8)
    foot = n.mix(n.ramp(s, .3, .6), sand, rock)
    color = n.mix(low, color, foot)
    wet = n.ramp(z, 1.4, .3)
    color = n.times(color, n.mix(wet, (1, 1, 1), (.4, .42, .42)))
    relief = n.math('ADD', n.math('MULTIPLY', tree, 2.6), n.math('MULTIPLY', n.photo('marble_cliff_04', 60, 'Displacement'), n.ramp(s, 1.2, 2.0, (0, 5))))
    return n.finish(color, relief, 1.0)

def water():
    """What the sea throws back into the shade of a cliff."""
    return Nodes('water').finish(GROUND['sea'])

LAND = {'sea': sea, 'canyon': canyon, 'snow': snow}
FLOOR = {'sea': water, 'canyon': canyon_floor, 'snow': snow_floor}
