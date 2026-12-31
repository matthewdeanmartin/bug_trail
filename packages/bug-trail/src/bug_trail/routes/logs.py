"""Routes for the log list, one log entry, and the source code it points to."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse

from bug_trail import data_code as data
from bug_trail.app import STATE, app, render, source_folder
from bug_trail.source_code import SourceFolder, locate_frames
from bug_trail.view_shared import (
    humanize_time,
    humanize_time_span,
    pretty_variables,
    replace_msg_args,
)

logger = logging.getLogger(__name__)

PAGE_SIZE = 100

# Record fields that the page shows elsewhere, or that repeat others.
HIDDEN_DETAILS = {"record_id", "traceback", "user_data", "message", "asctime"}


@app.get("/", response_class=HTMLResponse)
def index(request: Request, page: int = 0) -> HTMLResponse:
    db_path = STATE.db_path
    if not db_path or not os.path.exists(db_path):
        return render(request, "view_empty.jinja")

    try:
        row_count = data.table_row_count(db_path, "logs")
    except Exception as e:  # noqa: BLE001
        logger.warning("Could not read logs table: %s", e)
        row_count = 0

    if row_count == 0:
        return render(request, "view_empty.jinja")

    page_count = (row_count + PAGE_SIZE - 1) // PAGE_SIZE
    page = min(max(0, page), page_count - 1)
    log_data = data.fetch_log_data(db_path, limit=PAGE_SIZE, offset=page * PAGE_SIZE)

    for entry in log_data:
        lineno = entry.get("lineno")
        fname = entry.get("filename") or "(unknown)"
        entry["filename_display"] = (
            f"{fname} ({lineno})" if lineno is not None else fname
        )
        entry["created"] = _display_time(entry.get("created"))
        replace_msg_args(entry)

    return render(
        request,
        "view_main.jinja",
        logs=log_data,
        page_count=page_count,
        current_page=page,
        row_count=row_count,
    )


@app.get("/log/{record_id}", response_class=HTMLResponse)
def log_detail(request: Request, record_id: str) -> HTMLResponse:
    db_path = STATE.db_path
    if not db_path or not os.path.exists(db_path):
        raise HTTPException(status_code=404, detail="No database available.")

    log = data.fetch_log_entry(db_path, record_id)
    if log is None:
        raise HTTPException(status_code=404, detail="Log entry not found.")

    code = source_folder()
    created = log["TemporalDetails"].get("created") or 0
    traceback_text = log["OtherDetails"].get("traceback") or ""
    user_data = log["OtherDetails"].get("user_data")

    frames = _frames(code, traceback_text, data.fetch_frames(db_path, record_id))
    # Innermost first: that's where it broke.
    frames.reverse()
    context = log["SourceContext"]
    logged_at = _source(code, context.get("pathname") or "", context.get("lineno") or 0)

    shown = [frame["source"] for frame in frames] + [logged_at]
    source_changed = any(
        code.changed_since(source["path"], created) for source in shown if source
    )

    _prepare_detail_view(log)
    return render(
        request,
        "view_detail.jinja",
        log=log,
        traceback=traceback_text,
        frames=frames,
        logged_at=logged_at,
        source_changed=source_changed,
        has_source_folder=code.root is not None,
        user_data=pretty_variables(user_data) if user_data else None,
    )


@app.get("/source/{path:path}", response_class=HTMLResponse)
def source_file(request: Request, path: str, line: int = 0) -> HTMLResponse:
    code = source_folder()
    relative_path = code.relative_path(path)
    html = code.whole_file(relative_path, line) if relative_path else None
    if html is None:
        raise HTTPException(
            status_code=404, detail="No such file in the source folder."
        )
    return render(request, "view_source.jinja", path=relative_path, html=html)


def _source(code: SourceFolder, path: str, line: int) -> dict[str, Any] | None:
    """The code around a line, or None if it can't be shown"""
    relative_path = code.relative_path(path)
    html = code.snippet(relative_path, line) if relative_path else None
    return {"path": relative_path, "line": line, "html": html} if html else None


def _frames(
    code: SourceFolder, traceback_text: str, stored: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Combine each frame's variables with its place in the code"""
    files = [_file_of_frame(frame["f_globals"]) for frame in stored]
    frames = []
    for frame, file, location in zip(
        stored, files, locate_frames(traceback_text, files), strict=True
    ):
        path = location.path if location else file
        frames.append(
            {
                "path": path,
                "file": os.path.basename(path) or "(unknown file)",
                "line": location.line if location else None,
                "function": location.function if location else None,
                "variables": pretty_variables(frame["f_locals"]),
                "source": (
                    _source(code, location.path, location.line) if location else None
                ),
            }
        )
    return frames


def _file_of_frame(f_globals: str | None) -> str:
    """The __file__ of the frame's module, or "" if unknown"""
    try:
        return str(json.loads(f_globals or "{}").get("__file__") or "")
    except (ValueError, AttributeError):
        return ""


def _display_time(created: Any) -> str:
    try:
        return humanize_time(created or 0)
    except (ValueError, TypeError, OverflowError, OSError):
        return str(created or "")


def _prepare_detail_view(selected_log: dict[str, dict[str, Any]]) -> None:
    """Make the fields readable, in place, and drop the empty ones."""
    ex_details = selected_log["ExceptionDetails"]
    try:
        hierarchy = json.loads(ex_details.get("exception_hierarchy") or "[]")
        ex_details["exception_hierarchy"] = [
            {"type": t, "description": d} for t, d in hierarchy if t != "object"
        ]
    except (ValueError, TypeError):
        ex_details["exception_hierarchy"] = []

    temporal = selected_log["TemporalDetails"]
    temporal["created"] = _display_time(temporal.get("created"))
    temporal.pop("msecs", None)
    try:
        formatted, _ = humanize_time_span(temporal["relativeCreated"])
        temporal["relativeCreated"] = formatted
    except (KeyError, ValueError, TypeError, OverflowError):
        temporal.pop("relativeCreated", None)

    replace_msg_args(selected_log["MessageDetails"])

    other = selected_log["OtherDetails"]
    for key in list(other):
        if key in HIDDEN_DETAILS or other[key] in (None, ""):
            del other[key]
