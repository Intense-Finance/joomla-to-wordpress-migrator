# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""Command-line interface for joomla-to-wordpress-migrator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from joomla2wp import __version__
from joomla2wp.check_redirects import check
from joomla2wp.config import load_config
from joomla2wp.convert import convert, write_module_report
from joomla2wp.media import write_uploads_zip
from joomla2wp.redirects import write_redirects
from joomla2wp.wpsql import write_sql, render_widgets_sql
from joomla2wp.wxr import write_wxr


def _add_config_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--config", type=Path, help="YAML or JSON config file")
    parser.add_argument("--old-host", action="append", dest="old_hosts", default=None,
                        help="Hostname of the old Joomla site (repeatable). Used to rewrite image and article URLs.")
    parser.add_argument("--permalink-structure", default=None, help='e.g. "/%%postname%%/" or "/blog/%%postname%%/"')
    parser.add_argument("--uploads-subdir", default=None, help="Folder under wp-content/uploads/ (default: joomla)")
    parser.add_argument("--table-prefix", default=None, help="Joomla table prefix (auto-detected when omitted)")
    parser.add_argument("--wp-table-prefix", default=None, dest="wp_table_prefix")
    parser.add_argument("--posts-per-page", type=int, default=None)
    parser.add_argument("--canonical-host", default=None, help="Host written into the redirect rules")
    parser.add_argument("--no-https", action="store_true", help="Write http:// canonical redirects instead of https://")
    parser.add_argument("--site-title", default=None)
    parser.add_argument("--menu-type", action="append", dest="menu_types", default=None,
                        help="Joomla menu type to import (repeatable). Default: all mappable site menus.")
    parser.add_argument("--page-id", action="append", dest="page_article_ids", default=None, type=int,
                        help="Treat this Joomla article id as a WordPress page (repeatable).")
    parser.add_argument("--no-article-menu-pages", action="store_true",
                        help="Do not treat articles that have their own menu item as pages.")


def _overrides_from_args(args) -> dict:
    overrides = {}
    if getattr(args, "old_hosts", None):
        overrides["old_hosts"] = args.old_hosts
    if getattr(args, "permalink_structure", None):
        overrides["permalink_structure"] = args.permalink_structure
    if getattr(args, "uploads_subdir", None):
        overrides["uploads_subdir"] = args.uploads_subdir
    if getattr(args, "table_prefix", None):
        overrides["table_prefix"] = args.table_prefix
    if getattr(args, "wp_table_prefix", None):
        overrides["wp_table_prefix"] = args.wp_table_prefix
    if getattr(args, "posts_per_page", None) is not None:
        overrides["posts_per_page"] = args.posts_per_page
    if getattr(args, "canonical_host", None):
        overrides["canonical_host"] = args.canonical_host
    if getattr(args, "no_https", False):
        overrides["https"] = False
    if getattr(args, "site_title", None):
        overrides["site_title"] = args.site_title
    if getattr(args, "menu_types", None):
        overrides["menu_types"] = args.menu_types
    if getattr(args, "page_article_ids", None):
        overrides["page_article_ids"] = args.page_article_ids
    if getattr(args, "no_article_menu_pages", False):
        overrides["article_menu_items_as_pages"] = False
    return overrides


def cmd_convert(args) -> int:
    cfg = load_config(args.config, _overrides_from_args(args))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    result = convert(args.dump, args.images, cfg)
    write_sql(result, out / "import" / "content-import.sql")
    write_wxr(result, out / "import" / "content-import.wxr.xml")
    if result.attachments:
        write_uploads_zip(out / "import" / "uploads.zip", result.attachments)
    widgets = render_widgets_sql(result)
    if widgets:
        (out / "import" / "widgets.sql").write_text(widgets, encoding="utf-8")
    redir = write_redirects(result.state, cfg, out / "redirects")
    (out / "state.json").write_text(json.dumps(result.state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_module_report(out / "docs" / "module-inventory.md", result.module_inventory)
    counts_path = out / "counts.json"
    counts_path.write_text(json.dumps(result.counts, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts": result.counts, "redirect_rows": redir["rows"], "out": str(out)}, indent=2))
    if result.warnings:
        print("Warnings:", file=sys.stderr)
        for warning in result.warnings:
            print(" -", warning, file=sys.stderr)
    if result.unresolved:
        print("Unresolved links/images: %d (see state.json)" % len(result.unresolved), file=sys.stderr)
    return 0


def cmd_check(args) -> int:
    state = None
    if args.state:
        state = json.loads(Path(args.state).read_text(encoding="utf-8"))
    return check(Path(args.csv), args.base_url, state)


def cmd_inventory(args) -> int:
    cfg = load_config(args.config, _overrides_from_args(args))
    result = convert(args.dump, args.images, cfg)
    payload = {"prefix": result.prefix, "counts": result.counts, "warnings": result.warnings}
    text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        write_module_report(Path(args.out).with_suffix(".modules.md"), result.module_inventory)
    print(text, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="joomla2wp",
        description="Convert a Joomla SQL dump and images folder/zip into a WordPress import and redirect map.",
    )
    parser.add_argument("--version", action="version", version="joomla-to-wordpress-migrator %s" % __version__)
    sub = parser.add_subparsers(dest="command", required=True)

    conv = sub.add_parser("convert", help="Build the WordPress import, media zip, and redirect map")
    conv.add_argument("--dump", required=True, type=Path, help="Joomla SQL dump (.sql or .sql.gz)")
    conv.add_argument("--images", type=Path, help="Joomla images/ folder or a zip containing images/")
    conv.add_argument("--out", required=True, type=Path, help="Output directory")
    _add_config_args(conv)
    conv.set_defaults(func=cmd_convert)

    chk = sub.add_parser("check-redirects", help="Check a redirect CSV against a running WordPress site")
    chk.add_argument("--csv", required=True, type=Path)
    chk.add_argument("--base-url", required=True, help="Site origin, e.g. https://wp.example.com")
    chk.add_argument("--state", type=Path, help="state.json from convert (needed to expand the media sample)")
    chk.set_defaults(func=cmd_check)

    inv = sub.add_parser("inventory", help="Print counts and write a module list (no files besides --out)")
    inv.add_argument("--dump", required=True, type=Path)
    inv.add_argument("--images", type=Path)
    inv.add_argument("--out", type=Path, help="Optional JSON file to write")
    _add_config_args(inv)
    inv.set_defaults(func=cmd_inventory)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
