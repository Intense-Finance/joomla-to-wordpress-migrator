# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
import csv
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from joomla2wp.check_redirects import check, expand_cases
from joomla2wp.redirects import build_rows, write_redirects


def test_redirect_rows_cover_expected_kinds(built, sample_config):
    rows = build_rows(built.state, sample_config)
    kinds = {}
    for kind, old, new, note in rows:
        kinds.setdefault(kind, []).append((old, new))
    assert any(old == "/index.php" for old, _ in kinds["home"])
    assert any(old == "/index.php/home" for old, _ in kinds["home"])
    assert any(r[0] == "/index.php/blog/hello-fixture" and r[1] == "/blog/hello-fixture/" for r in kinds["post"])
    assert any(r[0] == "/index.php/blog/hello-fixture".rsplit("/", 1)[0] + "/21-hello-fixture" for r in kinds["post-legacy-id"])
    assert any("id=21" in r[0] for r in kinds["post-query"])
    assert any(r[0] == "/index.php/contact/about" and r[1] == "/contact/about/" for r in kinds["page"])
    assert any(r[0] == "/index.php/blog" for r in kinds["category"])
    assert any("/index.php/component/tags/tag/alpha" == r[0] for r in kinds["tag"])
    assert any("/index.php/component/tags/tag/2-alpha" == r[0] for r in kinds["tag-legacy-id"])
    contact_olds = [r[0] for r in kinds["contact"]]
    assert "/index.php/contact" in contact_olds
    assert "/index.php/contact/contact-us" in contact_olds
    assert any(r[1] == "/page/2/" for r in kinds["query"])
    assert any(r[0] == "/blog/" and r[1] == "/blog/category/blog/" for r in kinds["extra"])
    assert "media" in kinds
    # 3 tags * 2 + 2 posts * 3 + 1 page * 3 + 2 cats * 2 + 5 query + 2 home + 2 contact + 1 media + 1 extra
    # tags 6, posts 6, page 3, cats 4, query 5, home 2, contact 2, media 1, extra 1 = 30
    assert len(rows) == 30


def test_write_redirect_files(built, sample_config, tmp_path):
    info = write_redirects(built.state, sample_config, tmp_path / "redirects")
    assert info["rows"] == 30
    text = Path(info["htaccess"]).read_text(encoding="utf-8")
    assert "RewriteEngine On" in text
    assert "/blog/hello-fixture/" in text
    assert "/wp-content/uploads/joomla/" in text
    ngx = Path(info["nginx"]).read_text(encoding="utf-8")
    assert "return 301" in ngx
    rows = list(csv.DictReader(open(info["csv"], encoding="utf-8")))
    assert len(rows) == 30


def test_checker_against_local_server(built, sample_config, tmp_path):
    info = write_redirects(built.state, sample_config, tmp_path / "redirects")
    cases = expand_cases(Path(info["csv"]), built.state)
    # Build a map of exact request targets the checker will hit.
    redirects = {old: new for _k, old, new in cases}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # path + query
            if self.path in redirects:
                self.send_response(301)
                self.send_header("Location", "http://127.0.0.1:%s%s" % (self.server.server_port, redirects[self.path]))
                self.end_headers()
                return
            # Targets must return 200
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            return

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = "http://127.0.0.1:%s" % server.server_address[1]
        rc = check(Path(info["csv"]), base, built.state, timeout=5)
        assert rc == 0
    finally:
        server.shutdown()
