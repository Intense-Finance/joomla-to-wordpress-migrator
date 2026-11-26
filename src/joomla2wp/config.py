# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""Load and normalize migrator configuration."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


@dataclass
class Config:
    # Source
    table_prefix: str | None = None
    old_hosts: list[str] = field(default_factory=list)

    # WordPress output
    wp_table_prefix: str = "wp_"
    permalink_structure: str = "/%postname%/"
    category_base: str = ""
    tag_base: str = ""
    uploads_subdir: str = "joomla"
    posts_per_page: int = 20
    site_title: str = "Migrated Site"
    site_description: str = ""
    language: str = "en"

    # Content rules
    published_only: bool = True
    article_menu_items_as_pages: bool = True
    page_article_ids: list[int] = field(default_factory=list)
    import_contacts: bool = True
    import_rss_widgets: bool = True
    import_menus: bool = True
    menu_types: list[str] = field(default_factory=list)  # empty = all mappable site menus
    author_email_domain: str = "invalid.invalid"
    disable_author_login: bool = True

    # Redirects
    canonical_host: str = "www.example.com"
    https: bool = True
    include_legacy_id_urls: bool = True
    include_non_sef: bool = True
    redirect_permalink_front: bool = True

    # Widget area map: Joomla module position -> WordPress sidebar id
    widget_areas: dict[str, str] = field(default_factory=dict)

    # WordPress id offsets (kept high to avoid clashing with a fresh install's 1, 2, 3)
    post_id_offset: int = 1000
    attachment_id_offset: int = 3000
    menu_item_id_offset: int = 5000
    category_term_offset: int = 10000
    tag_term_offset: int = 20000
    nav_menu_term_offset: int = 30000
    contact_page_id_base: int = 1500

    def uploads_url(self) -> str:
        sub = self.uploads_subdir.strip("/")
        return "/wp-content/uploads/%s/" % sub if sub else "/wp-content/uploads/"

    def permalink_front(self) -> str:
        """Prefix before the first %tag% in the permalink structure, e.g. /blog/%postname%/ -> /blog/."""
        structure = self.permalink_structure or "/%postname%/"
        if not structure.startswith("/"):
            structure = "/" + structure
        idx = structure.find("%")
        front = structure[:idx] if idx >= 0 else "/"
        if not front.endswith("/"):
            front += "/"
        return front

    def category_archive_base(self) -> str:
        # Matches WordPress when category_base is left empty and a permalink "front" is set:
        # categories live at {front}category/. A non-empty category_base replaces the word "category".
        word = self.category_base.strip("/") or "category"
        return self.permalink_front() + word + "/"

    def tag_archive_base(self) -> str:
        word = self.tag_base.strip("/") or "tag"
        return self.permalink_front() + word + "/"

    def scheme(self) -> str:
        return "https" if self.https else "http"


def _update(cfg: Config, data: dict[str, Any]) -> Config:
    known = {f.name for f in cfg.__dataclass_fields__.values()}  # type: ignore[attr-defined]
    for key, value in data.items():
        if key.startswith("#") or key not in known:
            continue
        setattr(cfg, key, value)
    # Normalize lists/types that YAML may leave as other shapes.
    if isinstance(cfg.old_hosts, str):
        cfg.old_hosts = [cfg.old_hosts]
    if isinstance(cfg.page_article_ids, str):
        cfg.page_article_ids = [int(x) for x in cfg.page_article_ids.split(",") if x.strip()]
    if isinstance(cfg.menu_types, str):
        cfg.menu_types = [x.strip() for x in cfg.menu_types.split(",") if x.strip()]
    cfg.posts_per_page = int(cfg.posts_per_page)
    return cfg


def load_config(path: Path | None = None, overrides: dict[str, Any] | None = None) -> Config:
    cfg = Config()
    if path is not None:
        path = Path(path)
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() in {".yaml", ".yml"}:
            if yaml is None:
                raise SystemExit("PyYAML is required to read YAML config files")
            data = yaml.safe_load(text) or {}
        else:
            data = json.loads(text)
        if not isinstance(data, dict):
            raise ValueError("Config file must contain a mapping")
        _update(cfg, data)
    if overrides:
        # Drop None so CLI defaults do not wipe file values.
        _update(cfg, {k: v for k, v in overrides.items() if v is not None})
    # Hosts should not include a scheme.
    cleaned = []
    for host in cfg.old_hosts:
        host = str(host).strip()
        host = host.replace("https://", "").replace("http://", "").rstrip("/")
        if host:
            cleaned.append(host)
    cfg.old_hosts = cleaned
    return cfg


def config_to_dict(cfg: Config) -> dict[str, Any]:
    return asdict(cfg)
