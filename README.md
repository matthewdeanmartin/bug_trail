# Bug Trail

[Product page](https://matthewdeanmartin.github.io/bug_trail/)

<img src="https://raw.githubusercontent.com/matthewdeanmartin/bug_trail/main/img/logo.png" width="100" height="100" alt="">

This is a workstation logger to capture bugs encountered while you are writing code.

Your app logs its errors to a SQLite database. Bug Trail shows them in a local web page: the traceback, your code around
each call, and the local variables at the time.

<img src="https://raw.githubusercontent.com/matthewdeanmartin/bug_trail/main/img/screenshot.png" width="800" alt="An error in Bug Trail: the exception, the line of code that raised it, and the local variables of each call">

There are two packages. `bug-trail-core` is the logging handler, with as few dependencies as I could manage. `bug-trail`
is the viewer.

## Installation

Both need Python 3.12 or newer. Install the handler with your app:

```bash
pip install bug-trail-core
```

Install the viewer apart from your app, so that their dependencies can't conflict:

```bash
pipx install bug-trail
```

## Usage

Add the handler to your app. See also
[example code-as-config](https://github.com/matthewdeanmartin/bug_trail/blob/main/example_code_as_config.py).

```python
import logging

import bug_trail_core

config = bug_trail_core.read_config("pyproject.toml")
handler = bug_trail_core.BugTrailHandler(config.database_path)
logging.getLogger().addHandler(handler)

logging.getLogger(__name__).error("This is an error message")
```

Then start the viewer in the same folder, and open <http://127.0.0.1:7890>. The list of logs refreshes when your app logs
something.

```bash
bug_trail start
```

Configuration is optional, in `pyproject.toml`:

```toml
[tool.bug_trail]
app_name = "myapp"           # names the default database folder
app_author = "myteam"
database_path = "errors.db"  # default: in your user config folder
source_folder = "src"        # show code from this folder; default: don't
```

Or use options: `bug_trail start --db errors.db --source src --port 8080`.

To delete the logs, use the Admin page, `bug_trail admin clear`, or `bug_trail admin reset`, which also rebuilds the tables.

## Security

The database holds the values of your variables, which can include passwords and keys. Do not publish it to the internet
or to public GitHub. Add it to your .gitignore file.

The viewer has no login, so by default it only listens on your own computer. It refuses requests that other websites make
through your browser, and only shows Python files inside `source_folder`. If you use `--host` to listen on a network,
anyone there can read and delete your logs.

To reach it through Traefik or Caddy, add a login there and use `--allowed-host`. See
[Behind a proxy](https://matthewdeanmartin.github.io/bug_trail/docs/proxy/).

## Upgrading from 3.x

Version 4 is a local web server instead of a generator of HTML files.

| 3.x | 4.0 |
|---|---|
| `bug_trail`, `bug_trail --watch` | `bug_trail start` |
| `bug_trail --clear` | `bug_trail admin clear` |
| `report_folder` | Not used. You can delete the old reports. |

Existing databases work. Upgrade `bug-trail-core` in your app to 3.2.0 or newer as well.

## Do more with your data

```bash
pipx install datasette
datasette errors.db
```

## Prior Art

Inspired by elmah. `bug_trail` is much less ambitious, as this is just a viewer for one developer.

If you want logger for a website, hosted in your Flask or Django website:

- [Flask-ErrorsHandler](https://pypi.org/project/Flask-ErrorsHandler/)
- [django-elmah](https://pypi.org/project/django-elmah/)

These are the closest "write logs to HTML" projects I could find:

- [PyLog2html](https://pypi.org/project/PyLog2html/)
- Gist - https://gist.github.com/ColinDuquesnoy/8296508
- [dblogging](https://gitlab.com/tspens/dblogging) - Uses sqlite, but does not use standard library logging framework

If you want someone else to do it all for you

- [Sentry](https://sentry.io/)

## Credits

Pages are styled with the [U.S. Web Design System](https://designsystem.digital.gov/). Its fonts and icons have their own
[licenses](https://github.com/matthewdeanmartin/bug_trail/blob/main/packages/bug-trail/src/bug_trail/static/uswds/LICENSE.md).
Bug Trail is not affiliated with the U.S. government.

## Project Links

- [GitHub](https://github.com/matthewdeanmartin/bug_trail)
- PyPI: [bug-trail](https://pypi.org/project/bug-trail/), [bug-trail-core](https://pypi.org/project/bug-trail-core/)
- [Bug Tracker](https://github.com/matthewdeanmartin/bug_trail/issues)
