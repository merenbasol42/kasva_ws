import base64
import io
import math

from kasva_control.missions import Mission, Site, SiteError, Step
from kasva_gateway.library import Library
from kasva_gateway.site_map import ScanMap
from nav_msgs.msg import OccupancyGrid
from PIL import Image
import pytest
import yaml


@pytest.fixture
def library(sites):
    return Library(sites)


def edit(library, op, **arguments):
    return library.edit('depo', {'op': op, **arguments})


def test_map_is_sent_as_png(library):
    view = library.map_view('depo')
    image = Image.open(io.BytesIO(base64.b64decode(view.pop('png'))))
    assert (image.format, image.size) == ('PNG', (200, 160))
    assert view == {'site': 'depo', 'width': 200, 'height': 160,
                    'resolution': 0.05, 'x': -1.0, 'y': -4.0}


def test_replaced_map_is_read_again(library, sites):
    library.map_view('depo')
    Image.new('L', (50, 40), 254).save(sites / 'depo' / 'harita.pgm')
    assert library.map_view('depo')['width'] == 50


def test_obstacle_is_found_where_it_is(library, sites):
    image = Image.new('L', (200, 160), 254)
    image.putpixel((100, 60), 0)    # x = 4.0, y = 1.0
    image.save(sites / 'depo' / 'harita.pgm')
    site_map = library.map(Site(sites, 'depo'))
    assert not site_map.area_is_free((4.0, 1.0, 0.0), -0.2, 0.2, 0.2)
    assert site_map.area_is_free((4.0, -1.0, 0.0), -0.2, 0.2, 0.2)
    # Alan noktanın arkasına uzanır: yön önemlidir
    assert not site_map.area_is_free((4.0, 2.0, math.pi / 2), -1.9, 0.4, 0.2)
    assert site_map.area_is_free((4.0, 2.0, -math.pi / 2), -0.9, 0.4, 0.2)


def test_scanned_map_is_written_like_map_saver(library, sites):
    grid = OccupancyGrid(data=[-1, 0, 100, 40, 19, 65])
    grid.info.resolution = 0.05
    grid.info.width, grid.info.height = 3, 2
    grid.info.origin.position.x, grid.info.origin.position.y = -1.5, 2.25
    library.create_site('Oda', *ScanMap(grid).files(), {'world': 'obstacles'})
    folder = sites / 'Oda'
    # İlk satır en büyük y'dir. Kararsız hücre (40) de bilinmeyendir
    assert (folder / 'harita.pgm').read_bytes() == (
        b'P5\n3 2\n255\n' + bytes([205, 254, 0, 205, 254, 0]))
    assert yaml.safe_load((folder / 'harita.yaml').read_text()) == {
        'image': 'harita.pgm', 'mode': 'trinary', 'resolution': 0.05,
        'origin': [-1.5, 2.25, 0], 'negate': 0, 'occupied_thresh': 0.65, 'free_thresh': 0.196}
    assert yaml.safe_load((folder / 'site.yaml').read_text()) == {
        'map': 'harita.yaml', 'simulation': {'world': 'obstacles'}, 'points': {}}


def test_view_shows_the_problems_of_each_step(library):
    mission = library.view('depo', loaded=False)['missions'][0]
    pick, drop = mission['steps']
    assert mission['ready'] is True
    assert pick['issue'] is None
    assert drop['issue']['code'] == 'issue.no_room_to_dock'   # B'nin arkasında yalnızca 1 m var
    mission = library.view('depo', loaded=True)['missions'][0]
    assert mission['ready'] is False
    assert mission['steps'][0]['blocking'] is True


def test_broken_mission_does_not_hide_the_others(library, sites):
    (sites / 'depo' / 'missions' / 'Bozuk.yaml').write_text('steps: [{}]\n')
    broken, good = library.view('depo', loaded=False)['missions']
    assert (broken['ready'], good['ready']) == (False, True)
    assert broken['issue'] == {'code': 'error.steps_corrupt', 'values': {'name': 'Bozuk'}}


def test_points_are_edited(library, sites):
    assert edit(library, 'add_point', x=1, y=2.5, yaw=2 * math.pi) == 'Nokta 1'
    edit(library, 'set_point', name='Nokta 1', x=3, y=0, yaw=1)
    assert edit(library, 'rename_point', name='A', new_name='Rampa') == 'Rampa'
    edit(library, 'delete_point', name='Nokta 1')
    site = Site(sites, 'depo')
    assert list(site.points) == ['Rampa', 'B']
    assert site.load_mission('Taşı').steps[0].point == 'Rampa'


def test_missions_are_edited(library, sites):
    assert edit(library, 'create_mission') == 'Görev 1'
    edit(library, 'save_mission', name='Görev 1', loop=True, steps=[
        {'action': 'go', 'point': 'A'}, {'action': 'wait', 'seconds': 2}])
    assert edit(library, 'copy_mission', name='Görev 1') == 'Görev 1 1'
    assert edit(library, 'rename_mission', name='Görev 1', new_name='Tur') == 'Tur'
    edit(library, 'delete_mission', name='Taşı')
    site = Site(sites, 'depo')
    assert site.mission_names() == ['Görev 1 1', 'Tur']
    assert site.load_mission('Tur') == Mission([Step('go', 'A'), Step('wait', seconds=2.0)], True)


@pytest.mark.parametrize('command', [
    {'op': 'add_point', 'x': 'a', 'y': 0, 'yaw': 0},
    {'op': 'add_point', 'x': math.nan, 'y': 0, 'yaw': 0},
    {'op': 'add_point', 'x': 10 ** 400, 'y': 0, 'yaw': 0},
    {'op': 'add_point', 'x': 0, 'y': 0},
    {'op': 'set_point', 'name': 'Yok', 'x': 0, 'y': 0, 'yaw': 0},
    {'op': 'rename_point', 'name': 'Yok', 'new_name': 'C'},
    {'op': 'delete_point', 'name': 'Yok'},
    {'op': 'delete_point', 'name': ['A']},
    {'op': 'delete_mission', 'name': 'Yok'},
    {'op': 'delete_mission', 'name': '../site'},
    {'op': 'copy_mission', 'name': '../site'},
    {'op': 'rename_mission', 'name': 'Taşı', 'new_name': '../../dışarı'},
    {'op': 'save_mission', 'name': 'Yok', 'steps': [], 'loop': False},
    {'op': 'save_mission', 'name': 'Taşı', 'steps': [], 'loop': 1},
    {'op': 'save_mission', 'name': 'Taşı', 'steps': ['go'], 'loop': False},
    {'op': 'save_mission', 'name': 'Taşı', 'steps': [{'action': 'uç'}], 'loop': False},
])
def test_bad_commands_change_nothing(library, sites, command):
    def files():
        return {p: p.read_bytes() for p in sites.parent.rglob('*') if p.is_file()}
    before = files()
    with pytest.raises(SiteError):
        library.edit('depo', command)
    assert files() == before


def test_site_outside_the_folder_is_not_opened(library):
    for name in ('..', '../sites/depo', '/etc', ''):
        with pytest.raises(SiteError):
            library.map_view(name)
