"""Builders that fill a fake Canvas with a small, entirely invented course.

Each helper stores one kind of Canvas object at the path the real Canvas
REST API serves it from, with only the fields the write paths read.  The
names are deliberately generic ("Student One", "Unit 01 Quiz") so nothing
here could be mistaken for a real roster or a real course (AGENTS.md 3.13).
"""

from __future__ import annotations

from typing import Any

from fake_canvas_server import FakeCanvasServer

# The id of the one synthetic course every scenario uses.
SYNTHETIC_COURSE_ID = 4242

# A due date safely in the past, so "past due" filters always select it.
LONG_PAST_DUE_DATE = "2020-01-15T23:59:00Z"


def seed_course(fake_canvas: FakeCanvasServer, course_id: int) -> None:
    """Store the course record itself (name and course code)."""
    fake_canvas.seed(
        f"/courses/{course_id}",
        {
            "id": course_id,
            "name": "Synthetic Course 101",
            "course_code": "SYN-101",
            "workflow_state": "available",
        },
    )


def seed_active_student(
    fake_canvas: FakeCanvasServer,
    course_id: int,
    user_id: int,
    name: str,
    email: str | None = None,
) -> None:
    """Store one student with an *active* enrollment, as rosters filter on it."""
    fake_canvas.seed(
        f"/courses/{course_id}/users/{user_id}",
        {
            "id": user_id,
            "name": name,
            "sortable_name": name,
            "login_id": email or f"user{user_id}@example.invalid",
            "email": email or f"user{user_id}@example.invalid",
            "enrollments": [
                {"type": "StudentEnrollment", "enrollment_state": "active", "user_id": user_id}
            ],
        },
    )
    fake_canvas.seed(
        f"/courses/{course_id}/enrollments/{user_id}",
        {
            "id": user_id,
            "user_id": user_id,
            "type": "StudentEnrollment",
            "enrollment_state": "active",
            "user": {"id": user_id, "name": name},
        },
    )


def seed_assignment(
    fake_canvas: FakeCanvasServer,
    course_id: int,
    assignment_id: int,
    name: str,
    *,
    points_possible: float = 10.0,
    due_at: str | None = LONG_PAST_DUE_DATE,
    published: bool = True,
    **extra_fields: Any,
) -> None:
    """Store one assignment."""
    fake_canvas.seed(
        f"/courses/{course_id}/assignments/{assignment_id}",
        {
            "id": assignment_id,
            "course_id": course_id,
            "name": name,
            "points_possible": points_possible,
            "due_at": due_at,
            "published": published,
            **extra_fields,
        },
    )


def seed_submission(
    fake_canvas: FakeCanvasServer,
    course_id: int,
    assignment_id: int,
    user_id: int,
    *,
    workflow_state: str = "unsubmitted",
    score: float | None = None,
) -> None:
    """Store one student's submission for one assignment.

    ``workflow_state`` is Canvas's own word for where the work stands:
    ``"unsubmitted"``, ``"submitted"`` (turned in, not graded) or
    ``"graded"``.
    """
    is_turned_in = workflow_state in ("submitted", "graded", "pending_review")
    fake_canvas.seed(
        f"/courses/{course_id}/assignments/{assignment_id}/submissions/{user_id}",
        {
            "id": assignment_id * 1000 + user_id,
            "assignment_id": assignment_id,
            "user_id": user_id,
            "workflow_state": workflow_state,
            "score": score,
            "excused": False,
            "submitted_at": "2020-01-14T12:00:00Z" if is_turned_in else None,
        },
    )


def seed_module(
    fake_canvas: FakeCanvasServer,
    course_id: int,
    module_id: int,
    name: str,
    *,
    position: int,
    published: bool = False,
) -> None:
    """Store one module (the items go in with :func:`seed_module_item`)."""
    fake_canvas.seed(
        f"/courses/{course_id}/modules/{module_id}",
        {
            "id": module_id,
            "name": name,
            "position": position,
            "published": published,
            "unlock_at": None,
        },
    )


def seed_module_item(
    fake_canvas: FakeCanvasServer,
    course_id: int,
    module_id: int,
    item_id: int,
    title: str,
    *,
    item_type: str,
    content_id: int | None = None,
    published: bool = False,
) -> None:
    """Store one module item; ``content_id`` points at what it wraps."""
    fake_canvas.seed(
        f"/courses/{course_id}/modules/{module_id}/items/{item_id}",
        {
            "id": item_id,
            "module_id": module_id,
            "title": title,
            "type": item_type,
            "content_id": content_id,
            "published": published,
        },
    )
