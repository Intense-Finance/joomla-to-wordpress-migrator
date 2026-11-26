# Optional: map Joomla modules to Gantry 5 particles

This step is **optional**. Most WordPress sites will use a regular theme and the imported widgets, and can ignore this file.

The converter does not write a ready-to-use Gantry outline. Layout YAML is specific to the Gantry theme you install (particle names, outline ids, and widget-area keys differ). What the converter *can* do is list the Joomla modules so you can rebuild the ones you still want.

## 1. Get the inventory

After `joomla2wp convert` (or `joomla2wp inventory --dump ... --out inventory.json`), open `docs/module-inventory.md` in the output folder.

Pay attention to:

- Modules with `published = 1` **and** a non-empty **Position**. Those are the ones Joomla actually rendered (a published module with an empty position is not shown unless another article loads it by id).
- The **Type** column (`mod_custom`, `mod_menu`, `mod_feed`, `mod_gantry5_particle`, and so on).

## 2. Typical mappings

| Joomla module type | Typical WordPress / Gantry counterpart |
| --- | --- |
| `mod_menu` | Gantry Menu particle, pointed at the imported nav menu of the same type |
| `mod_custom` (HTML) | Gantry Custom HTML / Custom particle, or a Custom HTML widget |
| `mod_gantry5_particle` | The same particle type in the WordPress Gantry theme, with HTML copied from the Joomla module params after you rewrite image URLs |
| `mod_feed` / RSS modules | WordPress RSS block, or the `import/widgets.sql` file this tool writes |
| `mod_finder` / `mod_search` | Gantry or theme search particle; the redirect map already sends Joomla search URLs to `/?s=` |
| `mod_wrapper` (iframe) | Custom HTML with an iframe, only if you still want that embed |
| `mod_login` / account menus | Usually skipped; WordPress has its own account URLs |
| `mod_breadcrumbs` | Theme or Gantry breadcrumbs particle |
| Logo / branding | Gantry Logo and Branding particles (paths into the theme's media folder) |

Image URLs inside module HTML that point at `/images/...` or the old host should be rewritten to `/wp-content/uploads/<subdir>/...`, the same way article content is rewritten. The converter does this for article and contact HTML; **module HTML is not auto-rewritten into a theme file**, because this tool does not write theme outlines.

## 3. Suggested Gantry outline shape

A common Joomla magazine / blog layout (navigation on top, content + sidebar, footer) becomes three Gantry outlines:

- **home** — assigned to the front page; sidebar particles that used the Joomla home-only module position
- **default** — assigned to everything else; sidebar particles from the default module position
- Optional **pages** outline — assigned to WordPress pages, if those should not show the blog sidebar

Widget areas you create in the outline (for example a `sidebar` position particle) must use the same id that `import/widgets.sql` expects. Set `widget_areas` in the converter config to map Joomla positions onto those ids, then regenerate the widgets file.

## 4. After you install Gantry and a theme

1. Install Gantry 5 for WordPress and the theme, from their upstream releases.
2. Copy your custom outline YAML into the theme's `custom/config/` folder (names depend on the theme).
3. Clear the Gantry cache (usually under `wp-content/cache/gantry5/` or from the Gantry admin).
4. Import `widgets.sql` if you use feed widgets.
5. Check the home page, a post, a category archive, and a page.

There is no automated "make this look exactly like my Joomla template" switch. Rebuild the outlines from the inventory and from screenshots or a crawl of the old site, then adjust.

## 5. What not to copy blindly

Do not paste unpublished or unpositioned modules into the new layout just because they appear in the inventory. Do not copy third-party tracking or social embeds into a public theme file until you have reviewed them. Do not include personal mailbox addresses in particle HTML.
