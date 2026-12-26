"""Filter and summarize a spreadsheet table. The agent chooses names and values, never SQL."""

from collections.abc import Sequence
from datetime import datetime, time
from decimal import Decimal, InvalidOperation
from typing import Any

import psycopg
from psycopg import sql

from docuparse.tools import (
    MAX_QUERY_LENGTH,
    InvalidRequest,
    _check_budget,
    _date,
    _dump,
    estimate_tokens,
)

COMPARISONS = {"=", "!=", "<", "<=", ">", ">="}
FUNCTIONS = {"count", "sum", "avg", "min", "max"}
MAX_CONDITIONS = 10
MAX_ACROSS = 60
MAX_ROWS = 200
MAX_TABLE_TOKENS = 4_000
DECIMALS = 6
MAX_NOTES = 400


class _Table:
    def __init__(self, columns: list[dict[str, str]]):
        self.columns = columns
        self.positions = {column["name"].casefold(): n for n, column in enumerate(columns)}

    def find(self, name: str) -> int:
        position = self.positions.get(" ".join(str(name).split()).casefold())
        if position is None:
            names = ", ".join(column["name"] for column in self.columns)
            raise InvalidRequest(f"no column {str(name)[:60]!r}. Columns: {names[:1_500]}")
        return position

    def kind(self, position: int) -> str:
        return self.columns[position]["kind"]

    def value(self, position: int) -> sql.Composable:
        text = sql.SQL("(cells ->> {})").format(sql.Literal(position))
        return sql.SQL("{}::numeric").format(text) if self.kind(position) == "number" else text


def _condition(table: _Table, condition: dict[str, Any]) -> sql.Composable:
    if set(condition) != {"column", "op", "value"}:
        raise InvalidRequest('each filter needs exactly "column", "op" and "value"')
    position, op, value = table.find(condition["column"]), condition["op"], condition["value"]
    name, kind, column = table.columns[position]["name"], table.kind(position), table.value(position)
    if value is None:
        if op not in ("=", "!="):
            raise InvalidRequest("null only works with = and !=")
        return sql.SQL("{} IS NULL" if op == "=" else "{} IS NOT NULL").format(column)
    if isinstance(value, bool) or not isinstance(value, str | int | float) or len(str(value)) > MAX_QUERY_LENGTH:
        raise InvalidRequest(f"the value for {name!r} must be a short text, a number or null")
    if "\0" in str(value):
        raise InvalidRequest(f"the value for {name!r} has an invalid character")
    if not isinstance(op, str) or op not in COMPARISONS | {"contains"}:
        raise InvalidRequest(f"unknown op {str(op)[:20]!r}. Use contains, {', '.join(sorted(COMPARISONS))}")
    if op == "contains":
        return sql.SQL("position(docuparse.fold({}) IN docuparse.fold({})) > 0").format(
            sql.Literal(str(value)), sql.SQL("(cells ->> {})").format(sql.Literal(position))
        )
    if kind == "number":
        try:
            number = Decimal(str(value))
        except InvalidOperation:
            number = Decimal("nan")
        if not number.is_finite():
            raise InvalidRequest(f"{name!r} is a column of numbers; {str(value)[:40]!r} is not a number")
        operand: sql.Composable = sql.Literal(number)
    elif kind == "date":
        try:
            moment = datetime.fromisoformat(str(value))
        except ValueError:
            raise InvalidRequest(f"{name!r} is a column of dates; write them as YYYY-MM-DD") from None
        # Written as the cells are: only the day when there is no time.
        moment = moment.replace(tzinfo=None)
        operand = sql.Literal((moment.date() if moment.time() == time() else moment).isoformat())
    else:  # Accents and capitals do not matter
        column = sql.SQL("docuparse.fold({})").format(column)
        operand = sql.SQL("docuparse.fold({})").format(sql.Literal(str(value)))
    if op == "!=":
        return sql.SQL("{} IS DISTINCT FROM {}").format(column, operand)
    return sql.SQL("{} {} {}").format(column, sql.SQL(op), operand)


