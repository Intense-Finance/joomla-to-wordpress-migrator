# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
from joomla2wp.sqlparse import parse_insert_rows, unescape_mysql, detect_prefix, load_joomla_tables


def test_unescape_mysql():
    assert unescape_mysql(r"a\nb\t\'c\\") == "a\nb\t'c\\"


def test_parse_insert_with_columns():
    sql = "INSERT INTO `t` (`id`, `title`) VALUES (1, 'Hello'), (2, 'O\\'Hara');\n"
    rows = parse_insert_rows(sql)
    assert rows[0] == ("t", {"id": 1, "title": "Hello"})
    assert rows[1][1]["title"] == "O'Hara"


def test_parse_insert_null_and_numbers():
    sql = "INSERT INTO `t` VALUES (1, NULL, 3.5, 'x');\n"
    rows = parse_insert_rows(sql)
    assert rows[0][1] == [1, None, 3.5, "x"]


def test_detect_prefix():
    assert detect_prefix(["abc_content", "abc_categories", "abc_menu"]) == "abc_"
    assert detect_prefix(["content", "categories"]) == ""


def test_load_fixture_prefix(fixture_dump, fixture_sql):
    prefix, tables = load_joomla_tables(fixture_sql)
    assert prefix == "abc_"
    assert len(tables["content"]) == 4
    assert len(tables["categories"]) == 5
    assert tables["users"][0]["username"] == "fixture-author"
