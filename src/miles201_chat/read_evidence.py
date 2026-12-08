"""Opt-in JSON projection for bounded, source-located text excerpts.

This module deliberately performs no file or path access and makes no
authorization decision. A caller must provide verified reader metadata.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator

READ_EVIDENCE_SCHEMA = "201miles.read-evidence.v1"
MAX_LINES = 200
MAX_CHARS = 4000

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


def _line_spans(text: str, start_line: int) -> Iterator[tuple[int, int, int, bool]]:
    """Yield (line number, start, end, terminated) spans without copying text."""
    position = 0
    line_number = start_line
    while position < len(text):
        line_start = position
        newline = text.find("\n", position)
        carriage_return = text.find("\r", position)
        candidates = [index for index in (newline, carriage_return) if index >= 0]
        if not candidates:
            yield line_number, position, len(text), False
            return

        end = min(candidates)
        if text[end] == "\r" and end + 1 < len(text) and text[end + 1] == "\n":
            position = end + 2
        else:
            position = end + 1
        yield line_number, line_start, end, True
        line_number += 1


def _validate_positive_int(value: int, name: str, maximum: int | None = None) -> None:
    if type(value) is not int or value < 1 or (maximum is not None and value > maximum):
        bound = f" between 1 and {maximum}" if maximum is not None else " greater than zero"
        raise ValueError(f"{name} must be an integer{bound}")


def _validate_nonnegative_int(value: int, name: str) -> None:
    if type(value) is not int or value < 0:
        raise ValueError(f"{name} must be a non-negative integer")


def format_read_evidence(
    text: str,
    *,
    start_line: int,
    source_eof: bool,
    start_char_offset: int = 0,
    max_lines: int = MAX_LINES,
    max_chars: int = MAX_CHARS,
    source_complete: bool = False,
    source_sha256: str | None = None,
) -> str:
    """Serialize a bounded text chunk as ``201miles.read-evidence.v1`` JSON.

    ``start_char_offset`` and emitted ``char_offset`` values count Unicode
    code points in line content; line terminators are excluded. ``source_eof``
    means the reader reached actual file EOF after ``text``. A final CR in a
    non-EOF chunk is deferred, leaving the cursor before that terminator so a
    later chunk can distinguish CRLF from a standalone CR. ``source_complete``
    is a reader assertion that this chunk begins at the start of the file and
    contains its complete contents. A digest is exposed only when the whole
    source is also present in this output without a line/character cut.
    """
    if not isinstance(text, str):
        raise TypeError("text must be str")
    _validate_positive_int(start_line, "start_line")
    _validate_nonnegative_int(start_char_offset, "start_char_offset")
    _validate_positive_int(max_lines, "max_lines", MAX_LINES)
    _validate_positive_int(max_chars, "max_chars", MAX_CHARS)
    if type(source_eof) is not bool or type(source_complete) is not bool:
        raise ValueError("source_eof and source_complete must be bool")
    if source_sha256 is not None and (
        not isinstance(source_sha256, str) or _SHA256_RE.fullmatch(source_sha256) is None
    ):
        raise ValueError("source_sha256 must be 64 lowercase hexadecimal characters")
    if source_complete and (not source_eof or start_line != 1 or start_char_offset != 0):
        raise ValueError("source_complete requires a start-at-file-beginning EOF read")

    # A trailing CR is ambiguous until the next source chunk: it may be a
    # standalone line ending or the first half of CRLF. Keep it at the cursor
    # when EOF has not been confirmed so the next read can decide losslessly.
    projection_text = text[:-1] if not source_eof and text.endswith("\r") else text

    lines: list[dict[str, object]] = []
    next_cursor: dict[str, int] | None = None
    truncation_reason: str | None = None
    remaining_chars = max_chars
    current_cursor = {"line": start_line, "char_offset": start_char_offset}

    for line_number, content_start, content_end, terminated in _line_spans(
        projection_text, start_line
    ):
        if len(lines) >= max_lines:
            next_cursor = {
                "line": line_number,
                "char_offset": start_char_offset if line_number == start_line else 0,
            }
            truncation_reason = "max_lines"
            break

        offset = start_char_offset if line_number == start_line else 0
        content_length = content_end - content_start
        if remaining_chars == 0 and content_length > 0:
            next_cursor = {"line": line_number, "char_offset": offset}
            truncation_reason = "max_chars"
            break

        emitted_length = min(content_length, remaining_chars)
        line_text = projection_text[content_start : content_start + emitted_length]
        line_is_complete = emitted_length == content_length and (terminated or source_eof)
        lines.append(
            {
                "line": line_number,
                "char_offset": offset,
                "text": line_text,
                "line_complete": line_is_complete,
            }
        )
        remaining_chars -= emitted_length

        if emitted_length < content_length:
            next_cursor = {"line": line_number, "char_offset": offset + emitted_length}
            truncation_reason = "max_chars"
            break

        if terminated:
            current_cursor = {"line": line_number + 1, "char_offset": 0}
        else:
            current_cursor = {"line": line_number, "char_offset": offset + content_length}
            if not source_eof:
                next_cursor = current_cursor
                truncation_reason = "source_chunk"
                break

    if truncation_reason is None:
        if source_eof:
            eof = True
        else:
            eof = False
            next_cursor = current_cursor
            truncation_reason = "source_chunk"
    else:
        eof = False

    output_is_complete = (
        source_complete
        and eof
        and truncation_reason is None
        and start_line == 1
        and start_char_offset == 0
    )
    payload = {
        "schema": READ_EVIDENCE_SCHEMA,
        "start_line": lines[0]["line"] if lines else None,
        "end_line": lines[-1]["line"] if lines else None,
        "lines": lines,
        "eof": eof,
        "truncated": not eof,
        "truncation_reason": truncation_reason,
        "next_cursor": next_cursor,
        "source_complete": output_is_complete,
        "source_sha256": source_sha256 if output_is_complete else None,
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
