"""Synthetic checks for the grading to-do library (ta/grading/grading_todo.py).

Every assignment and submission here is a ``SimpleNamespace`` stand-in
with made-up names, so no Canvas data is involved.  A fixed "now" keeps
the past-due checks deterministic.
"""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from coursewright.ta.grading.grading_todo import (
    UNNAMED_ASSIGNMENT_LABEL,
    PastDueAssignment,
    build_grading_todo_entries,
    count_ungraded_submissions_by_assignment,
    select_past_due_published_assignments,
    submission_still_needs_a_grade,
)

FIXED_CURRENT_TIME_IN_UTC = datetime(2030, 3, 15, 12, 0, tzinfo=UTC)
ONE_DAY = timedelta(days=1)


def make_assignment(assignment_id, name, due_at, published=True):
    """Build a minimal assignment stand-in."""
    return SimpleNamespace(id=assignment_id, name=name, due_at=due_at, published=published)


def make_submission(assignment_id, score=None, grade=None, excused=False):
    """Build a minimal submission stand-in."""
    return SimpleNamespace(assignment_id=assignment_id, score=score, grade=grade, excused=excused)


# ---------------------------------------------------------------------------
# select_past_due_published_assignments
# ---------------------------------------------------------------------------


def test_keeps_only_published_assignments_whose_due_date_has_passed():
    past_due = make_assignment(1, "Past due", FIXED_CURRENT_TIME_IN_UTC - ONE_DAY)
    still_open = make_assignment(2, "Still open", FIXED_CURRENT_TIME_IN_UTC + ONE_DAY)
    undated = make_assignment(3, "No due date", None)
    hidden = make_assignment(4, "Unpublished", FIXED_CURRENT_TIME_IN_UTC - ONE_DAY, False)

    selected = select_past_due_published_assignments(
        [past_due, still_open, undated, hidden], FIXED_CURRENT_TIME_IN_UTC
    )

    assert [entry.assignment for entry in selected] == [past_due]


def test_due_exactly_now_is_not_yet_past_due():
    due_now = make_assignment(1, "Due now", FIXED_CURRENT_TIME_IN_UTC)
    assert select_past_due_published_assignments([due_now], FIXED_CURRENT_TIME_IN_UTC) == []


def test_naive_due_date_is_treated_as_utc():
    naive_due_at = (FIXED_CURRENT_TIME_IN_UTC - ONE_DAY).replace(tzinfo=None)
    naive_assignment = make_assignment(1, "Naive", naive_due_at)

    [selected] = select_past_due_published_assignments(
        [naive_assignment], FIXED_CURRENT_TIME_IN_UTC
    )

    assert selected.due_at_in_utc.tzinfo is UTC


def test_missing_published_attribute_counts_as_published():
    no_flag = SimpleNamespace(id=1, name="No flag", due_at=FIXED_CURRENT_TIME_IN_UTC - ONE_DAY)
    assert len(select_past_due_published_assignments([no_flag], FIXED_CURRENT_TIME_IN_UTC)) == 1


# ---------------------------------------------------------------------------
# submission_still_needs_a_grade / count_ungraded_submissions_by_assignment
# ---------------------------------------------------------------------------


def test_submission_with_no_score_grade_or_excusal_needs_a_grade():
    assert submission_still_needs_a_grade(make_submission(1)) is True


def test_score_grade_or_excusal_each_mean_no_grade_is_needed():
    assert submission_still_needs_a_grade(make_submission(1, score=0)) is False
    assert submission_still_needs_a_grade(make_submission(1, grade="complete")) is False
    assert submission_still_needs_a_grade(make_submission(1, excused=True)) is False


def test_blank_grade_text_still_needs_a_grade():
    assert submission_still_needs_a_grade(make_submission(1, grade="   ")) is True


def test_counts_ungraded_submissions_per_assignment():
    submissions = [
        make_submission(10),
        make_submission(10),
        make_submission(10, score=5),
        make_submission(20),
        make_submission(30, excused=True),
    ]

    assert count_ungraded_submissions_by_assignment(submissions) == {10: 2, 20: 1}


# ---------------------------------------------------------------------------
# build_grading_todo_entries
# ---------------------------------------------------------------------------


def test_drops_fully_graded_assignments_and_sorts_newest_first_then_by_name():
    older_due_at = FIXED_CURRENT_TIME_IN_UTC - 10 * ONE_DAY
    newer_due_at = FIXED_CURRENT_TIME_IN_UTC - ONE_DAY
    past_due_assignments = [
        PastDueAssignment(make_assignment(1, "Older", older_due_at), older_due_at),
        PastDueAssignment(make_assignment(2, "beta", newer_due_at), newer_due_at),
        PastDueAssignment(make_assignment(3, "Alpha", newer_due_at), newer_due_at),
        PastDueAssignment(make_assignment(4, "All graded", newer_due_at), newer_due_at),
    ]

    entries = build_grading_todo_entries(past_due_assignments, {1: 3, 2: 1, 3: 2})

    assert [(entry.assignment_name, entry.ungraded_count) for entry in entries] == [
        ("Alpha", 2),
        ("beta", 1),
        ("Older", 3),
    ]


def test_unnamed_assignment_gets_a_placeholder_label():
    due_at = FIXED_CURRENT_TIME_IN_UTC - ONE_DAY
    nameless = SimpleNamespace(id=1, due_at=due_at)

    [entry] = build_grading_todo_entries([PastDueAssignment(nameless, due_at)], {1: 1})

    assert entry.assignment_name == UNNAMED_ASSIGNMENT_LABEL
