# Changelog

All notable changes to joomla-to-wordpress-migrator are documented here. This project uses [Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-11-26

First public version. It has not been tagged or published as a GitHub release yet.

### Added
- `joomla2wp convert`: reads a Joomla 3, 4 or 5 SQL dump and its `images/` folder or zip, and writes a WordPress SQL import, a WXR 1.2 file, an uploads zip, optional feed widgets, and a module inventory.
- 301 redirect map as CSV, Apache rules, and nginx snippets, with configurable permalink patterns.
- `joomla2wp check-redirects`: checks the redirect map against a running site.
- `joomla2wp inventory`: inspects a dump without writing a full import.
- Deployment guide (`DEPLOY.md`), sample configuration, a Joomla module to Gantry particle map, and a test suite that uses a synthetic Joomla fixture.
- GNU General Public License v3 or later.
