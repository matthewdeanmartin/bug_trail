# Viewer Features

## Logs

The first page lists what was logged, newest first, with its level, message, exception and location. It refreshes when your app logs something.

## One log entry

Select a message to see:

- **Stack**: Every call that led to the exception, innermost first, with its **local variables** and the **code** around it. If one exception was raised from another, this covers the last one; the traceback shows both.
- **Traceback**: As Python prints it.
- **Additional data**: Fields passed with `extra=`, such as an LLM prompt. See [Programmer Usage](usage.md).
- **Logged at**: The code, process and thread that logged the entry.

### Show your code

Tell the viewer where your code is, in `pyproject.toml`:

```toml
[tool.bug_trail]
source_folder = "src"
```

or with `bug_trail start --source src`. Relative paths start from the folder where you run the command.

Only Python files inside that folder are shown. You see the code as it is now, not as it was when the error happened. If a file was edited since, the page says so.

## Python environment and system info

The libraries installed in your app's environment, and its operating system, CPU, memory and disk space. These are recorded once, when the database is created.

## Admin

Delete every log entry, or also rebuild the database. The same from the command line:

```bash
bug_trail admin clear
bug_trail admin reset
```

## Security

Logs hold the values of your variables, which can include passwords. The viewer has no login, so by default it only listens on your own computer. It also refuses requests that other websites make through your browser.

| Option | Effect |
|---|---|
| `--host 0.0.0.0` | Listen on your network. Anyone there can read and delete your logs. |
| `--allowed-host NAME` | Accept requests for this host name. Can be repeated. See [Behind a Proxy](proxy.md). |
