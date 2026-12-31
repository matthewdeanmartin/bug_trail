# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [4.0.0] - 2026-12-31
### Added
- The stack of each exception, with the local variables of every call.
- Your code around each call, when you set `source_folder` or `--source`. Only Python files in that folder are shown.
- `bug_trail start` shows your logs in a local web page that refreshes when your app logs something.
- `bug_trail admin clear` and `bug_trail admin reset`, also on the Admin page.
- `--allowed-host` accepts requests for another host name, for use behind a proxy.
- Fields passed to the logger with `extra=` are shown.
- Help page with setup instructions.
- Python 3.15 support.

### Changed
- Requires bug-trail-core 3.2.0 or newer.
- Pages use the U.S. Web Design System, served by the viewer itself. Nothing is loaded from the internet.

### Removed
- Generating HTML files. Use `bug_trail start` instead; `report_folder` has no effect.
- The `--watch` option. The log list always refreshes.
- The `--clear` option. Use `bug_trail admin clear`.

### Fixed
- A message whose arguments can't be formatted is shown with its arguments.

### Security
- Pages have a Content-Security-Policy that blocks inline scripts and all outside resources.
- Requests that other websites make through your browser are refused, so they can't read or delete your logs.

## [3.0.0] - 2025-06-21
### Changed
- Remove picologging and ctags dependencies
- Code modernization and formatting

### Fixed
- Build script improvements

## [2.3.0] - 2024-01-10
### Added
- File watch support
- Data enrichments

## [2.0.1] - 2024-01-05
### Changed
- Fix `--config` CLI argument to accept a string path rather than a boolean flag
- Add `--version` output that reflects the actual installed package version
- Enable verbose logging via `--verbose` flag using standard logging configuration

## [2.0.0] - 2024-01-05
### Changed
- 30% less code ugliness

## [1.0.1] - 2024-01-04
### Changed
- Add quality-of-life debug logging to data fetching, filesystem utilities, and view rendering
- Fix version number reporting in the installed package metadata

## [1.0.0] - 2024-01-04
### Added
- Initial release
- Performance and multithreading support
- Split into separate libraries
- Quality of life logging improvements

[4.0.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v3.0.0...v4.0.0
[3.0.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v2.3.0...v3.0.0
[2.3.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v2.0.1...v2.3.0
[2.0.1]: https://github.com/matthewdeanmartin/bug_trail/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v1.0.1...v2.0.0
[1.0.1]: https://github.com/matthewdeanmartin/bug_trail/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/matthewdeanmartin/bug_trail/releases/tag/v1.0.0
