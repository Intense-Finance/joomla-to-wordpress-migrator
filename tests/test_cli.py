# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
import json
from pathlib import Path

from joomla2wp.cli import main


def test_cli_convert(fixture_dump, fixture_images_zip, tmp_path):
    out = tmp_path / "out"
    rc = main(
        [
            "convert",
            "--dump",
            str(fixture_dump),
            "--images",
            str(fixture_images_zip),
            "--out",
            str(out),
            "--old-host",
            "www.example.com",
            "--old-host",
            "example.com",
            "--permalink-structure",
            "/blog/%postname%/",
            "--canonical-host",
            "www.example.com",
            "--menu-type",
            "main",
        ]
    )
    assert rc == 0
    assert (out / "import" / "content-import.sql").is_file()
    assert (out / "import" / "content-import.wxr.xml").is_file()
    assert (out / "import" / "uploads.zip").is_file()
    assert (out / "import" / "widgets.sql").is_file()
    assert (out / "redirects" / "redirects.csv").is_file()
    assert (out / "redirects" / "htaccess-redirects.txt").is_file()
    assert (out / "redirects" / "redirects.nginx.conf").is_file()
    assert (out / "state.json").is_file()
    counts = json.loads((out / "counts.json").read_text(encoding="utf-8"))
    assert counts["posts"] == 2
    assert counts["pages"] == 2
    assert counts["categories"] == 3
    assert counts["tags"] == 3


def test_cli_inventory(fixture_dump, tmp_path):
    dest = tmp_path / "inv.json"
    rc = main(["inventory", "--dump", str(fixture_dump), "--out", str(dest)])
    assert rc == 0
    data = json.loads(dest.read_text(encoding="utf-8"))
    assert data["prefix"] == "abc_"
    assert data["counts"]["posts"] == 2
    assert dest.with_suffix(".modules.md").is_file()
