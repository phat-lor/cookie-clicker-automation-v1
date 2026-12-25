"""Spot things in a picture of the game by comparing it with the game's own art."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(1)  # leave the processor to the game

STORE_WIDTH = 300  # golden cookies never appear over the store column
OVERLAP = 72  # pixels


@dataclass(frozen=True)
class Target:
    kind: str
    x: int
    y: int
    score: float


def load_art(path):
    art = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if art is None:
        raise FileNotFoundError(f"Missing game art: {path}")
    if art.shape[2] == 3:
        art = np.dstack([art, np.full(art.shape[:2], 255, np.uint8)])
    return art


def transform(art, scale, angle=0.0):
    """Rotate and resize art around its centre. Returns (picture, solid-pixel mask)."""
    h, w = art.shape[:2]
    # Fade the colour under transparent pixels out so edges don't bleed when resized.
    alpha = art[:, :, 3:].astype(np.float32) / 255
    premultiplied = np.dstack([art[:, :, :3] * alpha, alpha * 255]).astype(np.float32)
    size = (max(8, round(w * scale)), max(8, round(h * scale)))
    small = cv2.resize(premultiplied, size, interpolation=cv2.INTER_AREA)
    if angle:
        turn = cv2.getRotationMatrix2D(((size[0] - 1) / 2, (size[1] - 1) / 2), angle, 1)
        small = cv2.warpAffine(small, turn, size, flags=cv2.INTER_LINEAR)
    coverage = small[:, :, 3:] / 255
    picture = np.clip(small[:, :, :3] / np.maximum(coverage, 1e-3), 0, 255).astype(np.uint8)
    mask = (coverage[:, :, 0] > 0.8).astype(np.uint8)
    return picture, mask


def match(image, template):
    """Similarity (-1..1) of the template at every position in the image."""
    picture, mask = template
    if image.shape[0] < picture.shape[0] or image.shape[1] < picture.shape[1]:
        return None
    result = cv2.matchTemplate(image, picture, cv2.TM_CCOEFF_NORMED, mask=cv2.merge([mask] * 3))
    result[~np.isfinite(result) | (result > 1.01)] = -1
    return result


def best(image, template):
    """Best match as (score, centre x, centre y)."""
    result = match(image, template)
    if result is None:
        return -1.0, 0.0, 0.0
    _, score, _, (x, y) = cv2.minMaxLoc(result)
    h, w = template[0].shape[:2]
    return score, x + w / 2, y + h / 2


class Vision:
    COARSE = 0.25  # quick look at quarter size
    FINE = 0.5  # careful second look at half size
    MAYBE = 0.55
    TINY = 1 / 6  # for a first glance, which takes a few hundredths of a second
    RUNNING = 0.65  # nothing else in the game comes near this
    MOVING = 0.62  # enough for a second look at something already recognised
    SURE = 0.72

    def __init__(self, image_dir):
        image_dir = Path(image_dir)
        self.art = {
            "golden cookie": load_art(image_dir / "goldCookie.png"),
            "wrath cookie": load_art(image_dir / "wrathCookie.png"),
            "reindeer": load_art(image_dir / "frostedReindeer.png"),
        }
        self.big_cookies = [
            load_art(image_dir / name) for name in ("perfectCookie.png", "imperfectCookie.png")
        ]
        santa = load_art(image_dir / "santa.png")
        # The open Santa panel cuts 16 pixels off the left of his picture.
        # The last frame, Final Claus, has nothing left to evolve.
        self.santas = [transform(santa[:96, i * 96 + 16 : i * 96 + 96], 1.0) for i in range(14)]

        cookie_poses = [(s, a) for s in (0.75, 0.9, 1.05, 1.2) for a in (-24, -12, 0, 12, 24)]
        reindeer_poses = [(s, a) for s in (0.92, 1.05) for a in (-8, 0, 8)]
        self.poses = {
            "golden cookie": cookie_poses,
            "wrath cookie": cookie_poses,
            "reindeer": reindeer_poses,
        }
        # A few poses are enough to notice something; confirm() then looks closely.
        tilted = [(s, a) for s in (0.8, 0.95, 1.12) for a in (-20, 0, 20)]
        self.tiny = {
            kind: [transform(self.art[kind], s * self.TINY, a)
                   for s, a in (reindeer_poses if kind == "reindeer" else tilted)]
            for kind in self.poses
        }
        self.coarse_reindeer = [transform(self.art["reindeer"], s * self.COARSE, a) for s, a in reindeer_poses]
        self._fine = {}
        self.big = None  # where the big cookie was: (shape of the picture, x, y, size, which art)

    def fine(self, kind, scale, angle):
        key = (kind, round(scale, 3), angle)
        if key not in self._fine:
            self._fine[key] = transform(self.art[kind], scale * self.FINE, angle)
        return self._fine[key]

    def big_template(self, art, size, shrink):
        key = ("big", art, size)
        if key not in self._fine:
            picture, mask = transform(self.big_cookies[art], size / self.big_cookies[art].shape[1] * shrink)
            # The pop-ups from clicking rise over this patch, and "+186.063 million" is nearly as wide as the cookie.
            h, w = mask.shape
            mask[: int(h * 0.62), int(w * 0.12) : int(w * 0.88)] = 0
            self._fine[key] = picture, mask
        return self._fine[key]

    def big_cookie(self, image):
        """Find the big cookie. Returns a Target and its radius, or None."""
        shrink = 0.25
        if self.big and self.big[0] == image.shape:  # it stays where it is, so a look there is nearly always enough
            _, x, y, size, art = self.big
            left, top = (max(0, int(place - size / 2) // 4 * 4 - 16) for place in (x, y))
            crop = cv2.resize(image[top : top + int(size) + 36, left : left + int(size) + 36], None, fx=shrink, fy=shrink,
                              interpolation=cv2.INTER_AREA)
            score, found_x, found_y = best(crop, self.big_template(art, size, shrink))
            if score >= 0.6:
                return Target("big cookie", round(left + found_x / shrink), round(top + found_y / shrink), score), size / 2
        left = cv2.resize(image[:, : max(200, image.shape[1] // 2)], None, fx=shrink, fy=shrink,
                          interpolation=cv2.INTER_AREA)

        def compare(art, sizes):
            return max((*best(left, self.big_template(art, size, shrink)), size, art) for size in sizes)

        found = max(compare(art, range(140, 300, 12)) for art in range(len(self.big_cookies)))
        size, art = found[3:]
        score, x, y, size, _ = max(found, compare(art, range(size - 8, size + 9, 4)))
        if score < 0.6:
            return None
        x, y, radius = x / shrink, y / shrink, size / 2
        self.big = image.shape, x, y, size, art
        return Target("big cookie", round(x), round(y), score), radius

    def shimmers(self, image, limit=8, kinds=("golden cookie", "wrath cookie", "reindeer"), part=0, parts=1):
        """Find golden cookies, wrath cookies and reindeer. With `parts`, look at only one of so many upright strips."""
        field = image[:, : max(1, image.shape[1] - STORE_WIDTH + 40)]
        wide = field.shape[1] / parts
        # The strips overlap by more than a cookie, so none is ever cut in two.
        start = max(0, int(part * wide) - OVERLAP) // 6 * 6
        strip = field[:, start : int((part + 1) * wide) + OVERLAP]
        small = cv2.resize(strip, None, fx=self.TINY, fy=self.TINY, interpolation=cv2.INTER_AREA)
        candidates = []
        for kind in kinds:
            heat = np.full(small.shape[:2], -1, np.float32)
            for template in self.tiny[kind]:
                result = match(small, template)
                if result is None:
                    continue
                h, w = template[0].shape[:2]
                area = heat[h // 2 : h // 2 + result.shape[0], w // 2 : w // 2 + result.shape[1]]
                np.maximum(area, result, out=area)
            for _ in range(limit):
                _, score, _, (x, y) = cv2.minMaxLoc(heat)
                if score < self.MAYBE:
                    break
                candidates.append((kind, start + x / self.TINY, y / self.TINY))
                cv2.circle(heat, (x, y), 6, -1, -1)
        found = [t for c in candidates if (t := self.confirm(field, *c))]
        found.sort(key=lambda t: -t.score)
        targets = []
        for t in found:
            if all((t.x - o.x) ** 2 + (t.y - o.y) ** 2 > 45**2 for o in targets):
                targets.append(t)
        return targets

    def confirm(self, image, kind, x, y):
        """Look closely around one point. Returns a Target if it is really there."""
        h, w = self.art[kind].shape[:2]
        reach_x, reach_y = int(w * 0.6 + 24), int(h * 0.6 + 24)
        left, top = max(0, int(x) - reach_x), max(0, int(y) - reach_y)
        crop = image[top : int(y) + reach_y, left : int(x) + reach_x]
        if min(crop.shape[:2]) < 40:
            return None
        crop = cv2.resize(crop, None, fx=self.FINE, fy=self.FINE, interpolation=cv2.INTER_AREA)

        def compare(poses):
            return max((*best(crop, self.fine(kind, *pose)), pose) for pose in poses)

        rough = compare(self.poses[kind])
        if rough[0] < self.MAYBE:
            return None
        scale, angle = rough[3]
        nudges = [(scale + ds, angle + da) for ds in (-0.06, 0, 0.06) for da in (-6, -3, 0, 3, 6)]
        score, cx, cy, _ = max(rough, compare(nudges))
        if score < self.SURE:
            return None
        return Target(kind, round(left + cx / self.FINE), round(top + cy / self.FINE), score)

    def running(self, image):
        """A glance at the whole window for a reindeer. Returns a Target or None."""
        field = image[:, : max(1, image.shape[1] - STORE_WIDTH + 40)]
        small = cv2.resize(field, None, fx=self.TINY, fy=self.TINY, interpolation=cv2.INTER_AREA)
        score, x, y = max(best(small, template) for template in self.tiny["reindeer"])
        if score < self.RUNNING:
            return None
        return Target("reindeer", round(x / self.TINY), round(y / self.TINY), score)

    def track(self, image, kind, x, y, left, right, up_down):
        """A quick look for something on the move near a point. Takes about a hundredth of a second."""
        h, w = self.art[kind].shape[:2]
        x0, y0 = max(0, int(x - w / 2 - left)), max(0, int(y - h / 2 - up_down))
        crop = image[y0 : int(y + h / 2 + up_down), x0 : int(x + w / 2 + right)]
        if crop.shape[0] < h * 0.8 or crop.shape[1] < w * 0.8:
            return None
        crop = cv2.resize(crop, None, fx=self.COARSE, fy=self.COARSE, interpolation=cv2.INTER_AREA)
        score, cx, cy = max(best(crop, template) for template in self.coarse_reindeer)
        if score < self.MOVING:
            return None
        return Target(kind, round(x0 + cx / self.COARSE), round(y0 + cy / self.COARSE), score)

    def santa_button(self, image):
        """Find the Evolve button. Only visible while the Santa panel is open."""
        top = max(0, image.shape[0] - 260)
        corner = image[top:, :90]
        score, _, y = max(best(corner, santa) for santa in self.santas)
        if score < 0.85:
            return None
        # The button sits below and to the right of Santa's picture.
        return Target("present", 172, round(top + y + 78), score)
