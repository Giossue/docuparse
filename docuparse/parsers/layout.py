"""Put the lines of a page in reading order. Files often store tables after the rest of the page."""

from collections.abc import Sequence
from typing import NamedTuple

SAME_ROW = 3.0  # Points of height within which two lines are side by side
MIN_COLUMN_LINES = 5
MAX_CROSSING_SHARE = 0.25


class Box(NamedTuple):
    left: float
    top: float  # Grows upwards, as in PDF files
    right: float


def _find_gutter(boxes: Sequence[Box]) -> float | None:
    """A vertical line that separates two columns, crossed only by a few titles or wide tables."""
    left, right = min(box.left for box in boxes), max(box.right for box in boxes)
    width = right - left
    best = None
    for start in sorted({box.left for box in boxes}):
        if not left + width * 0.3 <= start <= left + width * 0.7:
            continue
        gutter = start - 1
        before = sum(box.right <= gutter for box in boxes)
        after = sum(box.left > gutter for box in boxes)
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
    remaining = [i for i in everything if i not in set(crossing)]
    for wide in [*_top_down(crossing, boxes), None]:
        band = [i for i in remaining if wide is None or boxes[i].top > boxes[wide].top]
        remaining = [i for i in remaining if i not in set(band)]
        order += _top_down([i for i in band if boxes[i].right <= gutter], boxes)
        order += _top_down([i for i in band if boxes[i].left > gutter], boxes)
        if wide is not None:
            order.append(wide)
    return order
