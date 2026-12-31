"""The code and variables shown with an error."""

from __future__ import annotations

import logging
import os
import re
import runpy
import time
import traceback

import pytest
from fastapi.testclient import TestClient

from bug_trail import app as app_module
from bug_trail.app import app
from bug_trail.source_code import SourceFolder, locate_frames
from bug_trail.view_shared import MAX_VALUE_LENGTH, pretty_variables, replace_msg_args

CODE = """\
def divide(top, bottom):
    colors = {("a", 1): "<b>red</b>"}
    return top / bottom


def run(log):
    try:
        divide(41, 0)
    except ZeroDivisionError:
        log.exception("failed")
"""


@pytest.fixture()
def client():
    return TestClient(app, base_url="http://127.0.0.1")


@pytest.fixture()
def project(tmp_path, monkeypatch):
    """A source folder whose code has logged an error"""
    from bug_trail_core.handlers import BugTrailHandler

    folder = tmp_path / "src"
    folder.mkdir()
    code = folder / "app.py"
    code.write_text(CODE, encoding="utf-8")
    os.utime(code, (time.time() - 60,) * 2)

    db_path = str(tmp_path / "errors.db")
    monkeypatch.setattr(app_module.STATE, "db_path", db_path)
    monkeypatch.setattr(app_module.STATE, "source_folder", str(folder))
    handler = BugTrailHandler(db_path)
    logger = logging.Logger("source-test")
    logger.addHandler(handler)
    runpy.run_path(str(code))["run"](logger)
    handler.close()
    return folder


def detail(client) -> str:
    match = re.search(r'href="(/log/[^"]+)"', client.get("/").text)
    assert match
    response = client.get(match[1])
    assert response.status_code == 200
    return response.text


def test_detail_shows_code_and_locals_of_each_frame(project, client):
    text = detail(client)
    # Innermost first
    assert text.index("in app.py, line 3") < text.index("in app.py, line 8")
    assert 'href="/source/app.py?line=3#line-3"' in text
    assert re.search(r'class="hll">.*return.*top', text)
    assert "<code>bottom</code>" in text
    assert "&lt;b&gt;red&lt;/b&gt;" in text
    assert "edited after" not in text


def test_detail_warns_when_code_was_edited_later(project, client):
    later = time.time() + 60
    os.utime(project / "app.py", (later, later))
    assert "edited after" in detail(client)


def test_detail_without_source_folder(project, client, monkeypatch):
    monkeypatch.setattr(app_module.STATE, "source_folder", "")
    text = detail(client)
    assert "source_folder" in text
    assert "/source/" not in text
    assert "<code>bottom</code>" in text


def test_source_page(project, client):
    response = client.get("/source/app.py?line=3")
    assert response.status_code == 200
    assert 'id="line-3"' in response.text


def test_only_python_files_in_the_source_folder_are_served(project, client):
    (project.parent / "secret.py").write_text("password = 1")
    (project / "settings.env").write_text("password = 1")
    outside = (project.parent / "secret.py").as_posix()
    for path in [
        "../secret.py",
        "%2e%2e/secret.py",
        "..%5csecret.py",
        outside,
        "/" + outside,
        "settings.env",
        ".",
        "missing.py",
    ]:
        response = client.get(f"/source/{path}")
        assert response.status_code == 404, path
        assert "password" not in response.text


def test_symlink_cannot_leave_the_source_folder(project):
    secret = project.parent / "secret.py"
    secret.write_text("password = 1")
    try:
        (project / "link.py").symlink_to(secret)
    except OSError:
        pytest.skip("symlinks need a privilege on Windows")
    assert SourceFolder(str(project)).relative_path("link.py") is None


def test_snippet_numbers_lines_after_leading_blank_lines(tmp_path):
    (tmp_path / "a.py").write_text("\n" * 9 + "x = 1\n")
    html = SourceFolder(str(tmp_path)).snippet("a.py", 10)
    assert html is not None
    marked = re.search(r'class="hll">(.*)', html)
    assert marked and ">10<" in marked[1]


def format_error(function) -> tuple[str, int]:
    try:
        function()
    except Exception as error:
        return traceback.format_exc(), len(list(traceback.walk_tb(error.__traceback__)))
    raise AssertionError("no error")


def test_locate_frames_uses_the_last_of_chained_exceptions():
    def inner():
        raise KeyError

    def outer():
        try:
            inner()
        except KeyError as error:
            raise ValueError from error

    text, count = format_error(outer)
    frames = locate_frames(text, [__file__] * count)
    assert [frame and frame.function for frame in frames] == ["format_error", "outer"]


def test_locate_frames_with_recursion():
    def recurse(n):
        return 1 / n if n == 0 else recurse(n - 1)

    text, count = format_error(lambda: recurse(50))
    assert "Previous line repeated" in text
    frames = locate_frames(text, [__file__] * count)
    assert len(frames) == count
    assert all(frame and frame.path == __file__ for frame in frames)


def test_locate_frames_ignores_a_traceback_in_the_message():
    fake = 'Traceback (most recent call last):\n  File "/etc/x.py", line 1, in a\n  File "/etc/x.py", line 1, in b\n'

    def fail():
        raise ValueError(fake)

    text, count = format_error(fail)
    frames = locate_frames(text, [__file__] * count)
    assert [frame and frame.function for frame in frames] == ["format_error", "fail"]


def test_locate_frames_gives_up_on_mismatch():
    assert locate_frames("nonsense", ["a.py", "b.py"]) == [None, None]


def test_variables_from_older_core():
    assert pretty_variables("\"{'a': 1}\"") == [("(all variables)", "{'a': 1}")]
    assert pretty_variables(None) == []


def test_long_values_are_shortened():
    [(_, value)] = pretty_variables('{"a": "%s"}' % ("x" * 10_000))
    assert len(value) < MAX_VALUE_LENGTH + 100
    assert "10,000 characters" in value


@pytest.mark.parametrize(
    ("msg", "args", "expected"),
    [
        ("a %s", "('b',)", "a b"),
        ("a %s", "(<object>,)", "a %s % (<object>,)"),
        ("100%", "('b',)", "100% % ('b',)"),
        ("a", "()", "a"),
    ],
)
def test_message_arguments_are_never_lost(msg, args, expected):
    details = {"msg": msg, "args": args}
    replace_msg_args(details)
    assert details == {"msg": expected}


def test_chained_exceptions_do_not_disturb_the_stack(project, client):
    """bug-trail-core 3.3 also records the frames of the causes, under ids of their own."""
    from bug_trail_core.handlers import BugTrailHandler

    handler = BugTrailHandler(app_module.STATE.db_path)
    logger = logging.Logger("chain-test")
    logger.addHandler(handler)
    try:
        try:
            raise KeyError("inner")
        except KeyError as error:
            raise ValueError("outer") from error
    except ValueError:
        logger.exception("chained")
    handler.close()

    text = detail(client)
    assert "<h2>ValueError</h2>" in text
    assert text.count('class="usa-accordion__button"') == 1
