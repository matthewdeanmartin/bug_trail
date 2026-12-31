"""
Functions to fetch data from the SQLite database.
"""

import logging
import sqlite3
from typing import Any

from bug_trail_core.handlers import BaseErrorLogHandler

logger = logging.getLogger(__name__)

ALL_TABLES = [
    "exception_instance",
    "exception_type",
    "logs",
    "python_libraries",
    "system_info",
    "traceback_info",
]

LOGS_WITH_EXCEPTIONS = (
    "SELECT logs.*, "
    "exception_instance.args as exception_args, "
    "exception_instance.str_repr as exception_str, "
    "exception_instance.comments as comments, "
    "exception_type.name as exception_name, "
    "exception_type.docstring as exception_docstring, "
    "exception_type.hierarchy as exception_hierarchy "
    "FROM logs "
    "left outer join exception_instance "
    "on logs.record_id = exception_instance.record_id "
    "left outer join exception_type "
    "on exception_instance.type_id = exception_type.id "
)


def table_row_count(db_path: str, table_name: str) -> int:
    if table_name not in ALL_TABLES:
        raise TypeError("Bad table name.")
    conn = connect(db_path)
    try:
        cursor = conn.cursor()
    except sqlite3.ProgrammingError as ex:
        if "closed" in str(ex):
            # unexpectedly closed.
            conn = connect(db_path)
            cursor = conn.cursor()
        else:
            raise

    # table name restricted above
    cursor.execute(f"SELECT count(*) FROM {table_name};")  # nosec
    try:
        return cursor.fetchone()[0]
    except IndexError:
        return 0


def connect(db_path: str) -> sqlite3.Connection:
    """Open db, central code"""
    # Mock this to prevent extra dbs being created.
    return sqlite3.connect(db_path)


def fetch_log_data(
    db_path: str, limit: int = -1, offset: int = -1
) -> list[dict[str, Any]]:
    """
    Fetch all log records from the database.

    Args:
        conn (sqlite3.Connection): The connection to the database
        db_path (str): Path to the SQLite database
        limit (int, optional): Limit the number of records returned. Defaults to -1.
        offset (int, optional): Offset the records returned. Defaults to -1.

    Returns:
        list[dict[str, Any]]: A list of dictionaries containing all log records
    """
    # Connect to the SQLite database
    conn = connect(db_path)
    logger.debug(f"Connected to {db_path}")
    try:
        cursor = conn.cursor()
    except sqlite3.ProgrammingError as ex:
        if "closed" in str(ex):
            # unexpectedly closed.
            conn = connect(db_path)
            cursor = conn.cursor()
        else:
            raise

    # Query to fetch all rows from the logs table
    query = LOGS_WITH_EXCEPTIONS + "ORDER BY created DESC"
    if limit != -1:
        query += f" LIMIT {limit} OFFSET {offset}"
    execute_safely(cursor, query, db_path)

    # Fetching column names from the cursor
    columns = [description[0] for description in cursor.description]

    # Fetch all rows, and convert each row to a dictionary
    rows = cursor.fetchall()
    log_data = []
    for row in rows:
        log_record = dict(zip(columns, row, strict=True))
        log_data.append(log_record)

    # Close the connection
    conn.close()
    return log_data


def fetch_table_as_list_of_dict(db_path: str, table: str) -> list[dict[str, Any]]:
    """
    Fetch all log records from the database.

    Args:
        db_path (str): Path to the SQLite database
        table (str): Table to query

    Returns:
        list[dict[str, Any]]: A list of dictionaries containing all log records
    """
    if table not in ALL_TABLES:
        raise TypeError("Don't know that table.")

    # Connect to the SQLite database
    conn = connect(db_path)
    logger.debug(f"Connected to {db_path}")
    try:
        cursor = conn.cursor()
    except sqlite3.ProgrammingError as ex:
        if "closed" in str(ex):
            # unexpectedly closed.
            conn = connect(db_path)
            cursor = conn.cursor()
        else:
            raise

    # Query to fetch all rows from the logs table
    query = f"SELECT * FROM {table}"  # nosec: table name restricted above
    execute_safely(cursor, query, db_path)

    # Fetching column names from the cursor
    columns = [description[0] for description in cursor.description]

    # Fetch all rows, and convert each row to a dictionary
    rows = cursor.fetchall()
    data = []
    for row in rows:
        record = dict(zip(columns, row, strict=True))
        data.append(record)

    # Close the connection
    conn.close()
    return data


