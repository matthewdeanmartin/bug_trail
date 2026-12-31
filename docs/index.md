# Bug Trail

**Bug Trail** is a lightweight, local error logger for Python applications, inspired by ELMAH (Error Logging Modules and Handlers).

It captures exceptions and log messages in a SQLite database during development and shows them in a local web page, making it ideal for "in the dark" applications like background workers, LLM-driven agents, and multithreaded scripts.

![An error in Bug Trail: the exception, the line of code that raised it, and the local variables of each call](https://raw.githubusercontent.com/matthewdeanmartin/bug_trail/main/img/screenshot.png)

## Key Features

- **Your code, at the moment it failed**: Each call in the stack with the code around it and its local variables.
- **Live**: The list of logs refreshes when your app logs something.
- **LLM Ready**: Extra fields, such as prompts and completions, are stored and shown with the error.
- **Local First**: Your error data stays on your machine. The viewer loads nothing from the internet.

## Quick Start

1. **Install**:
   ```bash
   pip install bug-trail-core   # with your app
   pipx install bug-trail       # the viewer
   ```

2. **Integrate**:
   ```python
   import logging
   import bug_trail_core

   handler = bug_trail_core.BugTrailHandler("errors.db")
   logging.basicConfig(handlers=[handler], level=logging.ERROR)
   ```

3. **View**:
   ```bash
   bug_trail start --db errors.db --source src
   ```

   Then open <http://127.0.0.1:7890>.
