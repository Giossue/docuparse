import time

from docuparse.parsers.layout import Box, reading_order


def column(left: float, right: float, tops: range) -> list[Box]:
    return [Box(left, top, right) for top in tops]


def test_one_column_goes_from_top_to_bottom():
    boxes = [Box(50, 700, 300), Box(50, 650, 500), Box(50, 680, 90)]
    assert reading_order(boxes) == [0, 2, 1]


def test_side_by_side_pieces_read_from_left_to_right():
    boxes = [Box(300, 701, 350), Box(50, 700, 90), Box(50, 680, 90)]
    assert reading_order(boxes) == [1, 0, 2]


def test_columns_are_read_one_after_the_other_and_late_tables_return_to_their_place():
    left, right = column(60, 280, range(700, 600, -10)), column(310, 530, range(700, 600, -10))
    table = [Box(65, 595, 270), Box(65, 585, 270)]
    boxes = [*left, *right, *table]
    assert reading_order(boxes) == [*range(10), 20, 21, *range(10, 20)]


def test_a_title_across_both_columns_separates_what_is_above_and_below():
    top = column(60, 280, range(700, 650, -10)) + column(310, 530, range(700, 650, -10))
    bottom = column(60, 280, range(600, 550, -10)) + column(310, 530, range(600, 550, -10))
    boxes = [*bottom, Box(60, 625, 530), *top]
    assert reading_order(boxes) == [*range(11, 21), 10, *range(10)]


def test_an_empty_page_is_fine():
    assert reading_order([]) == []


def test_a_wide_table_does_not_mix_the_columns_around_it():
    left, right = column(60, 280, range(700, 640, -10)), column(310, 530, range(700, 640, -10))
    table = column(60, 530, range(600, 510, -10))
    assert reading_order([*left, *table, *right]) == [*range(6), *range(15, 21), *range(6, 15)]


def test_a_page_with_thousands_of_lines_is_ordered_quickly():
    boxes = [Box(50 + n % 997 / 2, 800 - n / 10, 60 + n % 997 / 2) for n in range(8_000)]
    started = time.perf_counter()
    assert sorted(reading_order(boxes)) == list(range(8_000))
    assert time.perf_counter() - started < 2
