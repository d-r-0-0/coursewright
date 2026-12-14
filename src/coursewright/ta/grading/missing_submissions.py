"""Find the students who have not turned in each assignment.

This is the library half of the TUI's bulk-comment workflow: before the
instructor sends a "you have missing work" comment, the screen needs to
know, per assignment, how many students there are and which of them
have neither submitted nor been graded.  That rule lives here so it can
be tested without a terminal and reused by a CLI command or a skill
(AGENTS.md 3.7).  The screen only shows the result.

Library code is silent (AGENTS.md 3.8): nothing here prints.  A failed
submission fetch for one assignment is logged and that assignment is
skipped, so one bad assignment does not hide the rest; this is exactly
what the screen did before the logic moved here (AGENTS.md 3.5).

The summaries are plain dictionaries rather than Pydantic models because
the screen and its tests already consume that shape.  Converting them to
typed results is a follow-up, as ``docs/HOUSE_STYLE.md`` section 1
describes for ported dict-returning code.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any

logger = logging.getLogger(__name__)


def submission_is_missing(submission: Any) -> bool:
    """Return True when a student has neither submitted nor been graded.

    A grade with no submission (for example, work graded on paper or in
    another system) does *not* count as missing.
    """
    student_has_submitted = submission.submitted_at is not None
    student_has_a_grade = submission.grade is not None
    return not student_has_submitted and not student_has_a_grade


def summarize_missing_submissions_by_assignment(
    canvas_client: Any,
    course_id: int,
    assignments: Iterable[Any],
) -> list[dict]:
    """Fetch each assignment's submissions and list the students missing it.

    Returns one summary dictionary per assignment whose submissions could
    be read, with these keys:

    ``assignment_id``, ``assignment_name``, ``points_possible``
        Copied from the assignment.
    ``total_submissions``
        How many real students Canvas lists for the assignment.
    ``missing_count`` and ``missing_students``
        The students with no submission and no grade, each as a
        ``{"user_id": ..., "name": ...}`` dictionary.
    """
    summaries: list[dict] = []

    for assignment in assignments:
        try:
            submissions = canvas_client.get_assignment_submissions(course_id, assignment.id)
        except Exception:
            # One unreadable assignment should not stop the others, so the
            # failure is logged (never printed: library code is silent) and
            # the assignment is left out of the summaries.
            logger.warning("Could not fetch submissions for %s", assignment.name)
            continue

        missing_students: list[dict] = []
        real_student_count = 0

        for submission in submissions:
            # Canvas lists a "Test Student" placeholder with no user id;
            # it is not a real student, so it is not counted at all.
            if not submission.user_id:
                continue
            real_student_count += 1

            if submission_is_missing(submission):
                missing_students.append(
                    {"user_id": submission.user_id, "name": submission.student_name}
                )

        summaries.append(
            {
                "assignment_id": assignment.id,
                "assignment_name": assignment.name,
                "points_possible": assignment.points_possible,
                "total_submissions": real_student_count,
                "missing_count": len(missing_students),
                "missing_students": missing_students,
            }
        )

    return summaries
