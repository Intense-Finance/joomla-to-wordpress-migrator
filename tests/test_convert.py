# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
import json
import zipfile
from pathlib import Path

from joomla2wp.config import Config
from joomla2wp.convert import convert
from joomla2wp.wpsql import render_sql, render_widgets_sql
from joomla2wp.wxr import render_wxr


def test_counts(built):
    c = built.counts
    assert c["posts"] == 2
    assert c["pages"] == 2  # About article + contact page
    assert c["categories"] == 3  # Uncategorised, Blog, Topics
    assert c["categories_skipped"] == 1
    assert c["tags"] == 3
    assert c["tags_used"] == 2
    assert c["tags_unused"] == 1
    assert c["tag_links"] == 3  # hello:2 + nested:1
    assert c["attachments"] == 2
    assert c["media_files_not_migrated"] == 1
    assert c["unpublished_articles"] == 1
    assert c["featured"] == 1
    assert c["nav_items"] == 7  # home featured, alias, blog, topics, contact, about, contact-us


def test_draft_not_imported(built):
    names = [p["post_name"] for p in built.wp_posts if p["post_type"] in {"post", "page"}]
    assert "draft-fixture" not in names
    assert "hello-fixture" in names
    assert "about" in names


def test_pages_and_parents(built):
    pages = {p["post_name"]: p for p in built.wp_posts if p["post_type"] == "page"}
    assert "about" in pages
    assert "contact" in pages
    # About is a child of the Contact page
    assert pages["about"]["post_parent"] == pages["contact"]["ID"]


def test_permalinks_and_old_paths(built):
    posts = {p["id"]: p for p in built.state["posts"]}
    assert posts[21]["new"] == "/blog/hello-fixture/"
    assert posts[21]["old"] == "/index.php/blog/hello-fixture"
    assert posts[22]["new"] == "/blog/nested-fixture/"
    assert posts[22]["old"] == "/index.php/blog/topics/nested-fixture"
    assert posts[23]["type"] == "page"
    assert posts[23]["new"] == "/contact/about/"
    assert posts[23]["old"] == "/index.php/contact/about"
    cats = {c["alias"]: c for c in built.state["cats"]}
    assert cats["blog"]["old"] == "/index.php/blog"
    assert cats["blog"]["new"] == "/blog/category/blog/"
    assert cats["topics"]["old"] == "/index.php/blog/topics"
    assert cats["topics"]["new"] == "/blog/category/blog/topics/"
    assert cats["uncategorised"]["old"] is None


def test_image_and_link_rewrite(built):
    hello = next(p for p in built.wp_posts if p["post_name"] == "hello-fixture")
    assert "/wp-content/uploads/joomla/logo.png" in hello["post_content"]
    assert "/wp-content/uploads/joomla/posts/hello.png" in hello["post_content"]
    assert 'href="/contact/about/"' in hello["post_content"]
    assert "www.example.com" not in hello["post_content"]
    assert "images/" not in hello["post_content"] or "uploads/joomla/" in hello["post_content"]
    # featured image
    meta = [m for m in built.postmeta if m[0] == hello["ID"] and m[1] == "_thumbnail_id"]
    assert len(meta) == 1


def test_author_redaction(built):
    author = built.authors[0]
    assert author["user_login"] == "fixture-author"
    assert author["user_pass"] == "*"
    assert author["user_email"] == "fixture-author@invalid.invalid"
    sql = render_sql(built)
    assert "secret-mailbox@example.com" not in sql
    wxr = render_wxr(built)
    assert "secret-mailbox@example.com" not in wxr
    # contact mailbox must not appear on the public page or in SQL
    assert "hidden-recipient@example.com" not in sql
    contact = next(p for p in built.wp_posts if p["guid"].startswith("joomla-contact-"))
    assert "hidden-recipient@example.com" not in contact["post_content"]
    assert "Exampleville" in contact["post_content"]


def test_sql_and_wxr_smoke(built):
    sql = render_sql(built)
    assert "START TRANSACTION;" in sql
    assert "DELETE FROM wp_posts WHERE ID IN (1,2,3);" in sql
    assert "hello-fixture" in sql
    assert "<!--more-->" in sql
    wxr = render_wxr(built)
    assert "<wp:wxr_version>1.2</wp:wxr_version>" in wxr
    assert "hello-fixture" in wxr
    widgets = render_widgets_sql(built)
    assert widgets is not None
    assert "example.com/feed.xml" in widgets
    assert "other.xml" not in widgets  # unpositioned
    assert "old.xml" not in widgets  # unpublished


def test_prefix_is_detected(built):
    assert built.prefix == "abc_"


def test_uploads_zip(built, tmp_path):
    from joomla2wp.media import write_uploads_zip

    dest = tmp_path / "uploads.zip"
    write_uploads_zip(dest, built.attachments)
    with zipfile.ZipFile(dest) as zf:
        names = set(zf.namelist())
    assert "joomla/logo.png" in names
    assert "joomla/posts/hello.png" in names
    assert not any(n.startswith("media/") for n in names)


def test_folder_images_equivalent(fixture_dump, fixture_images_dir, sample_config):
    result = convert(fixture_dump, fixture_images_dir, sample_config)
    assert result.counts["attachments"] == 2
