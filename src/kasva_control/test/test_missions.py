from kasva_control.missions import (
    check, clean_name, free_name, list_sites, Mission, Point, Site, SiteError, Step)
import pytest

POINTS = {'A': Point(1.0, 2.0, 0.5), 'B': Point(-1.0, 0.0)}


@pytest.fixture
def site(tmp_path):
    source = tmp_path / 'kaynak'
    source.mkdir()
    (source / 'oda.pgm').write_bytes(b'P5\n1 1\n255\n\xfe')
    (source / 'oda.yaml').write_text(
        'image: oda.pgm\nresolution: 0.05\norigin: [0, 0, 0]\n')
    site = Site.create(tmp_path / 'sites', 'Yeni depo', source / 'oda.yaml')
    for name, point in POINTS.items():
        site.set_point(name, point)
    site.save_mission('Taşı', Mission([Step('pick', 'A'), Step('drop', 'B')], True))
    return site


def reopen(site):
    return Site(site.path.parent, site.name)


def problems(steps, **kwargs):
    loop = kwargs.pop('loop', False)
    return [(i.step, i.blocking) for i in check(Mission(steps, loop), POINTS, **kwargs)]


def test_everything_survives_reopening(site):
    assert list_sites(site.path.parent) == ['Yeni depo']
    again = reopen(site)
    assert again.points == POINTS
    assert again.map_file.is_file()
    assert again.mission_names() == ['Taşı']
    assert again.load_mission('Taşı') == Mission([Step('pick', 'A'), Step('drop', 'B')], True)


def test_scanned_site_remembers_its_world(site):
    Site.create(site.path.parent, 'Taranan', site.map_file, {'world': 'obstacles'})
    again = Site(site.path.parent, 'Taranan')
    assert again.simulation == {'world': 'obstacles'}
    again.set_point('A', Point(1.0, 0.0))       # nokta eklemek dünyayı silmez
    assert reopen(again).simulation == {'world': 'obstacles'}
    assert site.simulation == {}


def test_renaming_a_point_updates_missions(site):
    site.rename_point('A', 'Rampa')
    again = reopen(site)
    assert list(again.points) == ['Rampa', 'B']
    assert again.load_mission('Taşı').steps[0].point == 'Rampa'


def test_point_in_use_is_not_deleted(site):
    with pytest.raises(SiteError, match='Taşı'):
        site.delete_point('A')
    site.delete_mission('Taşı')
    site.delete_point('A')
    assert list(reopen(site).points) == ['B']


def test_names_never_overwrite_or_leave_the_folder(site):
    site.save_mission('Diğer', Mission())
    with pytest.raises(SiteError):
        site.rename_mission('Diğer', 'Taşı')
    with pytest.raises(SiteError):
        site.rename_point('A', 'B')
    with pytest.raises(SiteError):
        Site.create(site.path.parent, 'Yeni depo', site.map_file)
    for name in ('', '  ', '../x', '.gizli', 'a/b', 'x' * 61):
        with pytest.raises(SiteError):
            clean_name(name)


@pytest.mark.parametrize('text', [
    '[', 'metin', 'steps: 5', 'steps: [5]', 'steps: [{point: A}]',
    'steps: [{action: wait, seconds: çok}]', 'steps: [{action: wait, seconds: .nan}]'])
def test_broken_mission_file_is_reported(site, text):
    site.mission_path('Taşı').write_text(text)
    with pytest.raises(SiteError):
        site.load_mission('Taşı')


def test_free_name_skips_taken():
    assert free_name('Nokta', {'Nokta 1', 'Nokta 3'}) == 'Nokta 2'


def test_sound_missions_have_no_issues():
    there = [Step('pick', 'A'), Step('drop', 'B')]
    back = [Step('pick', 'B'), Step('drop', 'A')]
    assert problems(there) == []
    assert problems(there + [Step('wait', seconds=2)] + back, loop=True) == []


def test_load_is_tracked():
    assert problems([Step('drop', 'A')]) == [(0, True)]
    assert problems([Step('drop', 'A')], loaded=True) == []
    assert problems([Step('pick', 'A'), Step('pick', 'B')]) == [(1, True)]
    # Yüklü biten görev bir kez olur, döngüde ikinci tur yine almaya çalışır
    assert problems([Step('pick', 'A')]) == []
    assert (0, True) in problems([Step('pick', 'A')], loop=True)


def test_resuming_checks_only_what_is_left():
    steps = [Step('pick', 'A'), Step('drop', 'B')]
    assert problems(steps, start=1, loaded=True) == []
    assert problems(steps, start=1) == [(1, True)]
    assert problems(steps, start=2) == [(-1, True)]


def test_rack_that_is_already_moved_is_only_a_warning():
    assert problems([Step('pick', 'A'), Step('drop', 'B')], loop=True) == [
        (0, False), (1, False)]


def test_bad_steps_are_reported():
    assert problems([]) == [(-1, True)]
    assert problems([Step('go', 'yok'), Step('go'), Step('wait'), Step('uç', 'A')]) == [
        (0, True), (1, True), (2, True), (3, True)]
