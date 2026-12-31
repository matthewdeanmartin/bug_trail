# Bug Trail Core

<img src="https://raw.githubusercontent.com/matthewdeanmartin/bug_trail/main/img/logo.png" width="100" height="100">

This is a workstation logger to capture bugs encountered while you are writing code.

`bug-trail-core` is the logging handler: it writes your errors to a SQLite database. `bug-trail` is the local web app
that displays them:

<img src="https://raw.githubusercontent.com/matthewdeanmartin/bug_trail/main/img/screenshot.png" width="800" alt="An error in Bug Trail: the exception, the line of code that raised it, and the local variables of each call">

## Installation

Both packages need Python 3.12 or newer. Install `bug-trail`, the viewer, apart from your main app.

Install bug-trail-core with your app. It has as few dependencies as I could manage.
```bash
pip install bug-trail-core
```

To view the logs, install this in an isolated global virtual environment.
```bash
pipx install bug-trail
```

## Usage

Configuration is optional via a `pyproject.toml` file and the logging modules ordinary configuration options. See 
[example code-as-config](https://github.com/matthewdeanmartin/bug_trail/blob/main/example_code_as_config.py)

All keys are optional.
```toml
[tool.bug_trail]
app_name = "bug_trail"
app_author = "bug_trail"
# Defaults to bug_trail.db in your user config folder for app_name
database_path = "bug_trail.db"
# Lets the viewer show your source code
source_folder = "src"
```


```python
import bug_trail_core
import logging

section = bug_trail_core.read_config(config_path="../pyproject.toml")
handler = bug_trail_core.BugTrailHandler(
    section.database_path, minimum_level=logging.ERROR
)
logging.basicConfig(handlers=[handler], level=logging.ERROR)

logger = logging.getLogger(__name__)
logger.error("This is an error message")
```

The handler can be used from many threads. If it can't write to the database, it reports that on stderr, as other
logging handlers do, and your application carries on.

To browse the logs at http://127.0.0.1:7890:

```bash
bug_trail start --db bug_trail.db
```

## Do more with your data

```bash
pipx install datasette
datasette bug_trail.db
```

## Security
None. The database holds the local and global variables of every stack frame, which can include passwords and keys. Do
not publish it to the internet or to public GitHub. Add it to your .gitignore file.

## Prior Art
Inspired by elmah. `bug_trail` is much less ambitious, as this is just a local viewer for one developer.

If you want logger for a website, hosted in your Flask or Django website:
- [Flask-ErrorsHandler](https://pypi.org/project/Flask-ErrorsHandler/)
- [django-elmah](https://pypi.org/project/django-elmah/)

These are the closest "write logs to HTML" projects I could find:
- [PyLog2html](https://pypi.org/project/PyLog2html/)
- Gist - https://gist.github.com/ColinDuquesnoy/8296508
- [dblogging](https://gitlab.com/tspens/dblogging) - Uses sqlite, but does not use standard library logging framework

If you want someone else to do it all for you
- [Sentry](https://sentry.io/)

## Project Links

- [GitHub](https://github.com/matthewdeanmartin/bug_trail)
- [PyPI](https://pypi.org/project/bug-trail-core/)
- [Bug Tracker](https://github.com/matthewdeanmartin/bug_trail/issues)
