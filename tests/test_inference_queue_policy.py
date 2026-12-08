"""Deterministic tests for the pure host-side inference queue policy."""

from __future__ import annotations

from typing import Literal

import pytest

from miles201_chat import QueueTicket as PublicQueueTicket
from miles201_chat import select_next_ticket as public_select_next_ticket
from miles201_chat.inference_queue_policy import (
    MAX_CONSECUTIVE_FOREGROUND,
    QueuePolicyError,
    QueueTicket,
    select_next_ticket,
)


TARGET = "validated-target-digest"


def ticket(
    ticket_id: str,
    priority: Literal["foreground", "background"],
    sequence: int,
    target_key: str = TARGET,
) -> QueueTicket:
    return QueueTicket(ticket_id, priority, sequence, target_key)


def test_policy_is_available_from_package_public_api():
    assert PublicQueueTicket is QueueTicket
    assert public_select_next_ticket is select_next_ticket


def test_foreground_is_fifo_and_background_gets_a_turn_after_three():
    waiting = [
        ticket("f-3", "foreground", 30),
        ticket("b-1", "background", 10),
        ticket("f-1", "foreground", 11),
        ticket("b-2", "background", 12),
        ticket("f-2", "foreground", 20),
        ticket("f-4", "foreground", 40),
    ]
    streak = 0

    for expected_id in ("f-1", "f-2", "f-3", "b-1", "f-4", "b-2"):
        decision = select_next_ticket(
            waiting,
            foreground_streak=streak,
            expected_target_key=TARGET,
        )
        assert decision.ticket is not None
        assert decision.ticket.ticket_id == expected_id
        waiting.remove(decision.ticket)
        streak = decision.next_foreground_streak

    assert waiting == []
    assert MAX_CONSECUTIVE_FOREGROUND == 3


def test_background_only_uses_fifo_and_resets_streak():
    decision = select_next_ticket(
        [ticket("b-2", "background", 20), ticket("b-1", "background", 10)],
        foreground_streak=2,
        expected_target_key=TARGET,
    )

    assert decision.ticket == ticket("b-1", "background", 10)
    assert decision.next_foreground_streak == 0
    assert decision.reason == "background_only"


def test_no_background_resets_streak_before_later_background_arrives():
    foreground = select_next_ticket(
        [ticket("f-1", "foreground", 1)],
        foreground_streak=MAX_CONSECUTIVE_FOREGROUND,
        expected_target_key=TARGET,
    )
    assert foreground.ticket == ticket("f-1", "foreground", 1)
    assert foreground.next_foreground_streak == 0
    assert foreground.reason == "foreground_only"

    next_decision = select_next_ticket(
        [ticket("f-2", "foreground", 2), ticket("b-1", "background", 3)],
        foreground_streak=foreground.next_foreground_streak,
        expected_target_key=TARGET,
    )
    assert next_decision.ticket == ticket("f-2", "foreground", 2)
    assert next_decision.next_foreground_streak == 1


def test_empty_snapshot_resets_streak():
    decision = select_next_ticket(
        [], foreground_streak=2, expected_target_key=TARGET
    )

    assert decision.ticket is None
    assert decision.next_foreground_streak == 0
    assert decision.reason == "empty"


def test_legacy_foreground_marker_blocks_new_tickets_without_counting():
    decision = select_next_ticket(
        [ticket("f-1", "foreground", 1), ticket("b-1", "background", 2)],
        foreground_streak=2,
        expected_target_key=TARGET,
        legacy_foreground_pending=True,
    )

    assert decision.ticket is None
    assert decision.next_foreground_streak == 2
    assert decision.reason == "legacy_foreground_pending"


def test_selection_does_not_mutate_ticket_snapshot():
    waiting = (
        ticket("b-1", "background", 2),
        ticket("f-1", "foreground", 1),
    )
    before = waiting

    decision = select_next_ticket(
        waiting, foreground_streak=0, expected_target_key=TARGET
    )

    assert decision.ticket == waiting[1]
    assert waiting == before