def fetch_log_entry(db_path: str, record_id: str) -> dict[str, dict[str, Any]] | None:
    """
    Fetch one log record, its fields grouped for display.

    Args:
        db_path (str): Path to the SQLite database
        record_id (str): The record's primary key

    Returns:
        dict[str, dict[str, Any]] | None: Groups of fields, or None if there is no such record
    """
    conn = connect(db_path)
    try:
        cursor = conn.cursor()
        query = LOGS_WITH_EXCEPTIONS + "WHERE logs.record_id = ?"
        execute_safely(cursor, query, db_path, (record_id,))
        row = cursor.fetchone()
        if row is None:
            return None
        columns = [description[0] for description in cursor.description]
        return group_log_record(dict(zip(columns, row, strict=True)))
    finally:
        conn.close()


def group_log_record(log_record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Group a record's fields. Those that belong to no group end up in OtherDetails."""
    groups = {
        "MessageDetails": {
            key: log_record[key] for key in ["msg", "args", "levelname", "levelno"]
        },
        "SourceContext": {
            key: log_record[key]
            for key in [
                "name",
                "pathname",
                "filename",
                "module",
                "funcName",
                "lineno",
            ]
        },
        "TemporalDetails": {
            key: log_record[key] for key in ["created", "msecs", "relativeCreated"]
        },
        "ProcessThreadContext": {
            key: log_record[key]
            for key in ["process", "processName", "thread", "threadName"]
        },
        "ExceptionDetails": {
            key: log_record.get(key)
            for key in [
                "exc_info",
                "exc_text",
                "exception_args",
                "exception_str",
                "comments",
                "exception_name",
                "exception_docstring",
                "exception_hierarchy",
            ]
        },
        "StackDetails": {key: log_record[key] for key in ["stack_info"]},
    }
    grouped = {key for group in groups.values() for key in group}
    groups["OtherDetails"] = {
        key: value for key, value in log_record.items() if key not in grouped
    }
    return groups


def fetch_frames(db_path: str, record_id: str) -> list[dict[str, Any]]:
    """
    Fetch the variables of each stack frame of a logged exception, outermost frame first.

    Args:
        db_path (str): Path to the SQLite database
        record_id (str): The log record's primary key

    Returns:
        list[dict[str, Any]]: For each frame its "f_locals" and "f_globals", as stored
    """
    conn = connect(db_path)
    try:
        cursor = conn.cursor()
        query = (
            "SELECT f_locals, f_globals FROM traceback_info "
            "WHERE exception_instance_id = ? ORDER BY frame_number"
        )
        execute_safely(cursor, query, db_path, (record_id,))
        return [
            {"f_locals": f_locals, "f_globals": f_globals}
            for f_locals, f_globals in cursor.fetchall()
        ]
    finally:
        conn.close()


def execute_safely(
    cursor: sqlite3.Cursor, query: str, db_path: str, parameters: tuple[Any, ...] = ()
) -> None:
    """
    Execute a query safely, creating the table if it doesn't exist

    Args:
        cursor (sqlite3.Cursor): The cursor to use
        query (str): The query to execute
        db_path (str): The path to the database
        parameters (tuple[Any, ...]): Values for the placeholders in the query
    """
    try:
        logger.debug(query)
        cursor.execute(query, parameters)
    except sqlite3.OperationalError as se:
        if "no such table" in str(se):
            # The handler creates any missing tables.
            BaseErrorLogHandler(db_path).close()
            cursor.execute(query, parameters)
        else:
            raise
