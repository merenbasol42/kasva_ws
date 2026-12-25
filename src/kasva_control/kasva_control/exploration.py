"""
Otomatik taramada gidilecek yeri seçer. ROS'tan bağımsızdır.

Haritada boş hücrelerin henüz görülmemiş yere değdiği yer sınırdır. Robot, bir sınırı yakından
görebileceği yere gider ve ona bakar; harita büyür, sınırlar ilerler. Gidilecek sınır kalmayınca
tarama biter.

Konumlar harita çerçevesinde, metre ve radyandır.
"""

from dataclasses import dataclass
import math

import cv2
import numpy as np

FREE, OCCUPIED = 19, 65     # doluluk yüzdesi: ilkine kadar boş, ikincisinden sonra dolu
VIEW = 1.5              # m, sınıra en çok bu kadar uzaktan bakılır
MIN_FRONTIER = 0.4      # m, bundan kısa sınırlar gürültü ya da robotun sığmayacağı aralıktır
MIN_UNKNOWN = 0.1       # m2, boş alanın içinde kalan bundan küçük boşluklar görülmüş sayılır
SAME_PLACE = 0.4        # m, bakılan bir sınırın bu kadar yakını yeniden denenmez
MAX_TRIES = 3           # aynı yer en çok bu kadar kez hedef olur
TURN_COST = 0.5         # m/rad, arkadaki sınır bu kadar uzakmış gibi sayılır
WINDOW = 10.0           # m, Nav2'nin rota çizebildiği uzaklık (global_costmap: 24 m / 2)


@dataclass
class Goal:
    """Gidilecek yer."""

    pose: tuple         # (x, y, yaw), robotun duracağı yer
    target: tuple       # (x, y), görülecek sınır
    distance: float     # m, pose'a kadar yol
    final: bool         # False: sınır uzakta, pose yalnızca ara durak


@dataclass
class Grid:
    """Taranan harita. İlk satır en küçük y'dir."""

    free: np.ndarray
    occupied: np.ndarray
    resolution: float   # m
    x: float            # ilk hücrenin köşesi
    y: float

    @classmethod
    def read(cls, cells, resolution, x, y):
        """OccupancyGrid hücreleri: doluluk yüzdesi, bilinmiyorsa -1."""
        return cls((cells >= 0) & (cells <= FREE), cells >= OCCUPIED, resolution, x, y)

    def around(self, robot, radius):
        """
        Robotu da kapsayan harita; robotun altı boş sayılır.

        Lidar arkayı görmediği için robotun durduğu yer başta haritanın dışında kalabilir.
        Kenarda en az bir hücre bilinmeyen kalır, komşuya bakarken dışarı taşılmaz.
        """
        height, width = self.free.shape
        row, column = self.cells(robot[:2])
        edge = math.ceil(radius / self.resolution) + 1
        pad = ((max(edge - row, 1), max(row + edge + 1 - height, 1)),
               (max(edge - column, 1), max(column + edge + 1 - width, 1)))
        grid = Grid(np.pad(self.free, pad), np.pad(self.occupied, pad), self.resolution,
                    self.x - pad[1][0] * self.resolution, self.y - pad[0][0] * self.resolution)
        grid.free |= grid.within(robot, radius) & ~grid.occupied
        return grid

    def cells(self, points):
        """Noktaların satır ve sütunları."""
        x, y = np.moveaxis(np.asarray(points, dtype=float), -1, 0)
        return (np.floor((y - self.y) / self.resolution).astype(int),
                np.floor((x - self.x) / self.resolution).astype(int))

    def points(self, rows, columns):
        """Hücrelerin ortaları, (N, 2)."""
        return np.stack([self.x + (columns + 0.5) * self.resolution,
                         self.y + (rows + 0.5) * self.resolution], axis=-1)

    def within(self, center, radius):
        """center'a radius'tan yakın hücreler."""
        rows, columns = np.ogrid[:self.free.shape[0], :self.free.shape[1]]
        return np.hypot(self.x + (columns + 0.5) * self.resolution - center[0],
                        self.y + (rows + 0.5) * self.resolution - center[1]) <= radius

    def clearance(self, point):
        """Noktanın en yakın engele uzaklığı."""
        points = self.points(*np.nonzero(self.occupied))
        return np.linalg.norm(points - point[:2], axis=1).min(initial=np.inf)

    def distance_to(self, mask):
        """Her hücrenin mask'taki en yakın hücreye uzaklığı."""
        if not mask.any():
            return np.full(mask.shape, np.inf)
        return self.resolution * cv2.distanceTransform(
            (~mask).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE)

    def frontier(self):
        """Görülmemiş yere değen boş hücreler ve görülmemiş hücreler."""
        unknown = clusters(~self.free & ~self.occupied, MIN_UNKNOWN / self.resolution ** 2, 4)
        cross = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
        return self.free & cv2.dilate(unknown.astype(np.uint8), cross).astype(bool), unknown


