"""Log an error with the installed bug-trail-core wheel. Run by `make dist`."""

import logging
import sqlite3
import tempfile
from pathlib import Path

import bug_trail_core

with tempfile.TemporaryDirectory() as folder:
    db_path = str(Path(folder) / "smoke.db")
    handler = bug_trail_core.BugTrailHandler(db_path)
    logging.getLogger().addHandler(handler)
    try:
        raise ValueError("smoke test")
    except ValueError:
        logging.getLogger().exception("failed")
    handler.close()

    conn = sqlite3.connect(db_path)
    [(message, traceback)] = conn.execute("SELECT msg, traceback FROM logs").fetchall()
    conn.close()
    assert message == "failed"
    assert "smoke test" in traceback
print(f"bug-trail-core {bug_trail_core.__version__} wheel works")
