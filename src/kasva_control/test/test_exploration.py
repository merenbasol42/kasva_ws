"""Otomatik taramanın hedef seçimi: duvarları bilinen bir yer, önünü gören bir lidarla gezilir."""

import math

from kasva_control import exploration
from kasva_control.exploration import Explorer, Grid
import numpy as np
import pytest

RESOLUTION = 0.05
RADIUS = 0.45


class World:
    """Gerçek yer ve robotun o ana kadar çıkardığı harita. Köşesi (0, 0)."""

    def __init__(self, width, height):
        self.walls = np.zeros((round(height / RESOLUTION), round(width / RESOLUTION)), bool)
        self.cells = np.full(self.walls.shape, -1)
        self.box(0, 0, width, 0.1)
        self.box(0, height - 0.1, width, height)
        self.box(0, 0, 0.1, height)
        self.box(width - 0.1, 0, width, height)

    def box(self, x1, y1, x2, y2, filled=True):
        rows, columns = (slice(round(a / RESOLUTION), round(b / RESOLUTION))
                         for a, b in ((y1, y2), (x1, x2)))
        self.walls[rows, columns] = filled

    def look(self, pose, reach=10.0):
        """Öndeki 230 dereceyi görür."""
        x, y, yaw = pose
        angles = yaw + np.radians(np.arange(-115, 115.1, 0.25))
        distance = np.arange(0, reach, RESOLUTION / 2)
        columns = ((x + np.outer(np.cos(angles), distance)) / RESOLUTION).astype(int)
        rows = ((y + np.outer(np.sin(angles), distance)) / RESOLUTION).astype(int)
        inside = ((rows >= 0) & (rows < self.walls.shape[0])
                  & (columns >= 0) & (columns < self.walls.shape[1]))
        hit = ~inside | self.walls[np.where(inside, rows, 0), np.where(inside, columns, 0)]
        before = hit.cumsum(axis=1) == 0
        first = inside & hit & (hit.cumsum(axis=1) == 1)
        self.cells[rows[before], columns[before]] = 0
        self.cells[rows[first], columns[first]] = 100

    def grid(self):
        return Grid.read(self.cells, RESOLUTION, 0.0, 0.0)

    def clearance(self, pose):
        rows, columns = np.nonzero(self.walls)
        return np.hypot((columns + 0.5) * RESOLUTION - pose[0],
                        (rows + 0.5) * RESOLUTION - pose[1]).min()

    def explore(self, start, reach=100.0, seen=True):
        """Taramayı sonuna kadar yürütür; hedefleri ve gezgini verir."""
        robot, goals = start, []
        for turn in (0, math.pi):
            self.look((*start[:2], start[2] + turn))
        explorer = Explorer(RADIUS, start, reach)
        while (goal := explorer.choose(self.grid(), robot)) is not None:
            goals.append(goal)
            assert len(goals) < 100
            assert self.clearance(goal.pose) >= RADIUS - RESOLUTION
            assert math.dist(goal.pose[:2], start[:2]) <= reach or not goal.final
            robot = goal.pose
            if seen:
                self.look(robot)
            if goal.final:
                explorer.skip(goal)
        return goals, explorer

    def known(self, x1, y1, x2, y2):
        """Bölgedeki boş yerin haritada bilinen oranı."""
        area = np.zeros_like(self.walls)
        area[round(y1 / RESOLUTION):round(y2 / RESOLUTION),
             round(x1 / RESOLUTION):round(x2 / RESOLUTION)] = True
        return float((self.cells[area & ~self.walls] >= 0).mean())


@pytest.fixture
def rooms():
    """Ortasında kapı olan duvarla ayrılmış iki oda."""
    world = World(12, 6)
    world.box(6, 0, 6.1, 6)
    world.box(6, 4, 6.1, 5.2, filled=False)
    return world


def test_every_room_is_seen_and_the_scan_ends(rooms):
    goals, explorer = rooms.explore((1.5, 1.5, 0.0))
    assert rooms.known(0, 0, 12, 6) > 0.99
    assert goals and explorer.beyond is False


def test_an_already_seen_place_needs_no_goal():
    world = World(5, 5)
    for yaw in (0, math.pi):
        world.look((2.5, 2.5, yaw))
    assert Explorer(RADIUS, (2.5, 2.5), 10).choose(world.grid(), (2.5, 2.5, 0.0)) is None


def test_robot_first_turns_to_what_is_behind_it():
    world = World(5, 5)
    world.look((2.5, 2.5, 0.0))
    goal = Explorer(RADIUS, (2.5, 2.5), 10).choose(world.grid(), (2.5, 2.5, 0.0))
    # Arkası bilinmiyor: çok gitmeden oraya döner
    assert math.dist(goal.pose[:2], (2.5, 2.5)) < 1.0
    assert abs(goal.pose[2]) > math.pi / 2