class Explorer:
    """Bir taramanın hedeflerini seçer, sonuç alınamayan yerleri bir daha denemez."""

    def __init__(self, radius, start, reach):
        self.radius = radius    # m, robot bu yarıçapta bir dairede dönebilir; altına da girmez
        self.start = start      # taramanın başladığı yer
        self.reach = reach      # m, ondan en çok bu kadar uzaklaşılır
        self.beyond = False     # bu uzaklığın dışında gezilmemiş yer kaldı mı
        self.skipped = []
        self.chosen = []

    def skip(self, goal):
        self.skipped.append(goal.target)

    def choose(self, grid, robot):
        """Sıradaki hedef; gidilecek sınır kalmadıysa None."""
        while True:
            goal = self.nearest(grid, robot)
            if goal is None or not goal.final:
                return goal
            tries = sum(math.dist(goal.target, target) < SAME_PLACE for target in self.chosen)
            if tries < MAX_TRIES:
                self.chosen.append(goal.target)
                return goal
            self.skip(goal)     # harita orada bir açılıp bir kapanıyor

    def is_open(self, grid, goal):
        """Yoldayken hedef hâlâ geçerli mi: sınır görülmemiş, durulacak yer boş."""
        grid = grid.around(goal.pose, self.radius)
        frontier, _ = grid.frontier()
        return bool((frontier & grid.within(goal.target, SAME_PLACE)).any()
                    and not (grid.occupied & grid.within(goal.pose, self.radius)).any())

    def nearest(self, grid, robot):
        grid = grid.around(robot, self.radius)
        frontier, unknown = grid.frontier()
        for target in self.skipped:
            frontier &= ~grid.within(target, SAME_PLACE)
        steps = self.steps(grid, robot)
        # Robot bütünüyle görülmüş yerde durur, bilinmeyenin içindeki bir şeye değmez
        stand = np.isfinite(steps) & (grid.distance_to(~grid.free) >= self.radius)
        self.beyond = False
        if not stand.any():
            return None

        # Her sınır hücresine, durulabilecek en yakın yerden bakılır
        distance, labels = cv2.distanceTransformWithLabels(
            (~stand).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_5,
            labelType=cv2.DIST_LABEL_PIXEL)
        places = np.empty((labels.max() + 1, 2), dtype=int)
        places[labels[stand]] = np.argwhere(stand)
        frontier &= distance * grid.resolution <= VIEW
        cells = np.argwhere(frontier)
        cells = cells[self.visible(grid, places[labels[frontier]], cells)]
        frontier[:] = False
        frontier[tuple(cells.T)] = True
        cells = np.argwhere(clusters(frontier, MIN_FRONTIER / grid.resolution, 8))
        places = places[labels[tuple(cells.T)]]
        inside = grid.within(self.start, self.reach)[tuple(places.T)]
        self.beyond = bool((~inside).any())
        if not inside.any():
            return None

        cells, places = cells[inside], places[inside]
        points = grid.points(*cells.T)
        ahead = np.arctan2(points[:, 1] - robot[1], points[:, 0] - robot[0]) - robot[2]
        turns = np.abs(np.arctan2(np.sin(ahead), np.cos(ahead)))
        best = (steps[tuple(places.T)] + TURN_COST * turns).argmin()
        # Sınırın ucuna değil, o yakındaki parçasının ortasına bakılır
        near = np.linalg.norm(points - points[best], axis=1) < 1.0
        middle = points[near].mean(axis=0)
        best = np.where(near, np.linalg.norm(points - middle, axis=1), np.inf).argmin()
        return self.goal(grid, unknown, steps, tuple(places[best]), points[best], robot)

    def goal(self, grid, unknown, steps, place, target, robot):
        path = [place]      # hedeften robota doğru
        while steps[path[-1]] > 0:
            row, column = path[-1]
            around = steps[row - 1:row + 2, column - 1:column + 2]
            down, right = divmod(int(around.argmin()), 3)
            path.append((row + down - 1, column + right - 1))
        points = grid.points(*np.array(path).T)
        far = np.flatnonzero(np.abs(points - robot[:2]).max(axis=1) > WINDOW)
        if len(far):
            last = min(far[-1] + 1, len(path) - 1)
            x, y = points[last]
            yaw = math.atan2(points[last - 1][1] - y, points[last - 1][0] - x)
            return Goal((float(x), float(y), yaw), tuple(map(float, target)),
                        float(steps[path[last]]), False)
        x, y = points[0]
        seen = grid.points(*np.nonzero(unknown & grid.within(target, 0.5))).mean(axis=0)
        yaw = math.atan2(seen[1] - y, seen[0] - x)
        return Goal((float(x), float(y), yaw), tuple(map(float, target)),
                    float(steps[place]), True)

    def steps(self, grid, robot):
        """Robottan her hücreye gidilecek yol (m); gidilemeyen yerde sonsuz."""
        clear = grid.distance_to(grid.occupied)
        passable = grid.free & (clear >= self.radius)
        start = grid.cells(robot[:2])
        if not passable[start]:
            # Duvara yakın duruyor; oradan çıkabilsin ama duvarın öbür yanına geçemesin
            passable |= grid.free & (clear > 2 * grid.resolution) & grid.within(
                robot, 1.5 * self.radius)
        passable[start] = True
        width = passable.shape[1]
        passable = passable.ravel()
        steps = np.full(passable.size, np.inf)
        sides = np.array([1, -1, width, -width])
        corners = np.array([width + 1, width - 1, 1 - width, -1 - width])
        cells, count = np.array([start[0] * width + start[1]]), 0
        while len(cells):
            passable[cells] = False
            steps[cells] = count * grid.resolution
            count += 1
            # Köşeden geçiş iki adımda bir: yol, gerçek uzunluğundan çok sapmaz
            moves = sides if count % 2 else np.concatenate([sides, corners])
            cells = np.unique(cells[:, None] + moves)
            cells = cells[passable[cells]]
        return steps.reshape(grid.free.shape)

    @staticmethod
    def visible(grid, places, cells):
        """Bakılacak yerle sınır hücresinin arasında engel yok mu."""
        along = np.linspace(0.0, 1.0, 2 * math.ceil(VIEW / grid.resolution))
        line = places[:, None] + (cells - places)[:, None] * along[None, :, None]
        rows, columns = np.moveaxis(np.rint(line).astype(int), -1, 0)
        return ~grid.occupied[rows, columns].any(axis=1)


def clusters(mask, size, connectivity):
    """Birbirine değen hücre kümelerinden en az size hücreli olanlar."""
    _, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8), connectivity=connectivity)
    large = stats[:, cv2.CC_STAT_AREA] >= size
    large[0] = False    # maskenin dışı
    return large[labels]
