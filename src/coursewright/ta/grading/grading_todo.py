"""Work out which past-due assignments in a course still need grading.

This is the library half of the course list's "Grading To-Do" panel.
The Textual screen fetches assignments and submissions from Canvas and
paints the panel; everything in between (which assignments count, what
"still needs a grade" means, and the order rows appear in) lives here,
so it can be tested without a terminal and reused by a CLI command or a
skill later (AGENTS.md 3.7, three faces per capability).

The pipeline has three small steps, one function each:

1. ``select_past_due_published_assignments`` keeps assignments whose due
   date has passed and that students can actually see.
2. ``count_ungraded_submissions_by_assignment`` counts, per assignment,
   the submissions that have neither a score nor a grade and are not
   excused.
3. ``build_grading_todo_entries`` joins the two, drops assignments with
   nothing left to grade, and sorts the rows for display.

Library code is silent (AGENTS.md 3.8): these functions return data and
never print, prompt or talk to Canvas themselves.

The functions read assignments and submissions with ``getattr`` rather
than requiring the typed Canvas models, because the screen's tests (and
older call sites) pass lightweight stand-ins.  That mirrors exactly what
the screen did before this logic moved here (AGENTS.md 3.5).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

# The name shown when Canvas returns an assignment with no name at all.
UNNAMED_ASSIGNMENT_LABEL = "Unnamed Assignment"


@dataclass
class GradingTodoEntry:
    """One past-due assignment row for the course-list grading to-do panel."""

    assignment_name: str
    due_at: datetime
    ungraded_count: int


@dataclass(frozen=True)
class PastDueAssignment:
    """An assignment paired with its due date, normalised to UTC.

    Canvas sometimes hands back naive datetimes.  Comparing a naive date
    with an aware "now" raises ``TypeError``, so the due date is made
    timezone-aware once, here, and every later step uses this copy.
    """

    assignment: object
    due_at_in_utc: datetime


def _ensure_timezone_aware(due_at: datetime) -> datetime:
    """Treat a naive due date as UTC; leave an aware one untouched."""
    if due_at.tzinfo is None:
        return due_at.replace(tzinfo=UTC)
    return due_at


def select_past_due_published_assignments(
    assignments: Iterable[object],
    current_time_in_utc: datetime,
) -> list[PastDueAssignment]:
    """Keep the assignments that are published and already past due.

    An assignment is skipped when it has no due date (it can never be
    "late"), when its due date is still in the future, or when it is
    unpublished (students cannot see it, so nothing can be owed yet).
    A missing ``published`` attribute counts as published, matching the
    screen's original behaviour.
    """
    past_due_assignments: list[PastDueAssignment] = []

    for assignment in assignments:
        raw_due_at = getattr(assignment, "due_at", None)
        if raw_due_at is None:
            continue

        due_at_in_utc = _ensure_timezone_aware(raw_due_at)
        assignment_is_still_open = due_at_in_utc >= current_time_in_utc
        if assignment_is_still_open:
            continue

        assignment_is_published = getattr(assignment, "published", True)
        if not assignment_is_published:
            continue

        past_due_assignments.append(
            PastDueAssignment(assignment=assignment, due_at_in_utc=due_at_in_utc)
        )

    return past_due_assignments


def submission_still_needs_a_grade(submission: object) -> bool:
    """Return True when Canvas holds no score, no grade and no excusal.

    Submission status (``workflow_state``) is deliberately ignored, so
    work graded in an external system still shows up even when students
    never submit anything inside Canvas.
    """
    submission_is_excused = bool(getattr(submission, "excused", False))
    submission_has_score = getattr(submission, "score", None) is not None
    grade_text = str(getattr(submission, "grade", None) or "").strip()
    submission_has_grade = bool(grade_text)
    return not (submission_is_excused or submission_has_score or submission_has_grade)


def count_ungraded_submissions_by_assignment(
    submissions: Iterable[object],
) -> dict[int, int]:
    """Count, per assignment id, the submissions that still need a grade."""
    ungraded_count_by_assignment_id: dict[int, int] = {}

    for submission in submissions:
        if not submission_still_needs_a_grade(submission):
            continue
        assignment_id = getattr(submission, "assignment_id", None)
        ungraded_count_by_assignment_id[assignment_id] = (
            ungraded_count_by_assignment_id.get(assignment_id, 0) + 1
        )

    return ungraded_count_by_assignment_id


def build_grading_todo_entries(
    past_due_assignments: Iterable[PastDueAssignment],
    ungraded_count_by_assignment_id: dict[int, int],
) -> list[GradingTodoEntry]:
    """Join assignments with their ungraded counts and sort for display.

    Assignments with nothing left to grade are left out.  Rows are
    ordered most recent due date first, then by assignment name
    (case-insensitive), so a unit's items stay grouped predictably.
    """
    grading_todo_entries: list[GradingTodoEntry] = []

    for past_due_assignment in past_due_assignments:
        assignment = past_due_assignment.assignment
        assignment_id = getattr(assignment, "id", None)
        ungraded_count = ungraded_count_by_assignment_id.get(assignment_id, 0)
        if ungraded_count == 0:
            continue

        grading_todo_entries.append(
            GradingTodoEntry(
                assignment_name=getattr(assignment, "name", UNNAMED_ASSIGNMENT_LABEL),
                due_at=past_due_assignment.due_at_in_utc,
                ungraded_count=ungraded_count,
            )
        )

    # Two stable sorts give a two-key order: Python's sort keeps equal
    # items in their existing order, so sorting by the secondary key
    # (name ascending) first and the primary key (due date descending)
    # second leaves same-day assignments in name order.
    grading_todo_entries.sort(key=lambda entry: entry.assignment_name.casefold())
    grading_todo_entries.sort(key=lambda entry: entry.due_at, reverse=True)
    return grading_todo_entries
