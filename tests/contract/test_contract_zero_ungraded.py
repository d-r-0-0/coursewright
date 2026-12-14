"""Contract: ``coursewright ta zero-ungraded`` writes safely.

Scenario: one assignment, long past due.  One student never submitted (the
command should zero them), one has a real score (it must not be touched).
"""

from __future__ import annotations

from fake_canvas_server import FakeCanvasServer
from synthetic_course import (
    SYNTHETIC_COURSE_ID,
    seed_active_student,
    seed_assignment,
    seed_course,
    seed_submission,
)
from write_contract import (
    assert_dry_run_changed_nothing,
    assert_every_write_was_backed_up_first,
    snapshot_fake_course,
)

PAST_DUE_ASSIGNMENT_ID = 601
MISSING_WORK_STUDENT_ID = 9101
ALREADY_GRADED_STUDENT_ID = 9102
ALREADY_GRADED_SCORE = 8.0

ZERO_UNGRADED_ARGUMENTS = ["ta", "zero-ungraded", "--course", str(SYNTHETIC_COURSE_ID)]


def arrange_past_due_assignment(fake_canvas: FakeCanvasServer) -> None:
    """Build the course described in the module docstring."""
    seed_course(fake_canvas, SYNTHETIC_COURSE_ID)
    seed_assignment(fake_canvas, SYNTHETIC_COURSE_ID, PAST_DUE_ASSIGNMENT_ID, "Unit 01 Lab")
    seed_active_student(fake_canvas, SYNTHETIC_COURSE_ID, MISSING_WORK_STUDENT_ID, "Student 1")
    seed_submission(
        fake_canvas, SYNTHETIC_COURSE_ID, PAST_DUE_ASSIGNMENT_ID, MISSING_WORK_STUDENT_ID
    )
    seed_active_student(fake_canvas, SYNTHETIC_COURSE_ID, ALREADY_GRADED_STUDENT_ID, "Student 2")
    seed_submission(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        PAST_DUE_ASSIGNMENT_ID,
        ALREADY_GRADED_STUDENT_ID,
        workflow_state="graded",
        score=ALREADY_GRADED_SCORE,
    )


def submission_path(user_id: int) -> str:
    """The REST path of one student's submission to the past-due assignment."""
    return (
        f"/courses/{SYNTHETIC_COURSE_ID}/assignments/{PAST_DUE_ASSIGNMENT_ID}/submissions/{user_id}"
    )


def test_zero_ungraded_dry_run_makes_no_writes(fake_canvas, run_coursewright) -> None:
    arrange_past_due_assignment(fake_canvas)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(ZERO_UNGRADED_ARGUMENTS)

    assert result.exit_code == 0, result.output
    assert "DRY RUN" in result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_zero_ungraded_execute_backs_up_before_each_zero(fake_canvas, run_coursewright) -> None:
    arrange_past_due_assignment(fake_canvas)

    result = run_coursewright([*ZERO_UNGRADED_ARGUMENTS, "--execute"])

    assert result.exit_code == 0, result.output
    assert_every_write_was_backed_up_first(fake_canvas, minimum_write_count=1)
    assert fake_canvas.stored(submission_path(MISSING_WORK_STUDENT_ID))["score"] == 0.0
    assert (
        fake_canvas.stored(submission_path(ALREADY_GRADED_STUDENT_ID))["score"]
        == ALREADY_GRADED_SCORE
    )


def test_zero_ungraded_refused_write_is_not_silent(fake_canvas, run_coursewright) -> None:
    arrange_past_due_assignment(fake_canvas)
    fake_canvas.refuse_writes = True

    result = run_coursewright([*ZERO_UNGRADED_ARGUMENTS, "--execute"])

    assert result.exit_code != 0, "a refused Canvas write must fail the command"
