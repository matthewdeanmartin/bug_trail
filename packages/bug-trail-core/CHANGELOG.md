# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.3.0] - 2026-12-31
### Added
- The exceptions behind a logged exception are recorded with their variables: causes (`raise ... from`), exceptions that were being handled at the time, and up to 50 members of an `ExceptionGroup`. They are rows in `exception_instance` with a `parent_id` and a `relation`.
- Each stack frame is stored with its `filename`, `lineno` and `function`. Existing databases gain the new columns when opened.

## [3.2.0] - 2026-12-31
### Added
- Python 3.15 support.
- Fields passed to the logger with `extra=` are stored in a new `user_data` column. Existing databases gain the column when opened.

### Changed
- Requires Python 3.12 or newer; Python 3.9-3.11 are no longer supported.
- The database uses SQLite's write-ahead log, so you can view it while your application writes to it. Expect `-wal` and `-shm` files beside it.
- If a record can't be saved, the handler reports that on stderr, as other logging handlers do, instead of raising an exception in your application.

### Fixed
- Recording system information no longer crashes on machines that don't report a CPU frequency.
- Logging an exception no longer fails when a local or global variable has a circular reference, tuple dictionary keys or a broken `__str__`.
- Local variables are stored as a JSON object on Python 3.13 and newer. They were a single string.
- Logging works from any thread. By default it only worked in the thread that created the handler, and `single_threaded=False` did not help.
- Closing the handler twice, or from another thread, no longer raises an exception.
- Other handlers no longer see Bug Trail's changes to the log record, such as an added traceback.
- Creating a handler no longer fails when an installed package has broken metadata.
- `bug_trail_core --version` reports the installed version; 3.1.0 reported 3.0.0.

## [3.1.0] - 2025-06-21
## [3.0.0] - 2025-06-21
### Removed
- Remove picologging and ctags

### Changed
- Formatting and some upgrades

## [2.3.0] - 2024-01-10
## [2.2.0] - 2024-01-08
### Added
- Support for file watch

## [2.1.0] - 2024-01-07
### Added
- More data enrichments

## [2.0.0] - 2024-01-05
### Changed
- 30% less ugly

## [1.0.1] - 2024-01-04
### Added
- Quality of life logging
- Multithreading support and performance improvements
- Split into 2 libraries

### Changed
- Add quality-of-life debug logging to handler and core utility modules
- Fix version number reporting in package metadata

[3.3.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v3.2.0...v3.3.0
[3.2.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v3.1.0...v3.2.0
[3.1.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v2.3.0...v3.0.0
[2.3.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v2.2.0...v2.3.0
[2.2.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v2.1.0...v2.2.0
[2.1.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v2.0.0...v2.1.0
[2.0.0]: https://github.com/matthewdeanmartin/bug_trail/compare/v1.0.1...v2.0.0
[1.0.1]: https://github.com/matthewdeanmartin/bug_trail/compare/v1.0.0...v1.0.1
