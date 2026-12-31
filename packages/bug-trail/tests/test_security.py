"""Log messages are untrusted, and so are the other sites open in the developer's browser."""

from __future__ import annotations

import logging
import re

import pytest
from fastapi.testclient import TestClient

from bug_trail import app as app_module
from bug_trail.app import app
from bug_trail.data_code import table_row_count

ATTACK = "<script>alert(1)</script>"
PAGES = ["/", "/environment", "/system", "/admin", "/help"]


@pytest.fixture()
def db_path(tmp_path, monkeypatch):
    from bug_trail_core.handlers import BugTrailHandler

    path = str(tmp_path / "errors.db")
    monkeypatch.setattr(app_module.STATE, "db_path", path)
    monkeypatch.setattr(app_module.STATE, "source_folder", "")
    handler = BugTrailHandler(path)
    logger = logging.Logger("security-test")
    logger.addHandler(handler)
    try:
        attack_in_local = ATTACK
        raise ValueError(attack_in_local)
    except ValueError:
        logger.exception("oops %s", ATTACK, extra={"attack": ATTACK})
    handler.close()
    return path


@pytest.fixture()
def client():
    return TestClient(app, base_url="http://127.0.0.1:7890")


def detail_url(client: TestClient) -> str:
    match = re.search(r'href="(/log/[^"]+)"', client.get("/").text)
    assert match
    return match[1]


def test_logged_html_is_escaped(db_path, client):
    for url in ["/", detail_url(client)]:
        text = client.get(url).text
        assert ATTACK not in text
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text


def test_every_response_has_a_strict_csp(db_path, client):
    for url in [*PAGES, detail_url(client), "/static/js/bug_trail.js", "/missing"]:
        policy = client.get(url).headers["content-security-policy"]
        assert "default-src 'none'" in policy
        assert "unsafe" not in policy
        assert "http" not in policy


def test_pages_obey_the_csp(db_path, client):
    """The browser would silently drop inline code and anything from a CDN."""
    for url in [*PAGES, detail_url(client)]:
        text = client.get(url).text
        assert "<style" not in text
        assert not re.search(r"<[^>]+\s(style|on\w+)=", text)
        assert not re.search(r"<script(?![^>]*\ssrc=\"/static/)", text)
        for asset in re.findall(
            r'<(?:script|link|img)[^>]+(?:src|href)="([^"]+)"', text
        ):
            assert asset.startswith("/static/")
            assert client.get(asset).status_code == 200


def test_api_docs_are_off(client):
    """They load scripts from a CDN."""
    for url in ["/docs", "/redoc", "/openapi.json"]:
        assert client.get(url).status_code == 404


@pytest.mark.parametrize("action", ["clear", "reset"])
@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "null"},
        # Another app on this computer
        {"Origin": "http://127.0.0.1:8000"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_other_sites_cannot_delete_logs(db_path, client, action, headers):
    response = client.post(f"/admin/{action}", data={"confirm": "yes"}, headers=headers)
    assert response.status_code == 403
    assert table_row_count(db_path, "logs") == 1


def test_own_form_can_delete_logs(db_path, client):
    headers = {"Origin": "http://127.0.0.1:7890", "Sec-Fetch-Site": "same-origin"}
    response = client.post("/admin/clear", data={"confirm": "yes"}, headers=headers)
    assert response.status_code == 200
    assert table_row_count(db_path, "logs") == 0


@pytest.mark.parametrize(
    ("host", "status"),
    [
        ("localhost:7890", 200),
        ("192.168.1.5:7890", 200),
        ("[::1]:7890", 200),
        ("bugs.example", 200),
        # A site that points its own name at 127.0.0.1
        ("evil.example:7890", 400),
        ("localhost.evil.example", 400),
        ("127.0.0.1.evil.example", 400),
        ("", 400),
    ],
)
def test_host_names(client, host, status):
    app_module.STATE.allowed_hosts.append("bugs.example")
    try:
        assert client.get("/help", headers={"Host": host}).status_code == status
    finally:
        app_module.STATE.allowed_hosts.remove("bugs.example")


def test_unsafe_package_links_are_dropped(db_path, client):
    import sqlite3

    conn = sqlite3.connect(db_path)
    conn.execute(
        "INSERT INTO python_libraries (row_id, library_name, version, urls) VALUES "
        "('x', 'bad', '1', '{\"Homepage\": \"javascript:alert(1)\"}')"
    )
    conn.commit()
    conn.close()
    text = client.get("/environment").text
    assert "bad" in text
    assert "javascript:" not in text
