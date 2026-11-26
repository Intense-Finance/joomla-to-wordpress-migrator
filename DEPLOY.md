# Deploy the import on a fresh WordPress site

This is a generic sequence. It assumes you already ran:

```bash
joomla2wp convert --dump joomla.sql.gz --images images.zip --out ./migration-out --config your.yaml
```

and that you have a **new, empty** WordPress install (or a host you are willing to wipe). Do not run the SQL import against a site that already has posts you want to keep: the import deletes WordPress's stock "Hello World" / "Sample Page" rows (IDs 1–3) and inserts its own ids.

Nothing in this guide should be applied to a live production site until you have reviewed the output and you have a backup.

## 0. Back up what is already there

If the document root or database is not empty, take a full file and database backup first, and store it somewhere outside that document root. Confirm the backup opens before you delete anything.

## 1. PHP version

Use a PHP version your WordPress release and plugins support. WordPress 6.x / 7.x generally wants a current PHP 8.x. If you plan to install Contact Form 7, check that plugin's current PHP requirement before you choose a version.

## 2. Empty the document root (keep the domain / vhost)

Remove the previous application files from the document root. Keep the vhost, TLS certificate, and DNS as they are. Do not delete account-level configuration outside the document root.

## 3. Empty the database (keep the database and its user)

Drop all tables in the WordPress database, or import into a new empty database. Keep the database name and the database user if the host control panel already created them. The SQL file in this tool defaults to table prefix `wp_` (override with `wp_table_prefix` in the config). The WordPress installer must use that same prefix.

## 4. Install WordPress (manual)

Install a current WordPress from [wordpress.org](https://wordpress.org/download/). Complete the installer in the browser (site title, administrator account, table prefix `wp_` unless you changed it). Do not add sample content beyond what the installer creates; the import will replace the stock first posts.

Set the **WordPress Address** and **Site Address** to the canonical scheme and host you passed to the converter (`https` and `canonical_host`).

## 5. Import the content SQL

In the database tool of your choice (phpMyAdmin, `mysql` CLI, and so on), import `migration-out/import/content-import.sql` **right after** the installer, **before** you install plugins that may insert their own posts or forms.

Alternative path: install the official WordPress Importer plugin and load `migration-out/import/content-import.wxr.xml`. If you use WXR, replace `HOST_PLACEHOLDER` in attachment URLs first if you want the importer to fetch media from a temporary host. The SQL path plus the uploads zip is the more deterministic option.

## 6. Upload the media

Extract `migration-out/import/uploads.zip` into `wp-content/uploads/`. The zip already contains the subdirectory you configured (`joomla/` by default), so the result should be `wp-content/uploads/<subdir>/...`.

Set file permissions so the web server can read the files.

## 7. WordPress settings check

In Settings → Permalinks, confirm the structure matches the config (for example `/%postname%/` or `/blog/%postname%/`). Save permalinks once so rewrite rules are flushed.

Confirm **Settings → Reading** "Blog pages show at most" equals `posts_per_page` from the config (the redirect map uses that number for Joomla `?start=` pagination).

## 8. Plugins (optional)

Only install what you need:

- A contact-form plugin, if you want a form on a migrated contact page. The import does **not** wire a mailbox recipient for you; set the recipient in the plugin to an address you control.
- A captcha plugin, if the old Joomla site used one and you want the same protection.
- The WordPress Importer, only if you chose the WXR path.

## 9. Theme

Any theme will display the imported posts and pages. If you want the old Joomla layout back, that is a separate, optional theme project (for example a Gantry 5 theme). See [docs/PARTICLE-MAP.md](docs/PARTICLE-MAP.md). Do not expect this converter to install a theme for you.

## 10. Sidebar feed widgets (optional)

If `import/widgets.sql` was generated, import it **after** the theme is active and the widget areas exist. By default, Joomla module position names are used as WordPress sidebar ids. If your theme uses different ids, set `widget_areas` in the config and run `convert` again, or edit the SQL.

## 11. Redirects and the canonical host

**Apache:** paste the contents of `redirects/htaccess-redirects.txt` into `.htaccess` **above** `# BEGIN WordPress`. Keep the WordPress block intact.

**nginx:** use `redirects/redirects.nginx.conf` as a starting point, or build a `map` from `redirects.map`. Test the configuration (`nginx -t`) before reloading.

The rules also force the canonical host and scheme. The WordPress Address must match, or you will get redirect loops.

## 12. Verification

1. Confirm the counts in `migration-out/counts.json` against the WordPress dashboard (posts, pages, categories, tags, media).
2. Open a sample of posts, pages, category archives, tags, the home page, and the contact page. Check images and internal links.
3. Run the redirect checker:

   ```bash
   joomla2wp check-redirects \
     --csv migration-out/redirects/redirects.csv \
     --base-url https://www.example.com \
     --state migration-out/state.json
   ```

   Every listed old URL should respond `301` to the new URL, and the new URL should then respond `200`.

4. Search the rendered HTML for leftover `/images/` and leftover `/index.php/` links that should have been rewritten. Anything still outstanding is listed in `state.json` under `unresolved`.

## Limitations (do not guess past these)

The following were in scope for the method this tool was distilled from, and are implemented in a generic way:

- Standard Joomla SEF paths that come from the site menu, plus non-SEF article query strings and Joomla 3 `id-alias` forms
- `com_content` articles, categories, tags, site menus, contacts, `images/`, and RSS-like modules
- Configurable WordPress permalink prefixes

The following are **not** converted, because they are site- or extension-specific and cannot be generalized from a SQL dump alone:

- Third-party SEF routers and their custom URL tables
- Multilingual layers (Falang, JoomFish, native Joomla multilingual associations as a full mapping)
- Custom fields, banners, payment extensions, backup-extension tables, and other third-party component data
- Joomla user credential hashes and mailbox addresses (authors are created but cannot log in)
- A pixel-perfect theme / Gantry outline (optional; see docs/PARTICLE-MAP.md)
- Timezone conversion of article datetimes (values are copied as stored)
- Joomla `media/` system assets

If your Joomla site depended on one of those, plan a separate, manual step. Do not assume this tool covered it.