def test_mismatched_model_target_is_rejected():
    with pytest.raises(QueuePolicyError, match="host binding"):
        select_next_ticket(
            [ticket("f-1", "foreground", 1, "another-target")],
            foreground_streak=0,
            expected_target_key=TARGET,
        )


def test_global_fifo_and_fairness_include_multiple_host_validated_targets():
    allowed_targets = {"qwen-27b", "gemma-12b"}
    waiting = [
        ticket("qwen-f1", "foreground", 10, "qwen-27b"),
        ticket("gemma-b1", "background", 20, "gemma-12b"),
        ticket("gemma-f1", "foreground", 30, "gemma-12b"),
        ticket("qwen-b2", "background", 40, "qwen-27b"),
    ]

    decision = select_next_ticket(
        waiting,
        foreground_streak=MAX_CONSECUTIVE_FOREGROUND,
        trusted_target_keys=allowed_targets,
    )

    assert decision.ticket == waiting[1]
    assert decision.next_foreground_streak == 0
    assert decision.reason == "background_fairness"


def test_multiple_targets_share_one_global_foreground_fifo_order():
    decision = select_next_ticket(
        [
            ticket("gemma-f2", "foreground", 20, "gemma-12b"),
            ticket("qwen-f1", "foreground", 10, "qwen-27b"),
        ],
        foreground_streak=0,
        trusted_target_keys=("qwen-27b", "gemma-12b"),
    )

    assert decision.ticket is not None
    assert decision.ticket.ticket_id == "qwen-f1"


def test_untrusted_target_rejects_entire_mixed_snapshot():
    with pytest.raises(QueuePolicyError, match="not trusted"):
        select_next_ticket(
            [
                ticket("qwen-f1", "foreground", 1, "qwen-27b"),
                ticket("unknown-f1", "foreground", 2, "unbound-model"),
            ],
            foreground_streak=0,
            trusted_target_keys={"qwen-27b", "gemma-12b"},
        )


@pytest.mark.parametrize(
    "trusted_targets",
    [(), "qwen-27b", ("qwen-27b", "qwen-27b"), ("qwen-27b", " ")],
)
def test_invalid_trusted_target_sets_fail_closed(trusted_targets):
    with pytest.raises(QueuePolicyError):
        select_next_ticket(
            [], foreground_streak=0, trusted_target_keys=trusted_targets
        )


def test_target_allowlist_forms_are_mutually_exclusive():
    with pytest.raises(QueuePolicyError, match="exactly one"):
        select_next_ticket(
            [],
            foreground_streak=0,
            expected_target_key=TARGET,
            trusted_target_keys={TARGET},
        )


@pytest.mark.parametrize(
    "tickets",
    [
        [ticket("same", "foreground", 1), ticket("same", "background", 2)],
        [ticket("f-1", "foreground", 1), ticket("b-1", "background", 1)],
        [ticket("f-1", "unknown", 1)],
        [ticket("f-1", "foreground", True)],
        [ticket("f-1", "foreground", -1)],
        ["not-a-ticket"],
    ],
)
def test_invalid_ticket_snapshots_fail_closed(tickets):
    with pytest.raises(QueuePolicyError):
        select_next_ticket(
            tickets, foreground_streak=0, expected_target_key=TARGET
        )


@pytest.mark.parametrize("streak", [True, -1, 1.5, "1"])
def test_invalid_fairness_state_fails_closed(streak):
    with pytest.raises(QueuePolicyError, match="foreground streak"):
        select_next_ticket([], foreground_streak=streak, expected_target_key=TARGET)


@pytest.mark.parametrize("legacy", [1, "true", None])
def test_legacy_marker_requires_explicit_boolean(legacy):
    with pytest.raises(QueuePolicyError, match="legacy foreground state"):
        select_next_ticket(
            [],
            foreground_streak=0,
            expected_target_key=TARGET,
            legacy_foreground_pending=legacy,
        )
