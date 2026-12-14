"""Synthetic checks for ta/discussions/lateness.py.

Participation records, assignments and discussions are ``SimpleNamespace``
stand-ins with made-up dates, so no Canvas or student data is involved.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from coursewright.ta.discussions.lateness import (
    find_discussion_deadline,
    is_late_submission,
)

DEADLINE_IN_UTC = datetime(2030, 3, 15, 23, 59, tzinfo=UTC)
ONE_HOUR = timedelta(hours=1)


def make_participation(first_post_date=None, last_post_date=None):
    """Build a minimal participation stand-in."""
    return SimpleNamespace(first_post_date=first_post_date, last_post_date=last_post_date)


def assignment_due_at(text):
    """Build the assignment dictionary shape the CLI passes in."""
    return {"due_at": text}


def test_assignment_due_date_with_z_suffix_is_parsed_as_utc():
    deadline = find_discussion_deadline(assignment_due_at("2030-03-15T23:59:00Z"), None)
    assert deadline == DEADLINE_IN_UTC


def test_discussion_lock_date_is_used_when_assignment_has_no_due_date():
    discussion = SimpleNamespace(lock_at=DEADLINE_IN_UTC)
    assert find_discussion_deadline(assignment_due_at(None), discussion) == DEADLINE_IN_UTC


def test_unparseable_due_date_falls_back_to_lock_date():
    discussion = SimpleNamespace(lock_at=DEADLINE_IN_UTC)
    assert find_discussion_deadline(assignment_due_at("not a date"), discussion) == (
        DEADLINE_IN_UTC
    )


def test_naive_lock_date_is_treated_as_utc():
    discussion = SimpleNamespace(lock_at=DEADLINE_IN_UTC.replace(tzinfo=None))
    assert find_discussion_deadline(None, discussion).tzinfo is UTC


def test_nothing_is_late_without_any_deadline():
    participation = make_participation(DEADLINE_IN_UTC + ONE_HOUR)
    assert is_late_submission(participation, None, SimpleNamespace(lock_at=None)) is False


def test_posts_before_the_deadline_are_on_time():
    participation = make_participation(DEADLINE_IN_UTC - ONE_HOUR, DEADLINE_IN_UTC)
    discussion = SimpleNamespace(lock_at=DEADLINE_IN_UTC)
    assert is_late_submission(participation, None, discussion) is False


def test_a_late_last_post_makes_the_submission_late():
    participation = make_participation(DEADLINE_IN_UTC - ONE_HOUR, DEADLINE_IN_UTC + ONE_HOUR)
    discussion = SimpleNamespace(lock_at=DEADLINE_IN_UTC)
    assert is_late_submission(participation, None, discussion) is True


def test_a_late_naive_first_post_makes_the_submission_late():
    late_naive_first_post = (DEADLINE_IN_UTC + ONE_HOUR).replace(tzinfo=None)
    participation = make_participation(late_naive_first_post, None)
    assert is_late_submission(participation, assignment_due_at("2030-03-15T23:59:00Z"), None)