def _across(table: _Table, function: str, aggregate: dict[str, Any]) -> tuple[str, sql.Composable]:
    """One result over several columns, for tables with a column per month or per city."""
    names = aggregate["columns"]
    if aggregate.get("column") is not None or not isinstance(names, list) or not 1 <= len(names) <= MAX_ACROSS:
        raise InvalidRequest(f'use either "column" or "columns", a list of 1 to {MAX_ACROSS} names')
    positions = list(dict.fromkeys(table.find(name) for name in names))
    for position in positions:
        if table.kind(position) != "number":
            raise InvalidRequest(f"{table.columns[position]['name']!r} is not a column of numbers")
    values = [table.value(position) for position in positions]
    counted = sql.SQL(" + ").join(sql.SQL("count({})").format(value) for value in values)
    # Empty cells are left out, as they are within a single column.
    added = sql.SQL(" + ").join(sql.SQL("coalesce(sum({}), 0)").format(value) for value in values)
    expression = {
        "count": sql.SQL("({})").format(counted),
        "sum": sql.SQL("CASE WHEN {} > 0 THEN {} END").format(counted, added),
        "avg": sql.SQL("({}) / nullif({}, 0)").format(added, counted),
        "min": sql.SQL("least({})").format(sql.SQL(", ").join(sql.SQL("min({})").format(v) for v in values)),
        "max": sql.SQL("greatest({})").format(sql.SQL(", ").join(sql.SQL("max({})").format(v) for v in values)),
    }[function]
    first, last = (table.columns[position]["name"] for position in (positions[0], positions[-1]))
    label = first if len(positions) == 1 else f"{len(positions)} columns, {first} to {last}"
    return f"{function}({label})", expression


def _plain(value: object) -> object:
    if isinstance(value, Decimal):
        rounded = round(value, DECIMALS)
        return int(rounded) if rounded == rounded.to_integral_value() else float(rounded)
    return value


