"""
Another module to avoid Circular Import
"""

from __future__ import annotations

import datetime
import json
import logging
import sqlite3
from collections.abc import Mapping
from typing import Any, Union

logger = logging.getLogger(__name__)
# Prevent the bug_trail handler from re-entering itself via its own error
# messages. Propagation is off unless an app explicitly re-enables it.
logger.propagate = False

ALL_TABLES = [
    "exception_instance",
    "exception_type",
    "logs",
    "python_libraries",
    "system_info",
    "traceback_info",
]


SqliteTypes = Union[None, int, float, str, bytes, datetime.date, datetime.datetime]


def serialize_to_sqlite_supported(value: Any | None) -> SqliteTypes:
    """
    Sqlite supports None, int, float, str, bytes by default, and also knows how to adapt datetime.date and datetime.datetime
    everything else is str(value)
    >>> serialize_to_sqlite_supported(1)
    1
    >>> serialize_to_sqlite_supported(1.0)
    1.0
    """
    # if isinstance(value, NoneType):
    #     return None
    if value is None:
        return None
    if isinstance(value, (int, float, str, bytes)):
        return value
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value
    return safe_str(value)


def safe_str(value: Any) -> str:
    """
    Like str(value), but survives objects whose __str__ or __repr__ raises.
    """
    try:
        return str(value)
    except Exception:
        return f"<unprintable {type(value).__name__} object>"


def dump_variables(variables: Mapping[str, Any]) -> str:
    """
    Serialize a namespace, such as a frame's locals, to a JSON object without ever raising.

    Values JSON can't represent (circular references, tuple keys, broken __str__) become strings,
    so one awkward variable doesn't lose the rest.
    >>> dump_variables({"a": 1, "b": {(1, 2): 3}})
    '{"a": 1, "b": "{(1, 2): 3}"}'
    """
    parts = []
    # Copy: another thread may be adding globals while we iterate.
    for name, value in dict(variables).items():
        try:
            text = json.dumps(value, default=safe_str)
        except Exception:
            text = json.dumps(safe_str(value))
        parts.append(f"{json.dumps(safe_str(name))}: {text}")
    return "{" + ", ".join(parts) + "}"


def add_missing_columns(
    conn: sqlite3.Connection, table_name: str, columns: Mapping[str, str]
) -> None:
    """
    Upgrade a table made by an earlier version.

    Args:
        conn (sqlite3.Connection): The database connection
        table_name (str): One of ALL_TABLES
        columns (Mapping[str, str]): The name and type of each column that must exist
    """
    if table_name not in ALL_TABLES:
        raise TypeError("Bad table name.")
    rows = conn.execute(f"PRAGMA table_info({table_name})")  # nosec: checked above
    existing = {row[1] for row in rows}
    for name, column_type in columns.items():
        if name not in existing:
            try:
                conn.execute(
                    f"ALTER TABLE {table_name} ADD COLUMN {name} {column_type}"
                )  # nosec: names come from this package
            except sqlite3.OperationalError as error:
                # Another process may have just added it.
                if "duplicate column" not in str(error):
                    raise


def is_table_empty(conn: sqlite3.Connection, table_name: str) -> bool:
    """
    Check if the specified table is empty.

    Parameters:
    conn (sqlite3.Connection): The database connection.
    table_name (str): The name of the table to check.

    Returns:
    bool: True if the table is empty, False otherwise.
    """
    if table_name not in ALL_TABLES:
        raise TypeError("Bad table name.")
    try:
        cursor = conn.cursor()
        cursor.execute(
            f"SELECT EXISTS(SELECT 1 FROM {table_name} LIMIT 1);"
        )  # nosec: table checked above
        return cursor.fetchone()[0] == 0
    except sqlite3.Error:
        return True  # Assuming empty if an error occurs


def truncate_table(conn: sqlite3.Connection, table_name: str) -> None:
    """
    Truncate the specified table.

    Parameters:
    conn (sqlite3.Connection): The database connection.
    table_name (str): The name of the table to truncate.
    """
    if table_name not in ALL_TABLES:
        raise TypeError("Bad table name.")
    try:
        cursor = conn.cursor()
        cursor.execute(f"DELETE FROM {table_name};")  # nosec: table checked above
        conn.commit()
        # VACUUM must run outside a transaction.
        try:
            cursor.execute("VACUUM;")
        except sqlite3.OperationalError:
            pass
    except sqlite3.Error as e:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        logger.warning("truncate_table(%s) failed: %s", table_name, e)
