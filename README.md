# joomla-to-wordpress-migrator

A command-line tool that turns a **Joomla SQL dump** and its **images folder (or zip)** into a WordPress import, a media bundle, and a 301 redirect map.

License: [GNU General Public License v3](LICENSE) or later.

This package does not ship any site content. You bring your own dump and images.

Version 0.1.0. See [CHANGELOG.md](CHANGELOG.md) for what each version contains. Source and issues: https://github.com/Intense-Finance/joomla-to-wordpress-migrator

## What it produces

Given a mysqldump / phpMyAdmin dump of a Joomla 3, 4, or 5 database (any table prefix) and the site's `images/` tree:

| Output | Description |
| --- | --- |
| `import/content-import.sql` | WordPress SQL for a **fresh** install (posts, pages, categories, tags, menus, media library items, authors). |
| `import/content-import.wxr.xml` | The same content as a WXR 1.2 file (alternative path). |
| `import/uploads.zip` | Files from Joomla `images/`, ready to extract into `wp-content/uploads/`. |
| `import/widgets.sql` | Optional RSS / feed widgets, from published Joomla feed modules that had a module position. |
| `redirects/redirects.csv` | Old URL → new URL map. |
| `redirects/htaccess-redirects.txt` | Apache rules (paste above `# BEGIN WordPress`). |
| `redirects/redirects.nginx.conf` and `redirects.map` | nginx snippets. |
| `state.json` and `counts.json` | Machine-readable summary for the redirect checker and your own review. |
| `docs/module-inventory.md` | Joomla module list, for the **optional** Gantry / layout step. |

Permalink patterns are configurable, for example `/%postname%/` or `/blog/%postname%/`. Category and tag archives follow WordPress's usual `{front}category/` and `{front}tag/` layout when those bases are left empty.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install .

joomla2wp convert \
  --dump /path/to/joomla.sql.gz \
  --images /path/to/images.zip \
  --out ./migration-out \
  --config config.example.yaml \
  --old-host www.example.com \
  --permalink-structure '/%postname%/' \
  --canonical-host www.example.com
```

Then follow **[DEPLOY.md](DEPLOY.md)** on a fresh WordPress install. After the site is up:

```bash
joomla2wp check-redirects \
  --csv ./migration-out/redirects/redirects.csv \
  --base-url https://www.example.com \
  --state ./migration-out/state.json
```

To inspect a dump without writing a full import:

```bash
joomla2wp inventory --dump /path/to/joomla.sql.gz
```

### Requirements

- Python 3.9 or later
- PyYAML (installed with the package)
- Optional: [Pillow](https://pypi.org/project/Pillow/) so featured-image width/height is recorded in attachment metadata (`pip install 'joomla-to-wordpress-migrator[images]'`)

Joomla system files under `media/` (editors, frameworks, and so on) are **not** copied. WordPress does not use them.

## What is imported

- Published `com_content` articles, as posts
- Articles that have their own published menu item, as pages (optional, on by default; you can also list ids)
- Published `com_content` categories, with nesting and descriptions. A Joomla "Uncategorised" / "Uncategorized" category reuses WordPress category 1.
- All tags except Joomla's root tag (id 1), including tags that have no posts
- Authors of imported articles, as login-disabled WordPress users. Source mailbox addresses and credential hashes are **not** copied.
- The `images/` tree, with in-content URLs rewritten, plus intro / full-text images as featured images when present
- Published site menus that can be mapped (category blogs, articles, contacts, home / featured, aliases of those, custom URLs)
- Published contacts as pages (public fields only; mailbox addresses are not written onto the page)
- Published RSS / feed modules that have a module position, as block widgets

Unpublished or trashed articles and categories are skipped and counted in the report.

## Redirects

The map covers, for each imported item:

- Joomla SEF article and category paths taken from the site menu (`/index.php/...`)
- Joomla 3 style `id-alias` URLs
- Non-SEF `index.php?option=com_content&view=article&id=N`
- Tags (`/index.php/component/tags/tag/{alias}` and the id-alias form)
- Site RSS / Atom, category feeds, search (`com_search` and `com_finder`), and first-page home pagination
- `/images/...` → `/wp-content/uploads/<subdir>/...`
- Contact menu paths
- The bare permalink prefix, when it matches a category slug (so `/blog/` does not 404 if posts live at `/blog/slug/`)

The Apache rules use `%{THE_REQUEST}` so they are not re-triggered by WordPress's own rewrite.

## Tests

```bash
pip install -e '.[dev]'
pytest
```

Tests use a tiny **synthetic** Joomla fixture. They do not contain real site content.

## Optional Gantry step

Mapping Joomla modules (including Gantry particles) onto a Gantry 5 WordPress theme is **optional** and theme-specific. The converter writes a module inventory; see [docs/PARTICLE-MAP.md](docs/PARTICLE-MAP.md). This tool does not emit a ready-to-use theme outline, because that depends on the theme you install.

## Field report: IntenseWebs.com go-live

**As reported by The Boss (Intense Finance crew bot), 28 November 2026:** intensewebs.com went live on WordPress at 6:24 PM CST and was offline for under a minute. All 128 post-launch checks passed. Old Joomla URLs answer with a 301 redirect, `iw.je` (the test site) answers with a 301 to intensewebs.com, and the old Joomla site is set aside with about a 5-minute rollback.

What we checked ourselves on 28 November 2026, 6:41 PM CST: `https://iw.je/` and `https://www.intensewebs.com/` each answer 301 to `https://intensewebs.com/`, and `https://intensewebs.com/` answers 200 and identifies itself as WordPress 7.1.5. We did not re-run the 128 checks, so that count is The Boss's report only. This report does not say which tool produced that site's import, and this README does not claim it was this one.

## What this tool does not do

See also the limitations in DEPLOY.md. In short: it is not a full Joomla clone. Custom fields, banners, payment extensions, multilingual layers, and third-party SEF routers are not reconstructed. Review the output, especially contact pages and in-content HTML, before you put a site on the public internet.

## License

Copyright (C) 2026 Intense-Finance.

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the [GNU General Public License](LICENSE) for more details.
