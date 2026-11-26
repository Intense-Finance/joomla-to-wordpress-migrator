# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Intense-Finance
"""Collect Joomla images/ files from a folder or zip and pack a WordPress uploads zip."""

from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".pdf": "application/pdf",
    ".ico": "image/x-icon",
    ".bmp": "image/bmp",
    ".html": "text/html",
    ".htm": "text/html",
    ".mp4": "video/mp4",
    ".mp3": "audio/mpeg",
    ".css": "text/css",
    ".js": "application/javascript",
    ".txt": "text/plain",
    ".zip": "application/zip",
}


def _image_size(data: bytes, ext: str):
    if ext in {".svg", ".ico"}:
        return None, None
    try:
        from PIL import Image
    except ImportError:
        return None, None
    try:
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:
        return None, None


def _iter_zip_images(zfile: zipfile.ZipFile):
    names = zfile.namelist()
    # Prefer a top-level images/ folder (a typical Joomla images backup).
    has_images = any(n.startswith("images/") and not n.endswith("/") for n in names)
    if has_images:
        for name in names:
            if name.startswith("images/") and not name.endswith("/"):
                yield name, "images/" + name[len("images/") :], zfile.read(name)
        return
    # Otherwise treat every file as if it lived under images/.
    for name in names:
        if name.endswith("/"):
            continue
        rel = name.split("/", 1)[-1] if "/" in name else name
        yield name, "images/" + rel, zfile.read(name)


def _iter_folder_images(root: Path):
    root = root.resolve()
    images_dir = root / "images" if (root / "images").is_dir() else root
    for path in sorted(images_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(images_dir).as_posix()
        yield str(path), "images/" + rel, path.read_bytes()


def collect_images(source: Path, attachment_id_offset: int, uploads_subdir: str) -> tuple[dict, int]:
    """Return (attachments map keyed by 'images/...', count of skipped media/ files).

    Each attachment dict has: id, src, rel, mime, title, w, h, parent, size, data.
    """
    source = Path(source)
    skipped_media = 0
    items = []
    if source.is_file() and zipfile.is_zipfile(source):
        with zipfile.ZipFile(source) as zfile:
            skipped_media = sum(
                1 for n in zfile.namelist() if n.startswith("media/") and not n.endswith("/")
            )
            items = list(_iter_zip_images(zfile))
    elif source.is_dir():
        media_dir = source / "media"
        if media_dir.is_dir():
            skipped_media = sum(1 for p in media_dir.rglob("*") if p.is_file())
        items = list(_iter_folder_images(source))
    else:
        raise FileNotFoundError("Images source not found or not a folder/zip: %s" % source)

    sub = uploads_subdir.strip("/")
    attachments = {}
    for i, (_orig, src, data) in enumerate(sorted(items, key=lambda t: t[1])):
        rel_under_images = src[len("images/") :]
        ext = os.path.splitext(src)[1].lower()
        width = height = None
        mime = MIME.get(ext, "application/octet-stream")
        if mime.startswith("image/"):
            width, height = _image_size(data, ext)
        dest_rel = "%s/%s" % (sub, rel_under_images) if sub else rel_under_images
        attachments[src] = {
            "id": attachment_id_offset + i + 1,
            "src": src,
            "rel": dest_rel,
            "mime": mime,
            "title": os.path.splitext(os.path.basename(src))[0],
            "w": width,
            "h": height,
            "parent": 0,
            "size": len(data),
            "data": data,
        }
    return attachments, skipped_media


def write_uploads_zip(path: Path, attachments: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zfile:
        for src, info in attachments.items():
            zi = zipfile.ZipInfo(info["rel"].replace("\\", "/"), date_time=(2000, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zfile.writestr(zi, info["data"])
