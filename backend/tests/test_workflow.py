"""Скінченний автомат сповіщення: допустимі та недопустимі переходи."""
import pytest

from app.models.enums import AlertStatus, DecisionType
from app.services.workflow import (
    STATUS_FOR_DECISION,
    TRANSITIONS,
    InvalidTransition,
    can_transition,
    ensure_transition,
    is_terminal,
)


def test_every_status_is_described():
    assert set(TRANSITIONS) == set(AlertStatus)


def test_main_path_matches_the_diagram():
    path = ["new", "scored", "needs_review", "confirmed", "resolved"]
    for current, target in zip(path, path[1:]):
        assert can_transition(current, target)


def test_false_positive_branch_and_auto_branch():
    assert can_transition("needs_review", "false_positive")
    assert can_transition("false_positive", "resolved")
    assert can_transition("scored", "auto_logged")


def test_decision_is_possible_only_from_needs_review():
    for status in AlertStatus:
        expected = status == AlertStatus.NEEDS_REVIEW
        for decision in DecisionType:
            assert can_transition(status, STATUS_FOR_DECISION[decision]) is expected


def test_decision_cannot_be_changed_after_it_is_made():
    assert not can_transition("confirmed", "false_positive")
    assert not can_transition("false_positive", "confirmed")


def test_cannot_skip_review():
    assert not can_transition("needs_review", "resolved")
    assert not can_transition("scored", "resolved")
    assert not can_transition("new", "needs_review")


def test_terminal_states():
    assert is_terminal("resolved") and is_terminal("auto_logged")
    assert not is_terminal("needs_review")


def test_ensure_transition_raises_with_readable_message():
    ensure_transition("needs_review", "confirmed")  # не кидає виняток
    with pytest.raises(InvalidTransition, match="«confirmed»"):
        ensure_transition("confirmed", "needs_review")


def test_unknown_status_is_not_a_valid_transition():
    assert not can_transition("archived", "resolved")
    assert not can_transition("needs_review", "archived")
    with pytest.raises(InvalidTransition):
        ensure_transition("archived", "resolved")


def test_each_decision_maps_to_its_own_status():
    assert STATUS_FOR_DECISION[DecisionType.CONFIRMED] == AlertStatus.CONFIRMED
    assert STATUS_FOR_DECISION[DecisionType.FALSE_POSITIVE] == AlertStatus.FALSE_POSITIVE
