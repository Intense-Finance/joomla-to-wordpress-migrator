# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""Check every usable row of a redirect CSV against a running site."""

from __future__ import annotations

import csv
import http.client
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit


def request(url: str, timeout: int = 30):
    parts = urlsplit(url)
    conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = conn_cls(parts.netloc, timeout=timeout)
    try:
        path = parts.path or "/"
        if parts.query:
            path = path + "?" + parts.query
        conn.request("GET", path, headers={"User-Agent": "joomla2wp-check"})
        response = conn.getresponse()
        response.read()
        return response.status, response.getheader("Location")
    finally:
        conn.close()


def expand_cases(csv_path: Path, state: dict | None) -> list[tuple[str, str, str]]:
    cases = []
    images = (state or {}).get("images") or []
    uploads = (state or {}).get("uploads_url") or "/wp-content/uploads/joomla/"
    with Path(csv_path).open(encoding="utf-8") as fh:
        for kind, old, new, note in csv.reader(fh):
            if kind == "kind":
                continue
            if kind == "media":
                sample = images[:3] + images[-2:] if images else []
                # Unique, keep order
                seen = set()
                for path in sample:
                    if path in seen:
                        continue
                    seen.add(path)
                    rel = path[len("images/") :] if path.startswith("images/") else path
                    cases.append((kind, "/" + path if not path.startswith("/") else path, uploads + rel))
                continue
            if kind == "query":
                mapping = {
                    "/page/2/": _split_pair_old(old, new),
                    "/feed/": _split_pair_old(old, new),
                    "/feed/atom/": _split_pair_old(old, new),
                    "/?s=X": [
                        ("/index.php/component/search/?searchword=example", "/?s=example"),
                        ("/index.php/component/finder/search?q=example", "/?s=example"),
                    ],
                }
                pairs = mapping.get(new)
                if pairs:
                    cases.extend((kind, a, b) for a, b in pairs)
                else:
                    cases.extend((kind, a, new) for a in _olds(old))
                continue
            if kind == "category-feed":
                o = old.split("?")[0]
                cases.append((kind, o + "?format=feed&type=rss", new))
                continue
            cases.append((kind, old, new))
    return cases


def _olds(old: str) -> list[str]:
    if " and " in old:
        return [part.strip() for part in old.split(" and ")]
    return [old]


def _split_pair_old(old: str, new: str) -> list[tuple[str, str]]:
    return [(part, new) for part in _olds(old)]


def check(csv_path: Path, base_url: str, state: dict | None = None, timeout: int = 30) -> int:
    base = base_url.rstrip("/")
    cases = expand_cases(csv_path, state)
    fails = 0
    for kind, old, new in cases:
        try:
            status, location = request(base + old, timeout=timeout)
            expected = base + new
            ok = status == 301 and location == expected
            status2 = request(expected, timeout=timeout)[0] if ok else None
            ok = ok and status2 == 200
        except Exception as exc:
            status, location, status2, ok = "ERR", str(exc), None, False
        if not ok:
            fails += 1
        print(("OK  " if ok else "FAIL"), kind, old, "->", status, location, status2)
    print("%s/%s passed" % (len(cases) - fails, len(cases)))
    return 1 if fails else 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in {"-h", "--help"}:
        print(
            "Usage: joomla2wp check-redirects --csv FILE --base-url URL [--state FILE]\n"
            "   or: check_redirects.py CSV BASE_URL [STATE.json]"
        )
        return 2
    # Compatible with both the CLI and a direct CSV BASE_URL invocation.
    csv_path = None
    base = None
    state_path = None
    i = 0
    while i < len(argv):
        if argv[i] == "--csv":
            csv_path = argv[i + 1]
            i += 2
        elif argv[i] == "--base-url":
            base = argv[i + 1]
            i += 2
        elif argv[i] == "--state":
            state_path = argv[i + 1]
            i += 2
        elif csv_path is None and not argv[i].startswith("-"):
            csv_path = argv[i]
            i += 1
        elif base is None and not argv[i].startswith("-"):
            base = argv[i]
            i += 1
        elif state_path is None and not argv[i].startswith("-"):
            state_path = argv[i]
            i += 1
        else:
            i += 1
    if not csv_path or not base:
        print("CSV path and --base-url are required", file=sys.stderr)
        return 2
    state = None
    if state_path:
        state = json.loads(Path(state_path).read_text(encoding="utf-8"))
    return check(Path(csv_path), base, state)


if __name__ == "__main__":
    raise SystemExit(main())
