# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
from joomla2wp.php import php_serialize


def test_php_serialize_scalars():
    assert php_serialize(None) == "N;"
    assert php_serialize(True) == "b:1;"
    assert php_serialize(False) == "b:0;"
    assert php_serialize(2) == "i:2;"
    assert php_serialize("ab") == 's:2:"ab";'


def test_php_serialize_utf8_byte_length():
    assert php_serialize("é") == 's:2:"é";'


def test_php_serialize_array():
    assert php_serialize({"author": True}) == 'a:1:{s:6:"author";b:1;}'
    assert php_serialize([""]) == 'a:1:{i:0;s:0:"";}'