def test_robot_outside_the_first_map_still_finds_a_goal():
    # SLAM'in ilk haritası yalnızca robotun önünü kapsar
    cells = np.zeros((40, 40), dtype=int)
    goal = Explorer(RADIUS, (0, 0), 10).choose(
        Grid.read(cells, RESOLUTION, 0.3, -1.0), (0.0, 0.0, 0.0))
    assert goal is not None and goal.final


def test_distance_limit_is_kept_and_told(rooms):
    _, explorer = rooms.explore((1.5, 1.5, 0.0), reach=4.0)
    assert explorer.beyond is True
    assert rooms.known(0, 0, 6, 6) > 0.95
    # Sınır alanın dışındaysa söylenecek bir şey yoktur
    whole = World(5, 5)
    assert whole.explore((2.5, 2.5, 0.0), reach=5.0)[1].beyond is False


def test_narrow_gap_and_noise_are_not_goals():
    world = World(12, 6)
    world.box(6, 0, 6.1, 6)
    world.box(6, 3, 6.1, 3.3, filled=False)     # robot sığmaz
    goals, explorer = world.explore((1.5, 1.5, 0.0))
    assert all(goal.pose[0] < 6 for goal in goals)
    assert explorer.beyond is False

    seen = World(5, 5)
    for yaw in (0, math.pi):
        seen.look((2.5, 2.5, yaw))
    seen.cells[20:23, 20:23] = -1       # boş alanda küçük delikler
    seen.cells[60, 40:43] = -1
    assert Explorer(RADIUS, (2.5, 2.5), 10).choose(seen.grid(), (2.5, 2.5, 0.0)) is None


def test_robot_does_not_go_under_a_rack():
    world = World(8, 6)
    # rack.py, LEGS: ayakların arası robotun kendisinden geniş ama dönemeyeceği kadar dardır
    for x, y in ((3.8, 2.62), (3.8, 3.38), (4.2, 2.62), (4.2, 3.38)):
        world.box(x - 0.025, y - 0.025, x + 0.025, y + 0.025)
    goals, _ = world.explore((1.5, 3.0, 0.0))
    assert all(math.dist(goal.pose[:2], (4.0, 3.0)) > 0.7 for goal in goals)
    assert world.known(0, 0, 8, 6) > 0.98


def test_a_place_that_never_opens_is_given_up(rooms):
    # Harita hiç büyümese de sonlu sürede biter
    goals, _ = rooms.explore((1.5, 1.5, 0.0), seen=False)
    assert 0 < len(goals) < 60

    # Yoldayken bir kapanıp bir açılan sınır da en çok birkaç kez denenir
    explorer, robot = Explorer(RADIUS, (1.5, 1.5), 100), (1.5, 1.5, 0.0)
    targets = []
    while (goal := explorer.choose(rooms.grid(), robot)) is not None:
        targets.append(goal.target)
        assert len(targets) < 200
    for target in targets:
        same = [t for t in targets if math.dist(t, target) < exploration.SAME_PLACE / 2]
        assert len(same) <= 2 * exploration.MAX_TRIES


def test_goal_closes_when_its_frontier_is_seen(rooms):
    for yaw in (0, math.pi):
        rooms.look((1.5, 1.5, yaw))
    explorer = Explorer(RADIUS, (1.5, 1.5), 100)
    goal = explorer.choose(rooms.grid(), (1.5, 1.5, 0.0))
    assert explorer.is_open(rooms.grid(), goal)
    blocked = rooms.grid()
    row, column = blocked.cells(goal.pose[:2])
    blocked.free[row, column], blocked.occupied[row, column] = False, True
    assert not explorer.is_open(blocked, goal)      # durulacak yerde engel çıktı
    rooms.cells = np.where(rooms.walls, 100, 0)
    assert not explorer.is_open(rooms.grid(), goal)


def test_far_goal_is_reached_through_stops():
    # Nav2'nin rota penceresinden uzaktaki sınıra ara duraklarla gidilir
    world = World(30, 3)
    world.cells = np.where(world.walls, 100, 0)
    world.cells[:, 560:] = -1
    explorer, robot, goals = Explorer(RADIUS, (1, 1.5), 100), (1.0, 1.5, 0.0), []
    while not goals or not goals[-1].final:
        goals.append(explorer.choose(world.grid(), robot))
        assert math.dist(goals[-1].pose[:2], robot[:2]) <= exploration.WINDOW * math.sqrt(2)
        robot = goals[-1].pose
    assert [goal.final for goal in goals] == [False, False, True]
    assert robot[0] > 26


def test_robot_next_to_a_wall_gets_out():
    world = World(8, 5)
    world.box(4, 0, 4.1, 5)
    robot = (3.7, 2.5, math.pi)     # duvara dönemeyeceği kadar yakın
    world.look(robot)
    goal = Explorer(RADIUS, robot, 100).choose(world.grid(), robot)
    assert goal.pose[0] < 3.7       # duvarın öbür yanı değil
