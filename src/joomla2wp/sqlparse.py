# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""Parse mysqldump / phpMyAdmin SQL dumps (INSERT and CREATE TABLE)."""

from __future__ import annotations

import gzip
import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable

_MYSQL_UNESCAPE = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "0": "\0",
    "b": "\b",
    "Z": "\x1a",
    '"': '"',
    "'": "'",
    "\\": "\\",
    "%": "%",
    "_": "_",
}


def unescape_mysql(value: str) -> str:
    out = []
    i = 0
    while i < len(value):
        if value[i] == "\\" and i + 1 < len(value):
            out.append(_MYSQL_UNESCAPE.get(value[i + 1], value[i + 1]))
            i += 2
        else:
            out.append(value[i])
            i += 1
    return "".join(out)


def parse_insert_rows(sql: str):
    """Parse one or more INSERT INTO `t` [`(cols)`] VALUES (...), (...); chunks.

    Yields (table_name, row) where row is a dict when columns are present, else a list.
    """
    rows_out = []
    pos = 0
    while True:
        match = re.search(
            r"INSERT INTO `([^`]+)`\s*(?:\((.*?)\)\s*)?VALUES\s*",
            sql[pos:],
            re.I | re.S,
        )
        if not match:
            break
        table = match.group(1)
        cols = None
        if match.group(2):
            cols = [c.strip().strip("`") for c in match.group(2).split(",")]
        i = pos + match.end()
        n = len(sql)
        while i < n:
            while i < n and sql[i] in " \t\r\n":
                i += 1
            if i >= n:
                break
            if sql[i] == ";":
                i += 1
                break
            if sql[i] == ",":
                i += 1
                continue
            if sql[i] != "(":
                break
            i += 1
            row = []
            while i < n:
                while i < n and sql[i] in " \t\r\n":
                    i += 1
                if i >= n:
                    break
                if sql[i] == ")":
                    i += 1
                    if cols and len(row) == len(cols):
                        rows_out.append((table, dict(zip(cols, row))))
                    else:
                        if cols:
                            padded = row + [None] * (len(cols) - len(row))
                            rows_out.append((table, dict(zip(cols, padded))))
                        else:
                            rows_out.append((table, row))
                    break
                if sql.startswith("NULL", i) and (i + 4 == n or sql[i + 4] in ",) \t\r\n"):
                    row.append(None)
                    i += 4
                elif sql[i] in "'\"":
                    quote = sql[i]
                    i += 1
                    buf = []
                    while i < n:
                        ch = sql[i]
                        if ch == "\\" and i + 1 < n:
                            buf.append(sql[i : i + 2])
                            i += 2
                            continue
                        if ch == quote:
                            if i + 1 < n and sql[i + 1] == quote:
                                buf.append(quote)
                                i += 2
                                continue
                            i += 1
                            break
                        buf.append(ch)
                        i += 1
                    row.append(unescape_mysql("".join(buf)))
                elif sql[i : i + 2] in ("0x", "0X") or sql.startswith("_binary", i):
                    j = i
                    if sql.startswith("_binary", i):
                        i += 7
                        while i < n and sql[i] in " \t":
                            i += 1
                    else:
                        i += 2
                        while i < n and sql[i] not in ",) \t\r\n":
                            i += 1
                    row.append(sql[j:i])
                else:
                    j = i
                    if sql[i] in "+-":
                        i += 1
                    while i < n and sql[i] not in ",) \t\r\n":
                        i += 1
                    tok = sql[j:i]
                    if re.fullmatch(r"[-+]?\d+", tok or ""):
                        row.append(int(tok))
                    elif re.fullmatch(r"[-+]?\d+\.\d+", tok or ""):
                        row.append(float(tok))
                    else:
                        row.append(tok)
                while i < n and sql[i] in " \t\r\n":
                    i += 1
                if i < n and sql[i] == ",":
                    i += 1
                    continue
            else:
                break
        pos = i
    return rows_out


_CREATE_RE = re.compile(r"CREATE TABLE `([^`]+)` \((.*?)\n\)", re.S)
_COL_RE = re.compile(r"^\s*`([^`]+)`", re.M)

# Tables read from a Joomla dump. Names are without the site prefix.
NEEDED_TABLES = (
    "content",
    "categories",
    "menu",
    "menu_types",
    "modules",
    "modules_menu",
    "users",
    "contact_details",
    "tags",
    "contentitem_tag_map",
    "extensions",
)

# Suffixes used to detect the Joomla table prefix.
_DETECT_SUFFIXES = ("content", "categories", "menu", "users")


def parse_create_columns(sql: str) -> dict[str, list[str]]:
    return {m.group(1): _COL_RE.findall(m.group(2)) for m in _CREATE_RE.finditer(sql)}


def detect_prefix(table_names: Iterable[str]) -> str:
    names = set(table_names)
    candidates = []
    for name in names:
        for suffix in _DETECT_SUFFIXES:
            if name.endswith(suffix):
                prefix = name[: -len(suffix)]
                if all((prefix + s) in names for s in ("content", "categories")):
                    candidates.append(prefix)
                break
    if not candidates:
        raise ValueError(
            "Could not detect a Joomla table prefix. "
            "The dump must contain prefixed `content` and `categories` tables. "
            "Pass table_prefix in the config if detection fails."
        )
    # Prefer the longest prefix that covers the most needed tables.
    def score(prefix: str) -> tuple[int, int]:
        hit = sum(1 for t in NEEDED_TABLES if prefix + t in names)
        return (hit, len(prefix))

    candidates = sorted(set(candidates), key=score, reverse=True)
    return candidates[0]


def read_sql_text(path: Path) -> str:
    path = Path(path)
    if str(path).endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8", errors="strict") as fh:
            return fh.read()
    return path.read_text(encoding="utf-8", errors="strict")


def load_joomla_tables(sql: str, table_prefix: str | None = None) -> tuple[str, dict[str, list[dict]]]:
    """Return (prefix, {short_table_name: [row dict, ...]})."""
    creates = parse_create_columns(sql)
    prefix = table_prefix if table_prefix is not None else detect_prefix(creates.keys() or _insert_tables(sql))
    if not creates:
        # Some dumps omit CREATE TABLE; fall back to INSERT table names.
        creates = {}
        prefix = table_prefix if table_prefix is not None else detect_prefix(_insert_tables(sql))
    want = "|".join(re.escape(t) for t in NEEDED_TABLES)
    pattern = re.compile(r"INSERT INTO `(%s(?:%s))`.*?;\n" % (re.escape(prefix), want), re.S)
    tables = defaultdict(list)
    for match in pattern.finditer(sql if sql.endswith("\n") else sql + "\n"):
        chunk = match.group(0)
        for table, row in parse_insert_rows(chunk):
            short = table[len(prefix) :]
            if isinstance(row, list):
                cols = creates.get(table)
                if not cols:
                    raise ValueError(
                        "INSERT into `%s` has no column list and no CREATE TABLE was found" % table
                    )
                row = dict(zip(cols, row))
            tables[short].append(row)
    return prefix, dict(tables)


def _insert_tables(sql: str) -> list[str]:
    return re.findall(r"INSERT INTO `([^`]+)`", sql, flags=re.I)
