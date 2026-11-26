# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
from joomla2wp.rewrite import normalize_image_path, rewrite_html


def test_normalize_image_path_variants():
    hosts = ["www.example.com", "example.com"]
    assert normalize_image_path("images/a.png", hosts) == "images/a.png"
    assert normalize_image_path("/images/a.png", hosts) == "images/a.png"
    assert normalize_image_path("https://www.example.com/images/a.png", hosts) == "images/a.png"
    assert normalize_image_path("images/a.png#joomlaImage://local-images/a.png?width=1", hosts) == "images/a.png"
    assert normalize_image_path("https://other.test/images/a.png", hosts) is None
    assert normalize_image_path("media/system/a.png", hosts) is None


def test_rewrite_html_images_and_links():
    unresolved = []
    html = (
        '<p><img src="images/logo.png" alt="x" />'
        '<a href="https://www.example.com/index.php/contact/about">About</a></p>'
    )
    out = rewrite_html(
        html,
        old_hosts=["www.example.com"],
        uploads_url="/wp-content/uploads/joomla/",
        attachments={"images/logo.png": {"id": 1}},
        article_paths={"contact/about": "/contact/about/"},
        context=1,
        unresolved=unresolved,
    )
    assert 'src="/wp-content/uploads/joomla/logo.png"' in out
    assert 'href="/contact/about/"' in out
    assert unresolved == []
