"""Read the store column: what can be bought, where to click, and the Buy/Sell setting.

The store is a stack of sections, each topped by a plank of wood: switches,
research and the vault (all optional), then upgrades, then buildings. The planks
are found first and everything else is measured from the last two, so rows that
come and go above don't matter. Switches, research and the vault are left out on
purpose, as buying from them can change the whole game.
"""

from dataclasses import dataclass

import cv2
import numpy as np

WIDTH = 300
PLANK = 16
BAR = 32  # the strip with Buy, Sell, 1, 10 and 100
ROW = 64
CRATE = 60
MAX_BUILDINGS = 20

# Red channel of the plank picture, top to bottom.
WOOD = np.float32([36, 137, 76, 115, 106, 129, 138, 151, 168, 160, 158, 143, 121, 105, 162, 35])


@dataclass(frozen=True)
class Item:
    """A building or upgrade. Affordable means its price is green or its frame is lit."""

    index: int
    x: int
    y: int
    affordable: bool


@dataclass(frozen=True)
class Store:
    buildings: list[Item]
    upgrades: list[Item]
    buying: bool | None  # True in Buy mode, False in Sell mode, None when unsure
    amount: int | None  # 1, 10 or 100, or None when unsure or set to "all"
    buy_button: tuple[int, int]
    one_button: tuple[int, int]


def read_store(image):
    """Read a BGR picture of the game window. Returns None if the store isn't in full view."""
    if image.shape[1] < WIDTH:
        return None
    planks = find_planks(image)
    if len(planks) < 2:
        return None
    upgrades_top, buildings_top = planks[-2] + PLANK, planks[-1] + PLANK
    rows_top = buildings_top + BAR
    left = find_left(image, rows_top)
    if left is None:
        return None
    column = image[:, left : left + WIDTH].astype(np.int16)
    buildings = read_buildings(column, left, rows_top)
    if not buildings:
        return None
    bar = column[buildings_top:rows_top].max(axis=2)
    return Store(
        buildings=buildings,
        upgrades=read_upgrades(column[: planks[-1]], left, upgrades_top),
        buying=read_mode(bar, [column[rows_top + ROW * b.index :][:ROW] for b in buildings]),
        amount=read_amount(bar),
        buy_button=(left + 30, buildings_top + 8),
        one_button=(left + 90, buildings_top + 16),
    )


def find_planks(image):
    """Top edge of every wooden plank, ignoring ones dimmed by a pop-up."""
    profile = image[:, -200:-40].mean(axis=1, dtype=np.float32)
    if len(profile) < PLANK:
        return []
    red = profile[:, 2:]
    score = cv2.matchTemplate(red, WOOD[:, None], cv2.TM_CCOEFF_NORMED)[:, 0]
    middle = profile[8 : 8 + len(score)]
    wooden = (score > 0.97) & (middle[:, 2] > 130) & (middle[:, 2] > middle[:, 0] * 1.4)
    return [int(y) for y in np.flatnonzero(wooden)]


def find_left(image, rows_top):
    """Left edge of the store: the first building row ends where the dark scrollbar starts."""
    row = image[rows_top + 8 : rows_top + ROW - 8, -30:]
    if row.shape[0] < ROW - 16:
        return None
    columns = row.max(axis=2).mean(axis=0)
    edges = np.flatnonzero((columns[:-1] > 60) & (columns[1:] < 35))
    left = image.shape[1] - WIDTH - (len(columns) - 1 - edges[0] if len(edges) else 0)
    return int(left) if left >= 0 else None


def read_buildings(column, left, top):
    """Every building shows a price: green if affordable, red if not."""
    buildings = []
    for index in range(MAX_BUILDINGS):
        y = top + index * ROW
        if y + ROW > len(column):
            break
        price = column[y + 30 : y + 58, 84:230]
        blue, green, red = price[:, :, 0], price[:, :, 1], price[:, :, 2]
        greens = np.count_nonzero((green - red > 50) & (green - blue > 50))
        reds = np.count_nonzero((red - green > 50) & (red - blue > 40))
        if max(greens, reds) >= 6:
            buildings.append(Item(index, left + WIDTH // 2, y + ROW // 2, bool(greens > reds)))
    return buildings


def read_upgrades(column, left, top):
    """Crates sit five to a row at the bottom of their section, under any "buy all" bar."""
    upgrades = []
    top += (len(column) - top) % CRATE
    for y in range(top, len(column), CRATE):
        for x in range(0, WIDTH, CRATE):
            # A crate moves up a pixel while the mouse is over it.
            frame = frame_brightness(column, x, y) or frame_brightness(column, x, y - 1)
            if frame:
                centre = left + x + CRATE // 2, y + CRATE // 2
                upgrades.append(Item(len(upgrades), *centre, bool(frame > 185)))
    return upgrades


def frame_brightness(column, x, y):
    """Brightness of the bright line around a crate, or None if there is no crate."""
    crate = column[y : y + CRATE, x : x + CRATE, 2]
    long, near, far = slice(8, -8), slice(0, 4), slice(-1, -5, -1)
    sides = np.array([
        crate[near, long].mean(axis=1), crate[far, long].mean(axis=1),
        crate[long, near].mean(axis=0), crate[long, far].mean(axis=0),
    ])
    line = sides[:, 2]
    is_crate = np.all(line - sides[:, 0] > 50) and np.all(line >= sides.max(axis=1))
    if not is_crate or np.ptp(line) > 40:
        return None
    return line.mean()


def is_lit(label):
    """The chosen setting is drawn white, the others half as bright."""
    return label.max() > 200


def read_mode(bar, rows):
    """True for Buy and False for Sell, only if the labels and the building rows agree."""
    buy, sell = is_lit(bar[1:15, 2:58]), is_lit(bar[17:31, 2:58])
    # In Sell mode every building gets a red glow around its edge.
    glows = [np.mean(row[8:-8, -3:, 2] - row[8:-8, -3:, 1]) > 25 for row in rows]
    if buy and not sell and not any(glows):
        return True
    if sell and not buy and all(glows):
        return False
    return None


def read_amount(bar):
    lit = [is_lit(bar[8:26, x + 2 : x + 58]) for x in range(60, WIDTH, 60)]
    if sum(lit) != 1:
        return None
    return (1, 10, 100, None)[lit.index(True)]
