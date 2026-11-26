# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""Build WordPress content, terms, menus, and a redirect state from a loaded Joomla dump."""

from __future__ import annotations

import html
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from joomla2wp.config import Config
from joomla2wp.media import collect_images
from joomla2wp.php import php_serialize
from joomla2wp.rewrite import rewrite_html, normalize_image_path
from joomla2wp.sqlparse import load_joomla_tables, read_sql_text


def _as_int(value, default=0) -> int:
    if value is None or value == "":
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _params(raw) -> dict:
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _link_id(link: str | None) -> int | None:
    if not link:
        return None
    match = re.search(r"[?&]id=(\d+)", link)
    return int(match.group(1)) if match else None


def _slugify(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9-]+", "-", text).strip("-")
    return text or "item"


def _parse_datetime(value) -> str:
    if not value:
        return "1970-01-01 00:00:00"
    text = str(value).strip()
    if text.startswith("0000-00-00"):
        return "1970-01-01 00:00:00"
    # Keep Joomla datetimes as-is (no timezone conversion). Same as the original method.
    if len(text) == 10:
        return text + " 00:00:00"
    return text[:19]


@dataclass
class BuildResult:
    config: Config
    prefix: str
    wp_posts: list = field(default_factory=list)
    postmeta: list = field(default_factory=list)
    terms: list = field(default_factory=list)
    rels: list = field(default_factory=list)
    options: dict = field(default_factory=dict)
    authors: list = field(default_factory=list)
    attachments: dict = field(default_factory=dict)
    widgets_sql_payload: dict | None = None
    state: dict = field(default_factory=dict)
    unresolved: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    module_inventory: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)


