"""Show the code around an error. Only Python files inside the configured source folder are read."""

from __future__ import annotations

import os
import re
import tokenize
from dataclasses import dataclass
from pathlib import Path

from markupsafe import Markup
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import PythonLexer

CONTEXT_LINES = 5
MAX_SOURCE_BYTES = 2_000_000

TRACEBACK_HEADER = "Traceback (most recent call last):"
FRAME_LINE = re.compile(
    r'^  File "(?P<path>.+)", line (?P<line>\d+), in (?P<function>.+)$'
)
REPEATED_LINE = re.compile(r"^  \[Previous line repeated (\d+) more times?\]$")


@dataclass(frozen=True)
class FrameLocation:
    """Where a stack frame was executing"""

    path: str
    line: int
    function: str


def _parse_frames(text: str) -> list[FrameLocation]:
    frames: list[FrameLocation] = []
    for line in text.splitlines():
        if match := FRAME_LINE.match(line):
            frames.append(
                FrameLocation(match["path"], int(match["line"]), match["function"])
            )
        elif (match := REPEATED_LINE.match(line)) and frames:
            frames.extend([frames[-1]] * int(match[1]))
    return frames


def locate_frames(traceback_text: str, files: list[str]) -> list[FrameLocation | None]:
    """
    Find the path, line and function of each stored frame in the formatted traceback, the only place
    where they're recorded.

    Args:
        traceback_text (str): As formatted by the traceback module. Chained exceptions come first, and
            messages may themselves contain tracebacks.
        files (list[str]): The file of each frame, or "" where unknown, to recognize the right traceback
    """
    for section in reversed(traceback_text.split(TRACEBACK_HEADER)[1:]):
        frames = _parse_frames(section)[: len(files)]
        if len(frames) == len(files) and all(
            not file or os.path.basename(file) == os.path.basename(frame.path)
            for file, frame in zip(files, frames, strict=True)
        ):
            return list(frames)
    return [None] * len(files)


class SourceFolder:
    """The only folder whose code the viewer may show"""

    def __init__(self, folder: str) -> None:
        self.root = Path(folder).resolve() if folder else None

    def relative_path(self, path: str) -> str | None:
        """The path within the source folder, or None if it isn't a Python file in there"""
        if self.root is None or not path:
            return None
        try:
            # Resolving follows symlinks and removes "..", so neither can lead outside.
            resolved = (self.root / path).resolve()
            if resolved.suffix != ".py" or not resolved.is_file():
                return None
            return resolved.relative_to(self.root).as_posix()
        except (OSError, ValueError):
            return None

    def _read(self, relative_path: str) -> str | None:
        assert self.root is not None
        path = self.root / relative_path
        try:
            if path.stat().st_size > MAX_SOURCE_BYTES:
                return None
            # Honors the file's encoding declaration
            with tokenize.open(path) as file:
                return file.read()
        except (OSError, SyntaxError, UnicodeDecodeError):
            return None

    def changed_since(self, relative_path: str, timestamp: float) -> bool:
        """Was the file edited after the error? Then line numbers may be off."""
        assert self.root is not None
        try:
            return (self.root / relative_path).stat().st_mtime > timestamp
        except OSError:
            return False

    def snippet(self, relative_path: str, line: int) -> Markup | None:
        """The highlighted lines around an error"""
        code = self._read(relative_path)
        if code is None:
            return None
        lines = code.split("\n")
        if not 1 <= line <= len(lines):
            return None
        start = max(1, line - CONTEXT_LINES)
        chosen = lines[start - 1 : line + CONTEXT_LINES]
        return _highlight("\n".join(chosen), start, line - start + 1)

    def whole_file(self, relative_path: str, line: int) -> Markup | None:
        """The highlighted file. Each line has the id line-N."""
        code = self._read(relative_path)
        return None if code is None else _highlight(code, 1, line, anchors=True)


def _highlight(
    code: str, first_line: int, marked_line: int, anchors: bool = False
) -> Markup:
    formatter = HtmlFormatter(
        linenos="inline",
        linenostart=first_line,
        hl_lines=[marked_line],
        lineanchors="line" if anchors else "",
        wrapcode=True,
    )
    # Keep blank lines at the start, or the numbering would shift.
    lexer = PythonLexer(stripnl=False)
    # Pygments escapes the code itself.
    return Markup(highlight(code, lexer, formatter))  # nosec
