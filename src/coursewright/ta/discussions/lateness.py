"""Decide whether a student's discussion posts arrived after the deadline.

This rule used to live in the ``ta discussions`` command-line module.  It
moved here because it is course logic, not presentation: the CLI's
``grade`` and ``process`` commands both call it, and a future TUI screen
or skill can call it too (AGENTS.md 3.7).  Behaviour is unchanged
(AGENTS.md 3.5).

Which deadline counts
---------------------
1. The graded assignment's ``due_at``, when the discussion has one.
   Canvas sends this as an ISO-8601 string, sometimes with a ``Z``
   suffix that older Pythons cannot parse, so ``Z`` is rewritten as
   ``+00:00`` first.  An unparseable value is ignored.
2. Otherwise the discussion's own ``lock_at`` date.
3. With neither, nothing can be late.

A student is late when *either* their first or their last post is after
that deadline.  Naive datetimes are treated as UTC throughout so that
comparisons never mix naive and aware values.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
from typing import Any


def _treat_naive_datetime_as_utc(moment: datetime) -> datetime:
    """Attach UTC to a naive datetime; leave an aware one unchanged."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment


def _parse_assignment_due_date(assignment: dict | None) -> datetime | None:
    """Read ``assignment["due_at"]`` as a datetime, or None if absent or bad."""
    if not assignment or "due_at" not in assignment or not assignment["due_at"]:
        return None

    due_date_text = assignment["due_at"]
    with contextlib.suppress(ValueError, AttributeError):
        return datetime.fromisoformat(due_date_text.replace("Z", "+00:00"))
    return None


def find_discussion_deadline(assignment: dict | None, discussion: Any) -> datetime | None:
    """Return the deadline that posts are judged against, in UTC, or None."""
    deadline = _parse_assignment_due_date(assignment)

    if deadline is None and discussion:
        deadline = getattr(discussion, "lock_at", None) or None

    if deadline is None:
        return None
    return _treat_naive_datetime_as_utc(deadline)


def is_late_submission(participation: Any, assignment: dict | None, discussion: Any) -> bool:
    """Return True when the student's first or last post came after the deadline."""
    deadline = find_discussion_deadline(assignment, discussion)
    if deadline is None:
        return False

    for post_date in (participation.first_post_date, participation.last_post_date):
        if post_date and _treat_naive_datetime_as_utc(post_date) > deadline:
            return True

    return False
