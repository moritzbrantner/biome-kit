"""What every step knows about the biomes."""
import os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.join(ROOT, 'work')
# sky: the Poly Haven sky; sun: the azimuth it is turned to; white: how bright a white level square
# metre is in the picture; shade: how much darker the sky is shown than it shines, as a photographer's
# graduated filter does it.
# dem: elevation file and its width in km; middle: where in it the track lies, km from the north-west
# corner; scale: the land's size against the real one; flat: the radius that stays level for the
# track; far: where the land ends; floor: 'low' lets hills stand on a level plain, 'zero' keeps the
# heights as they are above the sea.
BIOMES = {
    'sea': dict(sky='kloofendal_48d_partly_cloudy_puresky', sun=140, white=2.0, shade=.95,
                dem=('sound.npy', 16.0), middle=(9.6, 8.6), scale=.75, tall=2.2, flat=900, far=6600, floor='zero', water=True),
    'canyon': dict(sky='table_mountain_1_puresky', sun=250, white=1.7, shade=.6,
                   dem=('mv10.npy', 10.0), middle=(5.9, 6.5), scale=1.5, flat=900, far=5600, floor='low',
                   tile=dict(of='dry_ground_rocks', metres=6.5, contrast=.9)),
    'snow': dict(sky='rustig_koppie_puresky', sun=165, white=1.4, shade=2.0, pale=.3,
                 dem=('fjord.npy', 24.0), middle=(12.0, 12.0), scale=.8, tall=1.7, flat=1000, far=7600, floor='zero',
                 tile=dict(of='snow_02', metres=7.0)),
}
COLUMNS, ROWS = 2048, 900
WIDTH, HEIGHT = 8192, 2048
