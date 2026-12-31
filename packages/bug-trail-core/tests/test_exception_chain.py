"""The exceptions behind the logged one are recorded too."""

import logging
import sqlite3

import pytest

from bug_trail_core.exceptions import MAX_RELATED_EXCEPTIONS
from bug_trail_core.handlers import BugTrailHandler


@pytest.fixture()
def db_path(tmp_path):
    return str(tmp_path / "test.db")


def log(db_path, function):
    """Log the exception that function raises"""
    handler = BugTrailHandler(db_path)
    handler.handleError = lambda record: pytest.fail("the handler failed")
    logger = logging.Logger("chain")
    logger.addHandler(handler)
    try:
        function()
    except BaseException:
        logger.exception("failed")
    handler.close()


def query(db_path, sql):
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


CHAIN = """
SELECT exception_type.name, child.relation, parent.str_repr
FROM exception_instance AS child
JOIN exception_type ON exception_type.id = child.type_id
LEFT JOIN exception_instance AS parent ON parent.record_id = child.parent_id
ORDER BY child.rowid
"""


def fail_with_local(secret):
    raise KeyError(secret)


def raise_from():
    try:
        fail_with_local("inner")
    except KeyError as error:
        raise ValueError("outer") from error


def test_cause(db_path):
    log(db_path, raise_from)
    assert query(db_path, CHAIN) == [
        ("ValueError", None, None),
        ("KeyError", "cause", "outer"),
    ]
    # Only the logged exception goes with the log entry, as before.
    assert query(
        db_path,
        "SELECT count(*) FROM logs JOIN exception_instance USING (record_id)",
    ) == [(1,)]


def test_frames_have_locations_and_variables(db_path):
    log(db_path, raise_from)
    frames = query(
        db_path,
        """SELECT function, filename, lineno, json_extract(f_locals, '$.secret')
        FROM traceback_info JOIN exception_instance
        ON exception_instance_id = record_id WHERE relation = 'cause' ORDER BY frame_number""",
    )
    first_line = fail_with_local.__code__.co_firstlineno
    assert [frame[0] for frame in frames] == ["raise_from", "fail_with_local"]
    assert frames[1][1:] == (__file__, first_line + 1, "inner")


def test_context(db_path):
    def fail():
        try:
            fail_with_local("inner")
        except KeyError:
            raise ValueError("outer")  # noqa: B904

    log(db_path, fail)
    assert query(db_path, CHAIN)[1] == ("KeyError", "context", "outer")


def test_from_none_hides_the_context(db_path):
    def fail():
        try:
            fail_with_local("inner")
        except KeyError:
            raise ValueError("outer") from None

    log(db_path, fail)
    assert query(db_path, CHAIN) == [("ValueError", None, None)]


def test_exception_group(db_path):
    def fail():
        raise ExceptionGroup("several", [ValueError("a"), KeyError("b")])

    log(db_path, fail)
    parent = "several (2 sub-exceptions)"
    assert query(db_path, CHAIN) == [
        ("ExceptionGroup", None, None),
        ("ValueError", "member", parent),
        ("KeyError", "member", parent),
    ]


def test_large_group_is_cut_off(db_path):
    def fail():
        raise ExceptionGroup("many", [ValueError(str(i)) for i in range(500)])

    log(db_path, fail)
    count = query(db_path, "SELECT count(*) FROM exception_instance")
    assert count == [(MAX_RELATED_EXCEPTIONS + 1,)]


def test_circular_chain(db_path):
    def fail():
        first, second = ValueError("first"), ValueError("second")
        first.__cause__, second.__cause__ = second, first
        raise first

    log(db_path, fail)
    assert len(query(db_path, CHAIN)) == 2


def test_database_from_3_2_is_upgraded(db_path):
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE exception_instance (record_id TEXT PRIMARY KEY, type_id INTEGER,
            args TEXT, str_repr TEXT, comments TEXT);
        CREATE TABLE traceback_info (id INTEGER PRIMARY KEY AUTOINCREMENT,
            exception_instance_id TEXT, frame_number INTEGER, f_locals TEXT, f_globals TEXT);
        INSERT INTO exception_instance VALUES ('old', 1, '()', 'old', '');
        """)
    conn.close()

    log(db_path, raise_from)

    rows = query(db_path, "SELECT str_repr, relation FROM exception_instance")
    assert rows == [("old", None), ("outer", None), ("'inner'", "cause")]
