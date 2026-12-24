from kasva_control.missions import Mission, Point, Site, Step
from PIL import Image
import pytest


@pytest.fixture
def sites(tmp_path):
    """10 x 8 m boş haritası, iki noktası ve bir görevi olan depo."""
    Image.new('L', (200, 160), 254).save(tmp_path / 'bos.pgm')
    (tmp_path / 'bos.yaml').write_text(
        'image: bos.pgm\nresolution: 0.05\norigin: [-1.0, -4.0, 0]\n')
    root = tmp_path / 'sites'
    site = Site.create(root, 'depo', tmp_path / 'bos.yaml')
    site.set_point('A', Point(4.0, 0.0))
    site.set_point('B', Point(0.0, 0.0))
    site.save_mission('Taşı', Mission([Step('pick', 'A'), Step('drop', 'B')]))
    return root
