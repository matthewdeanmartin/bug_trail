"""
This module contains custom logging handlers.
"""

from __future__ import annotations

import copy
import logging
import re
import sqlite3
import sys
import threading
import traceback
import uuid
from collections.abc import Callable, Generator
from contextlib import contextmanager
from importlib.resources import as_file, files
from typing import Any

from bug_trail_core.exceptions import (
    MAX_RELATED_EXCEPTIONS,
    create_exception_instance_table,
    create_exception_type_table,
    create_traceback_info_table,
    get_related_exceptions,
    insert_exception_instance,
    insert_exception_type,
    insert_traceback_info,
)
from bug_trail_core.sqlite3_utils import (
    dump_variables,
    is_table_empty,
    serialize_to_sqlite_supported,
)
from bug_trail_core.system_info import create_system_info_table, record_system_info
from bug_trail_core.venv_info import create_python_libraries_table, record_venv_info


class BaseErrorLogHandler:
    """
    A custom logging handler that logs to a SQLite database.
    """

    def __init__(
        self,
        db_path: str,
        pico: bool = False,
        minimum_level: int = logging.ERROR,
        single_threaded: bool = True,
    ) -> None:
        """
        Initialize the handler
        Args:
            db_path (str): Path to the SQLite database
            pico (bool): Unused, kept for compatibility
            minimum_level (int): Records below this level are ignored
            single_threaded (bool): If True, keep one connection open. If False, open and close one per
                record. Both are safe to use from many threads.
        """
        self.single_threaded = single_threaded
        self.db_path = db_path
        self.pico = pico
        self.minimum_level = minimum_level
        self.create_table_sql: str = ""
        self.formatted_sql = ""
        self.field_names: list[str] = []
        # Reentrant: serializing a local variable can run code that logs.
        self._lock = threading.RLock()
        self._inserting_exception = False
        self.conn: sqlite3.Connection | None = None

        # Ensure tables exist
        with self._connection() as conn:
            self._create_schema(conn)
            if is_table_empty(conn, "system_info"):
                record_system_info(conn)
            if is_table_empty(conn, "python_libraries"):
                record_venv_info(conn)

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection]:
        """
        Hold the lock and an open connection
        """
        with self._lock:
            opened_here = self.conn is None
            if opened_here:
                self.reopen()
            assert self.conn is not None
            try:
                yield self.conn
            except BaseException:
                self.conn.rollback()
                raise
            finally:
                if opened_here and not self.single_threaded:
                    self.conn.close()
                    self.conn = None

    def _create_schema(self, conn: sqlite3.Connection) -> None:
        """Create any missing tables"""
        self._create_logs_table(conn)
        create_exception_type_table(conn)
        create_exception_instance_table(conn)
        create_traceback_info_table(conn)
        create_system_info_table(conn)
        create_python_libraries_table(conn)

    def _with_schema(self, conn: sqlite3.Connection, write: Callable[[], Any]) -> None:
        """Run a write, recreating the tables if they were dropped, e.g. by `bug_trail admin reset`"""
        try:
            write()
        except sqlite3.OperationalError as error:
            if "no such table" not in str(error):
                raise
            self._create_schema(conn)
            write()

    def reopen(self) -> None:
        """Reopen the connection"""
        if self.conn is not None:
            try:
                self.conn.close()
            except sqlite3.ProgrammingError:
                pass
        # Any thread may log. self._lock, not sqlite3's thread check, keeps that safe.
        self.conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self.conn.execute(
            "PRAGMA journal_mode = WAL;"
        )  # WAL is generally better for concurrency
        self.conn.execute("PRAGMA synchronous = NORMAL;")

    def create_table(self) -> None:
        """
        Create the logs table if it doesn't exist
        """
        with self._connection() as conn:
            self._create_logs_table(conn)

    def _create_logs_table(self, conn: sqlite3.Connection) -> None:
        """Create or upgrade the logs table"""
        # Locate the resource file
        source = files("bug_trail_core").joinpath("create_table.sql")

        with as_file(source) as file:
            self.create_table_sql = file.read_text(encoding="utf-8")

        if not self.create_table_sql:
            # Fallback schema if file not found
            self.create_table_sql = """CREATE TABLE IF NOT EXISTS logs (
                record_id TEXT PRIMARY KEY,
                args TEXT,
                asctime TEXT,
                created REAL,
                exc_info TEXT,
                exc_text TEXT,
                filename TEXT,
                funcName TEXT,
                levelname TEXT,
                levelno INTEGER,
                lineno INTEGER,
                message TEXT,
                module TEXT,
                msecs REAL,
                msg TEXT,
                name TEXT,
                pathname TEXT,
                process INTEGER,
                processName TEXT,
                relativeCreated REAL,
                stack_info TEXT,
                thread INTEGER,
                threadName TEXT,
                traceback TEXT,
                taskName TEXT,
                user_data TEXT
            )"""

        # Extract known field names from the SQL to avoid 'extra' crash
        self.field_names = []
        # Find all content within parentheses of CREATE TABLE
        match = re.search(
            r"CREATE TABLE IF NOT EXISTS logs\s*\((.*)\)",
            self.create_table_sql,
            re.DOTALL | re.IGNORECASE,
        )
        if match:
            column_defs = match.group(1).split(",")
            for col_def in column_defs:
                col_def = col_def.strip()
                if not col_def:
                    continue
                # Extract first word as column name
                parts = col_def.split()
                if parts:
                    col_name = parts[0].strip()
                    if col_name.upper() not in (
                        "PRIMARY",
                        "FOREIGN",
                        "CONSTRAINT",
                        "CHECK",
                        "UNIQUE",
                    ):
                        self.field_names.append(col_name)

        conn.execute(self.create_table_sql)
        self._migrate_schema(conn)

    def _migrate_schema(self, conn: sqlite3.Connection) -> None:
        """Add any missing columns from field_names to an existing logs table."""
        try:
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(logs)")
            existing = {row[1] for row in cursor.fetchall()}
            for field in self.field_names:
                if field in existing:
                    continue
                try:
                    cursor.execute(f"ALTER TABLE logs ADD COLUMN {field} TEXT")  # nosec
                except sqlite3.OperationalError:
                    pass
            conn.commit()
        except sqlite3.Error:
            pass

    def emit(self, record: logging.LogRecord) -> None:
        """
        Insert a log record into the database

        Args:
            record (logging.LogRecord): The log record to be inserted
        """
        if record.levelno < self.minimum_level:
            return

        # Other handlers share this record, so annotate a copy.
        record = copy.copy(record)

        # clientside primary key
        record_id = str(uuid.uuid4())
        if not record.exc_info:
            record.exc_info = sys.exc_info()
            if not record.exc_info[0]:
                record.exc_info = None

        # Check if there is exception information
        exception: BaseException | None = None
        if record.exc_info:
            exception = record.exc_info[1]
            # Format the traceback
            traceback_str = "".join(traceback.format_exception(*record.exc_info))
            record.traceback = traceback_str
        else:
            record.traceback = None

        # Prepare arguments, capturing 'extra' fields into user_data
        known_attrs = set(self.field_names)
        user_data = {}
        # Attributes to ignore (internal to LogRecord or already handled)
        internal_attrs = {
            "getMessage",
            "exc_info",
            "exc_text",
            "stack_info",
            "record_id",
        }

        for attr in dir(record):
            if attr.startswith("__") or attr in internal_attrs:
                continue
            if attr not in known_attrs:
                val = getattr(record, attr)
                if not callable(val):
                    user_data[attr] = val

        record.user_data = dump_variables(user_data) if user_data else None

        if not self.formatted_sql:
            # record_id is already in field_names (it is the PK column in the
            # schema), so don't prepend it again.
            fields = (
                self.field_names
                if "record_id" in self.field_names
                else ["record_id"] + self.field_names
            )
            placeholders = ", ".join(["?" for _ in fields])
            self.formatted_sql = (
                f"INSERT INTO logs ({', '.join(fields)}) VALUES ({placeholders})"
            )

        if "record_id" in self.field_names:
            args = [
                record_id if field == "record_id" else getattr(record, field, None)
                for field in self.field_names
            ]
        else:
            args = [record_id] + [
                getattr(record, field, None) for field in self.field_names
            ]
        args = [serialize_to_sqlite_supported(arg) for arg in args]

        with self._connection() as conn:
            # When a local variable's __str__ logs, skip the frames or we would serialize it again, forever.
            if exception is not None and not self._inserting_exception:
                self._inserting_exception = True
                try:
                    self._insert_exception(conn, record_id, exception)
                finally:
                    self._inserting_exception = False
            self._with_schema(conn, lambda: conn.execute(self.formatted_sql, args))
            conn.commit()

    def _insert_exception(
        self, conn: sqlite3.Connection, record_id: str, exception: BaseException
    ) -> None:
        """Record the exception, and those it came from, with their types and stack frames"""
        pending: list[tuple[str, BaseException, str | None, str | None]] = [
            (record_id, exception, None, None)
        ]
        # Chains can be circular.
        seen = {id(exception)}
        for instance_id, current, parent_id, relation in pending:
            self._insert_one_exception(conn, instance_id, current, parent_id, relation)
            for related_as, related in get_related_exceptions(current):
                if id(related) not in seen and len(pending) <= MAX_RELATED_EXCEPTIONS:
                    seen.add(id(related))
                    # The loop goes on to what is added here.
                    pending.append(
                        (str(uuid.uuid4()), related, instance_id, related_as)
                    )

    def _insert_one_exception(
        self,
        conn: sqlite3.Connection,
        instance_id: str,
        exception: BaseException,
        parent_id: str | None,
        relation: str | None,
    ) -> None:
        # not unique per log entry
        self._with_schema(conn, lambda: insert_exception_type(conn, exception))
        # unique per log entry
        self._with_schema(
            conn,
            lambda: insert_exception_instance(
                conn, instance_id, exception, parent_id=parent_id, relation=relation
            ),
        )
        self._with_schema(
            conn,
            lambda: insert_traceback_info(conn, instance_id, exception.__traceback__),
        )

    def safe_execute(self, sql: str, args: list[Any]) -> None:
        """Run and commit one statement, creating missing tables if needed"""
        with self._connection() as conn:
            self._with_schema(conn, lambda: conn.execute(sql, args))
            conn.commit()

    def close(self) -> None:
        """
        Close the connection to the database. Safe to call twice, and from any thread.
        """
        with self._lock:
            if self.conn is not None:
                self.conn.close()
                self.conn = None


class BugTrailHandler(logging.Handler):
    """
    A custom logging handler that logs to a SQLite database.
    """

    def __init__(
        self,
        db_path: str,
        minimum_level: int = logging.ERROR,
        single_threaded: bool = True,
    ) -> None:
        """
        Initialize the handler
        Args:
            db_path (str): Path to the SQLite database
            minimum_level (int): Records below this level are ignored
            single_threaded (bool): If True, keep one connection open. If False, open and close one per
                record. Both are safe to use from many threads.
        """
        self.base_handler = BaseErrorLogHandler(
            db_path, minimum_level=minimum_level, single_threaded=single_threaded
        )
        super().__init__()

    def emit(self, record: logging.LogRecord) -> None:
        """
        Insert a log record into the database

        Args:
            record (logging.LogRecord): The log record to be inserted
        """
        try:
            self.base_handler.emit(record)
        except Exception:
            # The logging convention: report to stderr, never break the application.
            self.handleError(record)

    def close(self) -> None:
        """
        Close the connection to the database
        """
        self.base_handler.close()
        super().close()
