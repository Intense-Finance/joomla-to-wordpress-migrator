# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""Rewrite Joomla image paths and internal article links in HTML."""

from __future__ import annotations

import html
import re
from urllib.parse import urlparse

_ATTR_RE = re.compile(r'\b(src|href|data-src|poster)\s*=\s*(["\'])(.*?)\2', re.I | re.S)


def normalize_image_path(url: str | None, old_hosts: list[str]) -> str | None:
    """Return a path like 'images/foo.jpg' or None if this is not a Joomla images/ URL."""
    if not url:
        return None
    path = html.unescape(str(url)).split("#")[0].strip()
    if not path:
        return None
    parsed = urlparse(path)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        host = parsed.netloc.lower()
        allowed = {h.lower() for h in old_hosts}
        # Also accept with or without a leading www.
        extra = set()
        for item in list(allowed):
            if item.startswith("www."):
                extra.add(item[4:])
            else:
                extra.add("www." + item)
        allowed |= extra
        if host not in allowed:
            return None
        path = parsed.path
    path = path.lstrip("/")
    if path.startswith("images/"):
        return path
    return None


def normalize_joomla_path(url: str, old_hosts: list[str]) -> str | None:
    """If url is an old-site /index.php/... link, return the path after index.php/ (no slashes on the ends)."""
    raw = html.unescape(url).strip()
    parsed = urlparse(raw)
    path = parsed.path or raw
    if parsed.scheme in ("http", "https") and parsed.netloc:
        host = parsed.netloc.lower()
        allowed = {h.lower() for h in old_hosts}
        extra = set()
        for item in list(allowed):
            if item.startswith("www."):
                extra.add(item[4:])
            else:
                extra.add("www." + item)
        allowed |= extra
        if host not in allowed:
            return None
    path = path.split("#")[0]
    path = re.sub(r"^/", "", path)
    match = re.match(r"^(?:index\.php/)?(.+?)/?$", path)
    if not match:
        return None
    rest = match.group(1)
    if rest.startswith("index.php"):
        return None
    return rest


def rewrite_html(
    text: str,
    *,
    old_hosts: list[str],
    uploads_url: str,
    attachments: dict[str, dict],
    article_paths: dict[str, str],
    context,
    unresolved: list,
) -> str:
    def fix(match: re.Match) -> str:
        attr, quote, url = match.group(1), match.group(2), match.group(3)
        image = normalize_image_path(url, old_hosts)
        if image:
            if image in attachments:
                return f"{attr}={quote}{uploads_url}{image[len('images/'):]}{quote}"
            unresolved.append((context, url, "image not in the images folder/zip"))
            return match.group(0)
        rest = normalize_joomla_path(url, old_hosts) if "index.php" in html.unescape(url) or _looks_internal(url, old_hosts) else None
        if rest and rest in article_paths:
            return f"{attr}={quote}{article_paths[rest]}{quote}"
        unescaped = html.unescape(url)
        if "index.php" in unescaped and _looks_internal(url, old_hosts):
            unresolved.append((context, url, "internal Joomla link not mapped"))
        return match.group(0)

    return _ATTR_RE.sub(fix, text or "")


def _looks_internal(url: str, old_hosts: list[str]) -> bool:
    raw = html.unescape(url).strip()
    parsed = urlparse(raw)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        host = parsed.netloc.lower()
        allowed = {h.lower() for h in old_hosts}
        extra = set()
        for item in list(allowed):
            if item.startswith("www."):
                extra.add(item[4:])
            else:
                extra.add("www." + item)
        return host in allowed | extra
    return raw.startswith("/") or raw.startswith("index.php")
