# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""PHP serialize() for WordPress option / meta values."""

from __future__ import annotations


def php_serialize(value) -> str:
    if value is None:
        return "N;"
    if isinstance(value, bool):
        return "b:%d;" % int(value)
    if isinstance(value, int):
        return "i:%d;" % value
    if isinstance(value, float):
        return "d:%s;" % repr(value)
    if isinstance(value, str):
        encoded = value.encode("utf-8")
        return 's:%d:"%s";' % (len(encoded), value)
    if isinstance(value, bytes):
        return 's:%d:"%s";' % (len(value), value.decode("latin-1"))
    if isinstance(value, dict):
        inner = "".join(php_serialize(k) + php_serialize(v) for k, v in value.items())
        return "a:%d:{%s}" % (len(value), inner)
    if isinstance(value, (list, tuple)):
        return php_serialize({i: item for i, item in enumerate(value)})
    raise TypeError("cannot PHP-serialize %r" % type(value))
