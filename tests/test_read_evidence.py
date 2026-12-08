"""Tests for the pure, versioned read-evidence projection."""

from __future__ import annotations

import json

import pytest

from miles201_chat.read_evidence import READ_EVIDENCE_SCHEMA, format_read_evidence


def _payload(text: str, **kwargs) -> tuple[str, dict]:
    encoded = format_read_evidence(text, **kwargs)
    return encoded, json.loads(encoded)


def test_numbers_returned_lines_and_preserves_utf8_text() -> None:
    encoded, payload = _payload(
        "Eintrag\nÄrger über Größe\n",
        start_line=17,
        source_eof=True,
    )

    assert payload["schema"] == READ_EVIDENCE_SCHEMA
    assert payload["start_line"] == 17
    assert payload["end_line"] == 18
    assert payload["lines"] == [
        {"line": 17, "char_offset": 0, "text": "Eintrag", "line_complete": True},
        {"line": 18, "char_offset": 0, "text": "Ärger über Größe", "line_complete": True},
    ]
    assert "Ärger über Größe" in encoded
    assert payload["eof"] is True
    assert payload["truncated"] is False
    assert payload["next_cursor"] is None


def test_middle_chunk_keeps_reader_line_and_character_cursor() -> None:
    _, payload = _payload(
        "Rest\r\nFortsetzung",
        start_line=8,
        start_char_offset=12,
        source_eof=False,
    )

    assert payload["lines"] == [
        {"line": 8, "char_offset": 12, "text": "Rest", "line_complete": True},
        {"line": 9, "char_offset": 0, "text": "Fortsetzung", "line_complete": False},
    ]
    assert payload["truncation_reason"] == "source_chunk"
    assert payload["next_cursor"] == {"line": 9, "char_offset": len("Fortsetzung")}


def test_terminal_cr_waits_for_split_crlf_without_losing_utf8_cursor() -> None:
    _, first = _payload(
        "AnfangÄ🙂\r",
        start_line=7,
        start_char_offset=0,
        source_eof=False,
    )

    assert first["lines"] == [
        {
            "line": 7,
            "char_offset": 0,
            "text": "AnfangÄ🙂",
            "line_complete": False,
        }
    ]
    assert first["truncation_reason"] == "source_chunk"
    assert first["next_cursor"] == {"line": 7, "char_offset": len("AnfangÄ🙂")}

    _, second = _payload(
        "\r\nweiter",
        start_line=7,
        start_char_offset=len("AnfangÄ🙂"),
        source_eof=True,
    )
    assert second["lines"] == [
        {"line": 7, "char_offset": len("AnfangÄ🙂"), "text": "", "line_complete": True},
        {"line": 8, "char_offset": 0, "text": "weiter", "line_complete": True},
    ]
    assert second["eof"] is True
    assert second["next_cursor"] is None


def test_terminal_cr_is_standalone_line_ending_only_at_confirmed_eof() -> None:
    _, payload = _payload(
        "Ä🙂\r",
        start_line=4,
        start_char_offset=3,
        source_eof=True,
    )

    assert payload["lines"] == [
        {"line": 4, "char_offset": 3, "text": "Ä🙂", "line_complete": True}
    ]
    assert payload["eof"] is True
    assert payload["next_cursor"] is None


def test_line_limit_reports_first_omitted_line() -> None:
    _, payload = _payload("eins\nzwei\ndrei\n", start_line=1, source_eof=True, max_lines=2)

    assert [item["line"] for item in payload["lines"]] == [1, 2]
    assert payload["eof"] is False
    assert payload["truncation_reason"] == "max_lines"
    assert payload["next_cursor"] == {"line": 3, "char_offset": 0}


def test_character_limit_splits_a_single_long_line_with_cursor() -> None:
    _, payload = _payload(
        "x" * 10_000,
        start_line=4,
        source_eof=True,
        max_chars=7,
    )

    assert payload["lines"] == [
        {"line": 4, "char_offset": 0, "text": "x" * 7, "line_complete": False}
    ]
    assert payload["truncation_reason"] == "max_chars"
    assert payload["next_cursor"] == {"line": 4, "char_offset": 7}
    assert payload["eof"] is False


def test_character_offsets_count_unicode_codepoints() -> None:
    _, payload = _payload(
        "ä🙂Z",
        start_line=2,
        start_char_offset=5,
        source_eof=False,
        max_chars=2,
    )

    assert payload["lines"][0]["text"] == "ä🙂"
    assert payload["next_cursor"] == {"line": 2, "char_offset": 7}


def test_eof_completes_unterminated_last_line_without_inventing_another() -> None:
    _, payload = _payload(
        "erste\nletzte",
        start_line=1,
        source_eof=True,
        max_lines=2,
    )

    assert [item["line"] for item in payload["lines"]] == [1, 2]
    assert all(item["line_complete"] for item in payload["lines"])
    assert payload["end_line"] == 2
    assert payload["eof"] is True
    assert payload["next_cursor"] is None


def test_empty_eof_does_not_create_a_phantom_line() -> None:
    _, payload = _payload("", start_line=1, source_eof=True)

    assert payload["lines"] == []
    assert payload["start_line"] is None
    assert payload["end_line"] is None
    assert payload["eof"] is True


def test_hash_is_only_exposed_for_an_untruncated_complete_file() -> None:
    digest = "a" * 64
    _, complete = _payload(
        "äx\n",
        start_line=1,
        source_eof=True,
        source_complete=True,
        source_sha256=digest,
    )
    _, cut = _payload(
        "äx\n",
        start_line=1,
        source_eof=True,
        max_chars=1,
        source_complete=True,
        source_sha256=digest,
    )
    _, partial = _payload(
        "ä\n",
        start_line=2,
        start_char_offset=1,
        source_eof=True,
        source_sha256=digest,
    )

    assert complete["source_complete"] is True
    assert complete["source_sha256"] == digest
    assert cut["source_complete"] is False
    assert cut["source_sha256"] is None
    assert partial["source_complete"] is False
    assert partial["source_sha256"] is None


def test_source_complete_rejects_inconsistent_reader_claim() -> None:
    with pytest.raises(ValueError, match="start-at-file-beginning"):
        format_read_evidence(
            "middle",
            start_line=3,
            source_eof=True,
            source_complete=True,
        )


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"start_line": 0, "source_eof": True}, "start_line"),
        ({"start_line": 1, "source_eof": True, "max_lines": 0}, "max_lines"),
        ({"start_line": 1, "source_eof": True, "max_chars": 4001}, "max_chars"),
        ({"start_line": 1, "source_eof": True, "source_sha256": "not-a-hash"}, "source_sha256"),
        ({"start_line": 1, "source_eof": 1}, "source_eof and source_complete"),
    ],
)
def test_invalid_reader_metadata_fails_closed(kwargs: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        format_read_evidence("text", **kwargs)
