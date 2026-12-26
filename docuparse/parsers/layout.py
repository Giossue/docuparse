"""Put the lines of a page in reading order. Files often store tables after the rest of the page."""

from bisect import bisect_right
from collections.abc import Sequence
from typing import NamedTuple

SAME_ROW = 3.0  # Points of height within which two lines are side by side
MIN_COLUMN_LINES = 5
MAX_CROSSING_SHARE = 0.5


class Box(NamedTuple):
    left: float
    top: float  # Grows upwards, as in PDF files
    right: float


def _find_gutter(boxes: Sequence[Box]) -> float | None:
    """A vertical line that separates two columns, crossed only by a few titles or wide tables."""
    left, right = min(box.left for box in boxes), max(box.right for box in boxes)
    width = right - left
    lefts, rights = sorted(box.left for box in boxes), sorted(box.right for box in boxes)
    best = None
    for start in dict.fromkeys(lefts):
        if not left + width * 0.3 <= start <= left + width * 0.7:
            continue
        gutter = start - 1
        before = bisect_right(rights, gutter)
        after = len(boxes) - bisect_right(lefts, gutter)
        crossing = len(boxes) - before - after
        if min(before, after) < MIN_COLUMN_LINES or crossing > len(boxes) * MAX_CROSSING_SHARE:
            continue
        if best is None or (crossing, -min(before, after)) < best[0]:
            best = (crossing, -min(before, after)), gutter
    return best and best[1]


def _top_down(indexes: Sequence[int], boxes: Sequence[Box]) -> list[int]:
    ordered: list[int] = []
    row: list[int] = []
    for index in sorted(indexes, key=lambda i: -boxes[i].top):
        if row and boxes[row[0]].top - boxes[index].top > SAME_ROW:
            ordered += sorted(row, key=lambda i: boxes[i].left)
            row = []
        row.append(index)
    return ordered + sorted(row, key=lambda i: boxes[i].left)


def reading_order(boxes: Sequence[Box]) -> list[int]:
    """Positions of the lines from top to bottom, one column after the other."""
    if not boxes:
        return []
    everything = range(len(boxes))
    gutter = _find_gutter(boxes)
    if gutter is None:
        return _top_down(everything, boxes)
    order: list[int] = []
    crossing = [i for i in everything if boxes[i].left <= gutter < boxes[i].right]
    wide_lines = set(crossing)
    remaining = [i for i in everything if i not in wide_lines]
    for wide in [*_top_down(crossing, boxes), None]:
        above = [wide is None or boxes[i].top > boxes[wide].top for i in remaining]
        band = [i for i, inside in zip(remaining, above, strict=True) if inside]
        remaining = [i for i, inside in zip(remaining, above, strict=True) if not inside]
        order += _top_down([i for i in band if boxes[i].right <= gutter], boxes)
        order += _top_down([i for i in band if boxes[i].left > gutter], boxes)
        if wide is not None:
            order.append(wide)
    return order