def convert(dump: Path, images: Path | None, cfg: Config) -> BuildResult:
    sql = read_sql_text(Path(dump))
    prefix, tables = load_joomla_tables(sql, cfg.table_prefix)
    result = BuildResult(config=cfg, prefix=prefix)
    attachments = {}
    skipped_media = 0
    if images is not None:
        attachments, skipped_media = collect_images(Path(images), cfg.attachment_id_offset, cfg.uploads_subdir)
    result.attachments = attachments

    cats_all = [c for c in tables.get("categories", []) if c.get("extension") == "com_content"]
    cats = [c for c in cats_all if _as_int(c.get("published")) == 1]
    catmap = {_as_int(c["id"]): c for c in cats_all}

    content = tables.get("content", [])
    published_state = 1 if cfg.published_only else None
    arts = sorted(
        [a for a in content if published_state is None or _as_int(a.get("state")) == published_state],
        key=lambda a: _as_int(a["id"]),
    )
    unpublished = [a for a in content if _as_int(a.get("state")) != 1]
    if unpublished:
        result.warnings.append("Skipped %d unpublished/trashed article(s)." % len(unpublished))

    tags = sorted(
        [t for t in tables.get("tags", []) if _as_int(t.get("id")) != 1],
        key=lambda t: _as_int(t["id"]),
    )
    tagmap = defaultdict(list)
    for row in tables.get("contentitem_tag_map", []):
        if row.get("type_alias") == "com_content.article":
            tagmap[_as_int(row["content_item_id"])].append(_as_int(row["tag_id"]))

    users = {_as_int(u["id"]): u for u in tables.get("users", [])}
    menus = tables.get("menu", [])
    site_menus = [
        m
        for m in menus
        if _as_int(m.get("client_id"), 0) == 0 and _as_int(m.get("published")) == 1 and _as_int(m.get("id")) != 1
    ]

    # Category blog SEF paths from published site menu items.
    cat_menu_path = {}
    article_menu_items = defaultdict(list)
    contact_menu_items = defaultdict(list)
    home_aliases = []
    home_item = None
    for m in site_menus:
        link = m.get("link") or ""
        path = (m.get("path") or m.get("alias") or "").strip("/")
        if m.get("type") == "alias":
            params = _params(m.get("params"))
            target = _as_int(params.get("aliasoptions"), 0)
            home_aliases.append((m, target, path))
            continue
        if "view=category" in link:
            cid = _link_id(link)
            if cid:
                cat_menu_path[cid] = path
        elif "view=article" in link and "option=com_content" in link:
            aid = _link_id(link)
            if aid:
                article_menu_items[aid].append(m)
        elif "com_contact" in link and "view=contact" in link:
            cid = _link_id(link)
            if cid:
                contact_menu_items[cid].append(m)
        if _as_int(m.get("home")) == 1 or "view=featured" in link:
            home_item = m

    page_ids = set(int(x) for x in cfg.page_article_ids)
    if cfg.article_menu_items_as_pages:
        page_ids.update(article_menu_items.keys())
    posts = [a for a in arts if _as_int(a["id"]) not in page_ids]
    pages = [a for a in arts if _as_int(a["id"]) in page_ids]

    def old_article_path(article) -> str:
        aid = _as_int(article["id"])
        items = article_menu_items.get(aid)
        if items:
            return (items[0].get("path") or article.get("alias") or "").strip("/")
        cid = _as_int(article.get("catid"))
        if cid in cat_menu_path:
            return cat_menu_path[cid] + "/" + (article.get("alias") or "")
        return article.get("alias") or str(aid)

    def cat_url(cat) -> str:
        parts = []
        current = cat
        seen = set()
        while current and _as_int(current.get("level"), 1) >= 1:
            cid = _as_int(current["id"])
            if cid in seen:
                break
            seen.add(cid)
            parts.append(current.get("alias") or str(cid))
            current = catmap.get(_as_int(current.get("parent_id")))
        return cfg.category_archive_base() + "/".join(reversed(parts)) + "/"

    def post_url(article) -> str:
        aid = _as_int(article["id"])
        if aid in page_ids:
            return "/" + old_article_path(article).strip("/") + "/"
        structure = cfg.permalink_structure or "/%postname%/"
        if not structure.startswith("/"):
            structure = "/" + structure
        if not structure.endswith("/"):
            structure += "/"
        alias = article.get("alias") or str(aid)
        created = _parse_datetime(article.get("created"))
        year, month, day = created[:10].split("-")
        cid = _as_int(article.get("catid"))
        cat = catmap.get(cid) or {}
        replaced = (
            structure.replace("%postname%", alias)
            .replace("%post_id%", str(aid))
            .replace("%year%", year)
            .replace("%monthnum%", month)
            .replace("%day%", day)
            .replace("%category%", cat.get("alias") or "")
        )
        return re.sub(r"/{2,}", "/", replaced)

    article_paths = {old_article_path(a): post_url(a) for a in arts}
    uploads_url = cfg.uploads_url()
    unresolved = result.unresolved

    def rewrite(text, context):
        return rewrite_html(
            text or "",
            old_hosts=cfg.old_hosts,
            uploads_url=uploads_url,
            attachments=attachments,
            article_paths=article_paths,
            context=context,
            unresolved=unresolved,
        )

    # Authors: only users who wrote imported articles. No credential hashes, no source mailbox addresses.
    author_ids = []
    seen_authors = set()
    for article in arts:
        uid = _as_int(article.get("created_by"))
        if uid and uid not in seen_authors:
            seen_authors.add(uid)
            author_ids.append(uid)
    authors = []
    user_map = {}  # joomla user id -> wp user id
    wp_uid = 2
    for uid in author_ids:
        user = users.get(uid, {})
        login = _slugify(user.get("username") or user.get("name") or "author-%d" % uid)
        display = user.get("name") or user.get("username") or login
        authors.append(
            {
                "ID": wp_uid,
                "user_login": login,
                "user_pass": "*",
                "user_nicename": login,
                "user_email": "%s@%s" % (login, cfg.author_email_domain),
                "user_url": "",
                "user_registered": _parse_datetime(user.get("registerDate")),
                "display_name": display,
                "joomla_id": uid,
            }
        )
        user_map[uid] = wp_uid
        wp_uid += 1
    if not authors:
        authors.append(
            {
                "ID": 2,
                "user_login": "imported-author",
                "user_pass": "*",
                "user_nicename": "imported-author",
                "user_email": "imported-author@%s" % cfg.author_email_domain,
                "user_url": "",
                "user_registered": "1970-01-01 00:00:00",
                "display_name": "Imported Author",
                "joomla_id": 0,
            }
        )
    default_author = authors[0]["ID"]
    result.authors = authors

    wp_posts = []
    postmeta = []
    featured_report = []

    def author_for(article) -> int:
        return user_map.get(_as_int(article.get("created_by")), default_author)

    def images_field(article) -> dict:
        try:
            data = json.loads(article.get("images") or "{}")
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    for article in arts:
        is_page = _as_int(article["id"]) in page_ids
        pid = cfg.post_id_offset + _as_int(article["id"])
        intro = rewrite(article.get("introtext") or "", article["id"])
        full = rewrite(article.get("fulltext") or "", article["id"])
        im = images_field(article)
        intro_img = normalize_image_path(im.get("image_intro"), cfg.old_hosts)
        full_img = normalize_image_path(im.get("image_fulltext"), cfg.old_hosts)
        thumb = intro_img or full_img
        if thumb and thumb in attachments:
            postmeta.append((pid, "_thumbnail_id", str(attachments[thumb]["id"])))
            if attachments[thumb]["parent"] == 0:
                attachments[thumb]["parent"] = pid
        elif thumb:
            unresolved.append((article["id"], thumb, "featured image not in the images folder/zip"))
        prepend = ""
        if full_img and full_img != thumb and full_img in attachments:
            alt = html.escape(im.get("image_fulltext_alt") or "", quote=True)
            prepend = (
                '<figure class="joomla-fulltext-image"><img src="%s%s" alt="%s" /></figure>\n'
                % (uploads_url, full_img[len("images/") :], alt)
            )
        content_html = prepend + intro + (("\n<!--more-->\n" + full) if (full or "").strip() else "")
        featured_report.append(
            {
                "id": _as_int(article["id"]),
                "intro": intro_img,
                "full": full_img,
                "thumb": thumb,
                "prepended_full": bool(prepend),
            }
        )
        created = _parse_datetime(article.get("created"))
        modified = _parse_datetime(article.get("modified") or article.get("created"))
        parent = 0
        if is_page:
            items = article_menu_items.get(_as_int(article["id"]), [])
            if items:
                parent_mid = _as_int(items[0].get("parent_id"))
                # Parent is resolved after contact pages are created; stash menu parent for now.
                article["_menu_parent_id"] = parent_mid
        wp_posts.append(
            dict(
                ID=pid,
                post_author=author_for(article),
                post_date=created,
                post_date_gmt=created,
                post_content=content_html,
                post_title=article.get("title") or "",
                post_excerpt="",
                post_status="publish" if _as_int(article.get("state")) == 1 else "draft",
                comment_status="closed",
                ping_status="closed",
                post_password="",
                post_name=article.get("alias") or _slugify(article.get("title") or str(article["id"])),
                to_ping="",
                pinged="",
                post_modified=modified,
                post_modified_gmt=modified,
                post_content_filtered="",
                post_parent=0,
                guid="joomla-article-%s" % article["id"],
                menu_order=0,
                post_type="page" if is_page else "post",
                post_mime_type="",
                comment_count=0,
            )
        )
        postmeta.append((pid, "_joomla_id", str(article["id"])))
        if article.get("hits") is not None:
            postmeta.append((pid, "_joomla_hits", str(article.get("hits"))))
        postmeta.append((pid, "_joomla_old_url", "/index.php/" + old_article_path(article)))
        if article.get("metadesc"):
            postmeta.append((pid, "_joomla_metadesc", article["metadesc"]))
        if article.get("metakey"):
            postmeta.append((pid, "_joomla_metakey", article["metakey"]))

    # Contact pages
    contacts = [c for c in tables.get("contact_details", []) if _as_int(c.get("published"), 1) == 1]
    contact_page_ids = {}  # joomla contact id -> wp post id
    next_contact_id = cfg.contact_page_id_base
    used_ids = {p["ID"] for p in wp_posts}
    if cfg.import_contacts:
        for contact in contacts:
            cid = _as_int(contact["id"])
            items = contact_menu_items.get(cid)
            if not items and not contact_menu_items:
                # Import published contacts even when no menu points at them.
                items = []
            elif not items:
                # A menu exists for some contacts; still import this published contact.
                items = []
            while next_contact_id in used_ids:
                next_contact_id += 1
            pid = next_contact_id
            next_contact_id += 1
            used_ids.add(pid)
            contact_page_ids[cid] = pid
            cimg = normalize_image_path(contact.get("image"), cfg.old_hosts)
            parts = ['<div class="migrated-contact">']
            if cimg and cimg in attachments:
                parts.append(
                    '<p class="migrated-contact-image"><img src="%s%s" alt="%s" /></p>'
                    % (uploads_url, cimg[len("images/") :], html.escape(contact.get("name") or ""))
                )
                if attachments[cimg]["parent"] == 0:
                    attachments[cimg]["parent"] = pid
            if contact.get("name"):
                parts.append("<h3>%s</h3>" % html.escape(contact["name"]))
            address_bits = [
                contact.get("address"),
                contact.get("suburb"),
                contact.get("state"),
                contact.get("postcode"),
                contact.get("country"),
                contact.get("telephone"),
            ]
            bits = [html.escape(str(b)) for b in address_bits if b]
            if bits:
                parts.append("<dl class=\"migrated-contact-address\">" + "".join("<dd>%s</dd>" % b for b in bits) + "</dl>")
            # Mailbox addresses from the dump are not copied onto the public page.
            if contact.get("misc"):
                parts.append("<div class=\"migrated-contact-misc\">%s</div>" % rewrite(contact.get("misc"), "contact-%s" % cid))
            parts.append("</div>")
            slug = "contact"
            if items:
                # Prefer the shortest path (top-level Contact) as the page slug/hierarchy root.
                items_sorted = sorted(items, key=lambda m: (m.get("path") or "").count("/"))
                slug = (items_sorted[0].get("alias") or items_sorted[0].get("path") or "contact").strip("/").split("/")[-1]
            created = _parse_datetime(contact.get("created"))
            modified = _parse_datetime(contact.get("modified") or contact.get("created"))
            wp_posts.append(
                dict(
                    ID=pid,
                    post_author=default_author,
                    post_date=created,
                    post_date_gmt=created,
                    post_content="\n".join(parts),
                    post_title=contact.get("name") or "Contact",
                    post_excerpt="",
                    post_status="publish",
                    comment_status="closed",
                    ping_status="closed",
                    post_password="",
                    post_name=slug,
                    to_ping="",
                    pinged="",
                    post_modified=modified,
                    post_modified_gmt=modified,
                    post_content_filtered="",
                    post_parent=0,
                    guid="joomla-contact-%s" % cid,
                    menu_order=0,
                    post_type="page",
                    post_mime_type="",
                    comment_count=0,
                )
            )
            old = "/index.php/" + ((items[0].get("path") if items else None) or slug)
            postmeta.append((pid, "_joomla_old_url", old))
            postmeta.append((pid, "_joomla_contact_id", str(cid)))

    # Resolve page parents from the Joomla menu tree (e.g. Contact -> Privacy Policy).
    menu_by_id = { _as_int(m["id"]): m for m in menus }
    for post in wp_posts:
        if post["post_type"] != "page" or not str(post["guid"]).startswith("joomla-article-"):
            continue
        jid = _as_int(str(post["guid"]).split("-")[-1])
        items = article_menu_items.get(jid) or []
        if not items:
            continue
        parent_mid = _as_int(items[0].get("parent_id"))
        parent_menu = menu_by_id.get(parent_mid)
        if not parent_menu:
            continue
        plink = parent_menu.get("link") or ""
        if "com_contact" in plink:
            pcid = _link_id(plink)
            if pcid in contact_page_ids:
                post["post_parent"] = contact_page_ids[pcid]
        elif "view=article" in plink:
            paid = _link_id(plink)
            if paid:
                post["post_parent"] = cfg.post_id_offset + paid

    # Attachments as WP posts
    for src, info in attachments.items():
        wp_posts.append(
            dict(
                ID=info["id"],
                post_author=default_author,
                post_date="2000-01-01 00:00:00",
                post_date_gmt="2000-01-01 00:00:00",
                post_content="",
                post_title=info["title"],
                post_excerpt="",
                post_status="inherit",
                comment_status="closed",
                ping_status="closed",
                post_password="",
                post_name=_slugify(info["title"]) + "-%s" % info["id"],
                to_ping="",
                pinged="",
                post_modified="2000-01-01 00:00:00",
                post_modified_gmt="2000-01-01 00:00:00",
                post_content_filtered="",
                post_parent=info["parent"],
                guid=uploads_url + src[len("images/") :],
                menu_order=0,
                post_type="attachment",
                post_mime_type=info["mime"],
                comment_count=0,
            )
        )
        postmeta.append((info["id"], "_wp_attached_file", info["rel"]))
        if info["w"]:
            postmeta.append(
                (
                    info["id"],
                    "_wp_attachment_metadata",
                    php_serialize(
                        {
                            "width": info["w"],
                            "height": info["h"],
                            "file": info["rel"],
                            "filesize": info["size"],
                            "sizes": {},
                            "image_meta": {},
                        }
                    ),
                )
            )

    # Terms
    terms = []
    cat_counts = Counter(_as_int(a.get("catid")) for a in posts)
    for cat in sorted(cats, key=lambda c: _as_int(c.get("lft"), _as_int(c.get("id")))):
        alias = cat.get("alias") or ""
        if alias in {"uncategorised", "uncategorized"}:
            tid = 1
        else:
            tid = cfg.category_term_offset + _as_int(cat["id"])
        parent_jid = _as_int(cat.get("parent_id"))
        parent = 0
        if parent_jid and parent_jid != 1:
            parent_cat = catmap.get(parent_jid)
            if parent_cat and (parent_cat.get("alias") in {"uncategorised", "uncategorized"}):
                parent = 1
            elif parent_jid:
                parent = cfg.category_term_offset + parent_jid
        terms.append(
            dict(
                term_id=tid,
                name=cat.get("title") or alias,
                slug=alias,
                taxonomy="category",
                description=cat.get("description") or "",
                parent=parent,
                count=cat_counts.get(_as_int(cat["id"]), 0),
                jid=_as_int(cat["id"]),
            )
        )
    cat_tid = {t["jid"]: t["term_id"] for t in terms if t["taxonomy"] == "category"}
    tag_counts = Counter(t for a in posts for t in tagmap.get(_as_int(a["id"]), []))
    for tag in tags:
        terms.append(
            dict(
                term_id=cfg.tag_term_offset + _as_int(tag["id"]),
                name=tag.get("title") or tag.get("alias") or str(tag["id"]),
                slug=tag.get("alias") or _slugify(tag.get("title") or str(tag["id"])),
                taxonomy="post_tag",
                description=tag.get("description") or "",
                parent=0,
                count=tag_counts.get(_as_int(tag["id"]), 0),
                jid=_as_int(tag["id"]),
            )
        )
    rels = []
    for article in posts:
        pid = cfg.post_id_offset + _as_int(article["id"])
        cid = _as_int(article.get("catid"))
        if cid in cat_tid:
            rels.append((pid, cat_tid[cid]))
        for tg in sorted(set(tagmap.get(_as_int(article["id"]), []))):
            rels.append((pid, cfg.tag_term_offset + tg))
    legal_tags = [
        (_as_int(a["id"]), tagmap.get(_as_int(a["id"])))
        for a in pages
        if tagmap.get(_as_int(a["id"]))
    ]

    # Menus
    nav_items = []
    if cfg.import_menus:
        types_filter = set(cfg.menu_types) if cfg.menu_types else None
        by_type = defaultdict(list)
        for m in site_menus:
            mt = m.get("menutype") or ""
            if mt in {"", "main"} and _as_int(m.get("id")) == 1:
                continue
            if types_filter is not None and mt not in types_filter:
                continue
            by_type[mt].append(m)
        nav_term_id = cfg.nav_menu_term_offset
        for menutype, items in by_type.items():
            items = sorted(items, key=lambda m: (_as_int(m.get("lft"), 0), _as_int(m.get("id"))))
            mid_map = {}
            imported = []
            order = 0
            for m in items:
                link = m.get("link") or ""
                mtype = m.get("type") or ""
                nid = cfg.menu_item_id_offset + _as_int(m["id"])
                parent = mid_map.get(_as_int(m.get("parent_id")), 0)
                meta = {
                    "_menu_item_menu_item_parent": str(parent),
                    "_menu_item_target": "",
                    "_menu_item_classes": php_serialize([""]),
                    "_menu_item_xfn": "",
                    "_menu_item_url": "",
                }
                skip_reason = None
                if mtype == "alias":
                    params = _params(m.get("params"))
                    target = _as_int(params.get("aliasoptions"), 0)
                    target_menu = menu_by_id.get(target)
                    if target_menu and _as_int(target_menu.get("home")) == 1:
                        meta.update(
                            {
                                "_menu_item_type": "custom",
                                "_menu_item_object": "custom",
                                "_menu_item_object_id": str(nid),
                                "_menu_item_url": "/",
                            }
                        )
                    elif target_menu:
                        # Will be rewritten to the target's mapped URL when possible.
                        tlink = target_menu.get("link") or ""
                        url = "/"
                        if "view=category" in tlink:
                            cid = _link_id(tlink)
                            if cid in cat_tid:
                                meta.update(
                                    {
                                        "_menu_item_type": "taxonomy",
                                        "_menu_item_object": "category",
                                        "_menu_item_object_id": str(cat_tid[cid]),
                                    }
                                )
                            else:
                                skip_reason = "alias target category not imported"
                        elif "view=article" in tlink:
                            aid = _link_id(tlink)
                            meta.update(
                                {
                                    "_menu_item_type": "post_type",
                                    "_menu_item_object": "page" if aid in page_ids else "post",
                                    "_menu_item_object_id": str(cfg.post_id_offset + (aid or 0)),
                                }
                            )
                        elif _as_int(target_menu.get("home")) == 1 or "view=featured" in tlink:
                            meta.update(
                                {
                                    "_menu_item_type": "custom",
                                    "_menu_item_object": "custom",
                                    "_menu_item_object_id": str(nid),
                                    "_menu_item_url": "/",
                                }
                            )
                        else:
                            skip_reason = "unmapped alias target"
                    else:
                        # Empty or missing target: treat as home if the alias path is "home".
                        if (m.get("alias") or "").lower() in {"home", "homepage"} or _as_int(m.get("home")) == 1:
                            meta.update(
                                {
                                    "_menu_item_type": "custom",
                                    "_menu_item_object": "custom",
                                    "_menu_item_object_id": str(nid),
                                    "_menu_item_url": "/",
                                }
                            )
                        else:
                            skip_reason = "alias with no target"
                elif "view=category" in link:
                    cid = _link_id(link)
                    if cid in cat_tid:
                        meta.update(
                            {
                                "_menu_item_type": "taxonomy",
                                "_menu_item_object": "category",
                                "_menu_item_object_id": str(cat_tid[cid]),
                            }
                        )
                    else:
                        skip_reason = "category not imported"
                elif "com_contact" in link:
                    cid = _link_id(link)
                    if cid in contact_page_ids:
                        meta.update(
                            {
                                "_menu_item_type": "post_type",
                                "_menu_item_object": "page",
                                "_menu_item_object_id": str(contact_page_ids[cid]),
                            }
                        )
                    else:
                        skip_reason = "contact not imported"
                elif "view=article" in link and "option=com_content" in link:
                    aid = _link_id(link)
                    meta.update(
                        {
                            "_menu_item_type": "post_type",
                            "_menu_item_object": "page" if aid in page_ids else "post",
                            "_menu_item_object_id": str(cfg.post_id_offset + (aid or 0)),
                        }
                    )
                elif "view=featured" in link or _as_int(m.get("home")) == 1:
                    meta.update(
                        {
                            "_menu_item_type": "custom",
                            "_menu_item_object": "custom",
                            "_menu_item_object_id": str(nid),
                            "_menu_item_url": "/",
                        }
                    )
                elif "com_users" in link or "view=form" in link:
                    skip_reason = "account or submit-form menu items are not mapped"
                elif mtype in {"separator", "heading"}:
                    meta.update(
                        {
                            "_menu_item_type": "custom",
                            "_menu_item_object": "custom",
                            "_menu_item_object_id": str(nid),
                            "_menu_item_url": "#",
                        }
                    )
                elif mtype == "url":
                    meta.update(
                        {
                            "_menu_item_type": "custom",
                            "_menu_item_object": "custom",
                            "_menu_item_object_id": str(nid),
                            "_menu_item_url": link,
                        }
                    )
                else:
                    skip_reason = "unmapped menu item type %s" % (mtype or link)
                if skip_reason:
                    result.warnings.append("Menu item %s (%s): %s" % (m.get("id"), m.get("title"), skip_reason))
                    continue
                mid_map[_as_int(m["id"])] = nid
                order += 1
                imported.append((nid, m, order, meta))
            if not imported:
                continue
            terms.append(
                dict(
                    term_id=nav_term_id,
                    name=menutype,
                    slug=_slugify(menutype),
                    taxonomy="nav_menu",
                    description="",
                    parent=0,
                    count=len(imported),
                    jid=None,
                )
            )
            for nid, m, order, meta in imported:
                nav_items.append(dict(ID=nid, title=m.get("title") or "", order=order, meta=meta, menutype=menutype))
                wp_posts.append(
                    dict(
                        ID=nid,
                        post_author=1,
                        post_date="2000-01-01 00:00:00",
                        post_date_gmt="2000-01-01 00:00:00",
                        post_content="",
                        post_title=m.get("title") or "",
                        post_excerpt="",
                        post_status="publish",
                        comment_status="closed",
                        ping_status="closed",
                        post_password="",
                        post_name="%s-%s" % (_slugify(menutype), m.get("alias") or nid),
                        to_ping="",
                        pinged="",
                        post_modified="2000-01-01 00:00:00",
                        post_modified_gmt="2000-01-01 00:00:00",
                        post_content_filtered="",
                        post_parent=0,
                        guid="joomla-menu-%s" % m["id"],
                        menu_order=order,
                        post_type="nav_menu_item",
                        post_mime_type="",
                        comment_count=0,
                    )
                )
                for key, value in meta.items():
                    postmeta.append((nid, key, value))
                rels.append((nid, nav_term_id))
            nav_term_id += 1

    # RSS / feed widgets
    widgets_payload = None
    modules = tables.get("modules", [])
    result.module_inventory = _module_inventory(modules)
    if cfg.import_rss_widgets:
        widgets_payload = _rss_widgets(modules, cfg)
    result.widgets_sql_payload = widgets_payload

    options = {
        "permalink_structure": cfg.permalink_structure,
        "category_base": cfg.category_base,
        "tag_base": cfg.tag_base,
        "posts_per_page": str(cfg.posts_per_page),
        "posts_per_rss": "10",
        "show_on_front": "posts",
        "page_on_front": "0",
        "page_for_posts": "0",
        "default_category": "1",
        "default_comment_status": "closed",
        "default_ping_status": "closed",
        "users_can_register": "0",
        "blogdescription": cfg.site_description,
        "blogname": cfg.site_title,
        "uploads_use_yearmonth_folders": "1",
    }

    n_pages = sum(1 for p in wp_posts if p["post_type"] == "page")
    n_posts = sum(1 for p in wp_posts if p["post_type"] == "post")
    n_cats = sum(1 for t in terms if t["taxonomy"] == "category")
    n_tags = sum(1 for t in terms if t["taxonomy"] == "post_tag")
    tag_links = sum(1 for _oid, tt in rels if cfg.tag_term_offset <= tt < cfg.nav_menu_term_offset)

    state = {
        "counts": {
            "posts": n_posts,
            "pages": n_pages,
            "categories": n_cats,
            "categories_skipped": len(cats_all) - len(cats),
            "tags": n_tags,
            "tags_used": len(tag_counts),
            "tags_unused": n_tags - len(tag_counts),
            "tag_links": tag_links,
            "images_in_source": len(attachments),
            "media_files_not_migrated": skipped_media,
            "attachments": len(attachments),
            "featured": sum(1 for r in featured_report if r["thumb"]),
            "nav_items": len(nav_items),
            "authors": len(authors),
            "unpublished_articles": len(unpublished),
        },
        "featured": featured_report,
        "unresolved": [
            {"context": c, "url": u, "reason": r} for (c, u, r) in unresolved
        ],
        "page_tags_not_applied": legal_tags,
        "posts": [
            {
                "id": _as_int(a["id"]),
                "alias": a.get("alias"),
                "title": a.get("title"),
                "cat": _as_int(a.get("catid")),
                "type": "page" if _as_int(a["id"]) in page_ids else "post",
                "old": "/index.php/" + old_article_path(a),
                "new": post_url(a),
            }
            for a in arts
        ],
        "cats": [
            {
                "id": _as_int(c["id"]),
                "alias": c.get("alias"),
                "title": c.get("title"),
                "old": ("/index.php/" + cat_menu_path[c_id]) if (c_id := _as_int(c["id"])) in cat_menu_path else None,
                "new": cat_url(c),
            }
            for c in cats
        ],
        "tags": [{"id": _as_int(t["id"]), "alias": t.get("alias"), "title": t.get("title")} for t in tags],
        "space_tags": [t.get("title") for t in tags if t.get("title") != (t.get("title") or "").strip()],
        "trashed_cats": [
            {"id": _as_int(c["id"]), "path": c.get("path"), "published": c.get("published")}
            for c in cats_all
            if _as_int(c.get("published")) != 1
        ],
        "images": sorted(attachments.keys()),
        "contacts": [
            {
                "id": cid,
                "wp_id": pid,
                "old_paths": ["/index.php/" + (m.get("path") or "").strip("/") for m in contact_menu_items.get(cid, [])],
                "new": "/" + next(p["post_name"] for p in wp_posts if p["ID"] == pid) + "/",
            }
            for cid, pid in contact_page_ids.items()
        ],
        "home": {
            "aliases": ["/index.php/" + path for _m, _t, path in home_aliases if path],
            "home_path": ("/index.php/" + (home_item.get("path") or "").strip("/")) if home_item and home_item.get("path") else None,
        },
        "prefix": prefix,
        "permalink_structure": cfg.permalink_structure,
        "uploads_url": uploads_url,
        "warnings": result.warnings,
    }

    result.wp_posts = wp_posts
    result.postmeta = postmeta
    result.terms = terms
    result.rels = rels
    result.options = options
    result.state = state
    result.counts = state["counts"]
    return result