def query_table(
    connection: psycopg.Connection,
    table_id: int,
    columns: Sequence[str] | None = None,
    filters: Sequence[dict[str, Any]] | None = None,
    group_by: Sequence[str] | None = None,
    aggregates: Sequence[dict[str, Any]] | None = None,
    order_by: str | None = None,
    descending: bool = False,
    offset: int = 0,
    limit: int = 50,
    max_tokens: int = 1_500,
) -> str:
    """Rows, or totals by group, as compact JSON, never above `max_tokens`."""
    _check_budget(max_tokens, MAX_TABLE_TOKENS)
    if not 1 <= limit <= MAX_ROWS or offset < 0:
        raise InvalidRequest(f"limit must be between 1 and {MAX_ROWS}, and offset at least 0")
    if any(len(values or ()) > MAX_CONDITIONS for values in (filters, group_by, aggregates)):
        raise InvalidRequest(f"at most {MAX_CONDITIONS} filters, groups or aggregates")
    if columns and (group_by or aggregates):
        raise InvalidRequest("use columns to list rows, or group_by and aggregates for totals, not both")
    if group_by and not aggregates:
        raise InvalidRequest("group_by needs at least one aggregate")
    found = connection.execute(
        "SELECT columns, notes, section.path, document.slug, document.document_date, document.version FROM docuparse.data_table"
        " JOIN docuparse.section ON section.client_id = data_table.client_id AND section.id = section_id"
        " JOIN docuparse.document ON document.client_id = section.client_id AND document.id = document_id"
        " WHERE section_id = %s::numeric",
        (table_id,),
    ).fetchone()
    if found is None:
        raise InvalidRequest(f"{table_id} is not a table; search marks tables with \"table\"")
    stored, notes, path, document, dated, version = found
    table = _Table(stored)

    outputs: list[tuple[str, sql.Composable]] = []
    grouping: list[sql.Composable] = []
    if aggregates:
        for name in group_by or ():
            position = table.find(name)
            outputs.append((stored[position]["name"], table.value(position)))
            grouping.append(table.value(position))
        for aggregate in aggregates:
            function, name = aggregate.get("function"), aggregate.get("column")
            if not isinstance(function, str) or function not in FUNCTIONS or set(aggregate) - {"function", "column", "columns"}:
                raise InvalidRequest(
                    f'an aggregate has "function" ({", ".join(sorted(FUNCTIONS))}) and "column" or "columns"'
                )
            if "columns" in aggregate:
                outputs.append(_across(table, function, aggregate))
                continue
            if name is None:
                if function != "count":
                    raise InvalidRequest(f"{function} needs a column")
                outputs.append(("count", sql.SQL("count(*)")))
                continue
            position = table.find(name)
            if function in ("sum", "avg") and table.kind(position) != "number":
                raise InvalidRequest(f"{function} needs a column of numbers; {name!r} is {table.kind(position)}")
            expression = sql.SQL("{}({})").format(sql.SQL(function), table.value(position))
            outputs.append((f"{function}({stored[position]['name']})", expression))
    else:
        chosen = [table.find(name) for name in columns] if columns else range(len(stored))
        outputs = [(stored[position]["name"], table.value(position)) for position in chosen]

    order = [sql.SQL("min(position)" if grouping else "position")] if grouping or not aggregates else []
    if order_by is not None:
        names = [name.casefold() for name, _ in outputs]
        wanted = " ".join(order_by.split()).casefold()
        if wanted in names:
            first = outputs[names.index(wanted)][1]
        elif aggregates:
            raise InvalidRequest(f"order_by must be one of: {', '.join(name for name, _ in outputs)}")
        else:
            first = table.value(table.find(order_by))
        direction = sql.SQL(" DESC NULLS LAST" if descending else " ASC NULLS LAST")
        order.insert(0, first + direction)

    # Rows of this table first: other tables may keep text where this one has numbers.
    query = sql.SQL(
        "WITH own AS MATERIALIZED (SELECT position, cells FROM docuparse.data_row WHERE section_id = {table}),"
        " result AS (SELECT {outputs}, count(*) OVER () FROM own {where} {group} {order} LIMIT {limit}"
        " OFFSET {offset}) SELECT * FROM result"
    ).format(
        table=sql.Literal(table_id),
        outputs=sql.SQL(", ").join(
            sql.SQL("{} AS {}").format(expression, sql.Identifier(f"c{n}")) for n, (_, expression) in enumerate(outputs)
        ),
        where=sql.SQL("WHERE ") + sql.SQL(" AND ").join(_condition(table, f) for f in filters)
        if filters
        else sql.SQL(""),
        group=sql.SQL("GROUP BY ") + sql.SQL(", ").join(grouping) if grouping else sql.SQL(""),
        order=sql.SQL("ORDER BY ") + sql.SQL(", ").join(order) if order else sql.SQL(""),
        limit=sql.Literal(limit),
        offset=sql.Literal(offset),
    )
    rows = connection.execute(query).fetchall()

    if not rows and offset:
        raise InvalidRequest("offset is beyond the last row; start again from 0")
    total = rows[0][-1] if rows else 0
    response: dict = {"document": document, **_date(dated), "version": version, "table": path}
    if notes:
        response["notes"] = notes if len(notes) <= MAX_NOTES else notes[: MAX_NOTES - 1] + "…"
    response |= {"columns": [name for name, _ in outputs], "total": total, "rows": []}
    if estimate_tokens(_dump(response)) > max_tokens:
        raise InvalidRequest("max_tokens is too small for this table; use at least 600")
    for number, row in enumerate(rows, offset + 1):
        response["rows"].append([_plain(value) for value in row[:-1]])
        more = {"next_offset": number} if number < total else {}
        if estimate_tokens(_dump(response | more)) > max_tokens:
            response["rows"].pop()
            if not response["rows"]:
                raise InvalidRequest("max_tokens is too small for one row; ask for fewer columns")
            return _dump(response | {"next_offset": number - 1})
    return _dump(response | ({"next_offset": offset + len(rows)} if offset + len(rows) < total else {}))
