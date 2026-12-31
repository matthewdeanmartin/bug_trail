"""A logging handler must not hang, lose records or raise into the application that logs."""

import json
import logging
import sqlite3
import threading
from types import SimpleNamespace

import pytest

from bug_trail_core import read_config, venv_info
from bug_trail_core.handlers import BaseErrorLogHandler, BugTrailHandler
from bug_trail_core.sqlite3_utils import ALL_TABLES


class Unprintable:
    def __str__(self):
        raise RuntimeError("no str")

    __repr__ = __str__


def query(db_path, sql):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


@pytest.fixture(params=[True, False], ids=["one-connection", "connection-per-record"])
def app(request, tmp_path, monkeypatch):
    """A logger writing to a new database. Swallowed handler errors are collected, not printed."""
    db_path = str(tmp_path / "test.db")
    handler = BugTrailHandler(db_path, single_threaded=request.param)
    handler_errors = []
    monkeypatch.setattr(handler, "handleError", handler_errors.append)
    logger = logging.Logger("app")
    logger.addHandler(handler)
    yield SimpleNamespace(
        logger=logger, handler=handler, db_path=db_path, errors=handler_errors
    )
    handler.close()


def log_exception_with_local(logger, awkward):
    try:
        raise ValueError("boom")
    except ValueError:
        logger.exception("failed")


def circular():
    value = {}
    value["me"] = value
    return value


@pytest.mark.parametrize(
    "awkward",
    [circular(), {(1, 2): 3}, Unprintable(), [Unprintable()]],
    ids=["circular", "tuple-key", "unprintable", "nested-unprintable"],
)
def test_awkward_locals_are_recorded(app, awkward):
    log_exception_with_local(app.logger, awkward)

    assert app.errors == []
    assert query(app.db_path, "SELECT msg FROM logs") == [("failed",)]
    [(f_locals,)] = query(app.db_path, "SELECT f_locals FROM traceback_info")
    assert "awkward" in json.loads(f_locals).keys()


def test_exception_whose_str_raises(app):
    class BadError(Exception):
        __str__ = Unprintable.__str__

    try:
        raise BadError
    except BadError:
        app.logger.exception("failed")

    assert app.errors == []
    [(text,)] = query(app.db_path, "SELECT str_repr FROM exception_instance")
    assert "unprintable BadError" in text


def test_local_that_logs_while_being_serialized(app):
    class Chatty:
        def __str__(self):
            app.logger.error("from __str__")
            return "chatty"

    log_exception_with_local(app.logger, SimpleNamespace(value=Chatty()).value)

    assert app.errors == []
    messages = {row[0] for row in query(app.db_path, "SELECT msg FROM logs")}
    assert messages == {"failed", "from __str__"}


@pytest.mark.parametrize("with_exception", [True, False])
def test_tables_dropped_while_running(app, with_exception):
    """`bug_trail admin reset` drops the tables under a running application."""
    conn = sqlite3.connect(app.db_path)
    for table in ALL_TABLES:
        conn.execute(f"DROP TABLE {table}")
    conn.commit()
    conn.close()

    # In a thread, so a deadlock fails the test instead of hanging it.
    target = (
        (lambda: log_exception_with_local(app.logger, 1))
        if with_exception
        else (lambda: app.logger.error("failed"))
    )
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(timeout=20)

    assert not thread.is_alive(), "deadlock"
    assert app.errors == []
    assert query(app.db_path, "SELECT msg FROM logs") == [("failed",)]


def test_many_threads(app):
    threads = [
        threading.Thread(target=log_exception_with_local, args=(app.logger, i))
        for i in range(20)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert app.errors == []
    assert query(app.db_path, "SELECT count(*) FROM logs") == [(20,)]
    assert query(app.db_path, "SELECT count(*) FROM exception_instance") == [(20,)]


def test_database_errors_go_to_handle_error(app, monkeypatch):
    def fail(record):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(app.handler.base_handler, "emit", fail)
    app.logger.error("failed")
    assert len(app.errors) == 1


def test_record_is_not_changed_for_other_handlers(app):
    seen = []

    class Other(logging.Handler):
        def emit(self, record):
            seen.append(record)

    app.logger.addHandler(Other())
    try:
        raise ValueError("boom")
    except ValueError:
        app.logger.error("no exc_info asked for")

    assert seen[0].exc_info is None
    assert not hasattr(seen[0], "traceback")
    assert not hasattr(seen[0], "user_data")


def test_extra_is_stored_as_user_data(app):
    app.logger.error("failed", extra={"prompt": "hi"})
    [(user_data,)] = query(app.db_path, "SELECT user_data FROM logs")
    assert json.loads(user_data) == {"prompt": "hi"}


def test_close_from_another_thread_then_log_again(app):
    errors = []

    def close():
        try:
            app.handler.close()
        except Exception as error:
            errors.append(error)

    thread = threading.Thread(target=close)
    thread.start()
    thread.join()
    app.logger.error("after close")

    assert errors == []
    assert query(app.db_path, "SELECT msg FROM logs") == [("after close",)]


def test_old_database_gains_new_columns(tmp_path):
    db_path = str(tmp_path / "old.db")
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE logs (record_id TEXT PRIMARY KEY, msg TEXT)")
    conn.execute("INSERT INTO logs VALUES ('1', 'old')")
    conn.commit()
    conn.close()

    BaseErrorLogHandler(db_path).close()

    assert query(db_path, "SELECT msg, user_data FROM logs") == [("old", None)]


def test_broken_distribution_metadata_is_skipped(tmp_path, monkeypatch):
    monkeypatch.setattr(
        venv_info, "get_installed_packages", lambda: iter([(None, None, {})])
    )
    BaseErrorLogHandler(str(tmp_path / "test.db")).close()


@pytest.mark.parametrize("content", [None, b"not [ toml", b"\xff\xfe"])
def test_read_config_falls_back_to_defaults(tmp_path, content):
    path = tmp_path / "pyproject.toml"
    if content is not None:
        path.write_bytes(content)
    assert read_config(str(path)).app_name == "bug_trail"