def _module_inventory(modules: list) -> list:
    rows = []
    for m in modules:
        params = _params(m.get("params"))
        rows.append(
            {
                "id": _as_int(m.get("id")),
                "title": m.get("title"),
                "module": m.get("module"),
                "position": m.get("position") or "",
                "published": _as_int(m.get("published")),
                "has_html": bool(
                    params.get("html")
                    or ((params.get("particle") or {}) if isinstance(params.get("particle"), dict) else None)
                ),
            }
        )
    return rows


def _feed_url_and_count(module: dict) -> tuple[str | None, int]:
    params = _params(module.get("params"))
    url = (
        params.get("rssurl")
        or params.get("feedurl")
        or params.get("rss_url")
        or params.get("feed_url")
        or params.get("url")
    )
    # Gantry / custom HTML sometimes is not a feed.
    if module.get("module") in {"mod_wrapper"}:
        return None, 0
    items = params.get("rssitems") or params.get("feeditems") or params.get("items") or 10
    try:
        items = int(items)
    except (TypeError, ValueError):
        items = 10
    return (str(url) if url else None), items


def _rss_widgets(modules: list, cfg: Config) -> dict | None:
    feeds = []
    for m in modules:
        if _as_int(m.get("published")) != 1:
            continue
        position = (m.get("position") or "").strip()
        if not position:
            continue
        name = (m.get("module") or "").lower()
        url, count = _feed_url_and_count(m)
        looks_feed = "rss" in name or name in {"mod_feed", "mod_newsfeed", "mod_gs_rssfeed"}
        if not looks_feed or not url:
            continue
        area = cfg.widget_areas.get(position, position)
        feeds.append((m, url, count, area))
    if not feeds:
        return None
    widget_block = {"_multiwidget": 1}
    sidebars = {"wp_inactive_widgets": [], "array_version": 3}
    index = 2
    for module, url, count, area in feeds:
        mid = module.get("id")
        title = html.escape(module.get("title") or "Feed")
        attrs = {"feedURL": url, "itemsToShow": int(count), "displayExcerpt": True}
        content = (
            '<!-- wp:group {"className":"j2wp-rss j2wp-rss-%s"} -->\n'
            '<div class="wp-block-group j2wp-rss j2wp-rss-%s">'
            '<!-- wp:heading {"level":3} -->\n<h3 class="wp-block-heading">%s</h3>\n<!-- /wp:heading -->\n\n'
            "<!-- wp:rss %s /-->"
            "</div>\n<!-- /wp:group -->"
        ) % (mid, mid, title, json.dumps(attrs, separators=(",", ":")))
        widget_block[index] = {"content": content}
        sidebars.setdefault(area, []).append("block-%d" % index)
        index += 1
    return {"widget_block": widget_block, "sidebars_widgets": sidebars}


def write_module_report(path: Path, inventory: list) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Joomla module inventory",
        "",
        "This list is for the optional Gantry / layout step. See docs/PARTICLE-MAP.md.",
        "Only published modules with a module position were typically visible on the Joomla site.",
        "",
        "| ID | Title | Type | Position | Published |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in sorted(inventory, key=lambda r: (r["published"] != 1, r["position"] == "", r["id"])):
        title = (row.get("title") or "").replace("|", "/")
        lines.append(
            "| %s | %s | %s | %s | %s |"
            % (row["id"], title, row.get("module") or "", row.get("position") or "(none)", row["published"])
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
