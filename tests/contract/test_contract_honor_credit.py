"""Contract: ``coursewright ta honor-credit`` writes safely.

Scenario: one honor-system quiz.  Two students turned it in and have no
score yet; a third never submitted.  Honor credit should give the two
submitters full marks, and only when ``--execute`` is passed.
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

HONOR_QUIZ_ID = 501
HONOR_QUIZ_POINTS = 20.0
SUBMITTED_STUDENT_IDS = (9001, 9002)
NON_SUBMITTING_STUDENT_ID = 9003

HONOR_CREDIT_ARGUMENTS = [
    "ta",
    "honor-credit",
    "--course",
    str(SYNTHETIC_COURSE_ID),
    "--assignment",
    str(HONOR_QUIZ_ID),
]


def arrange_honor_system_quiz(fake_canvas: FakeCanvasServer) -> None:
    """Build the course described in the module docstring."""
    seed_course(fake_canvas, SYNTHETIC_COURSE_ID)
    seed_assignment(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        HONOR_QUIZ_ID,
        "Unit 01 Honor Quiz",
        points_possible=HONOR_QUIZ_POINTS,
    )
    for student_number, student_id in enumerate(SUBMITTED_STUDENT_IDS, start=1):
        seed_active_student(
            fake_canvas, SYNTHETIC_COURSE_ID, student_id, f"Student {student_number}"
        )
        seed_submission(
            fake_canvas, SYNTHETIC_COURSE_ID, HONOR_QUIZ_ID, student_id, workflow_state="submitted"
        )
    seed_active_student(fake_canvas, SYNTHETIC_COURSE_ID, NON_SUBMITTING_STUDENT_ID, "Student 3")
    seed_submission(fake_canvas, SYNTHETIC_COURSE_ID, HONOR_QUIZ_ID, NON_SUBMITTING_STUDENT_ID)


def test_honor_credit_dry_run_makes_no_writes(fake_canvas, run_coursewright) -> None:
    arrange_honor_system_quiz(fake_canvas)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(HONOR_CREDIT_ARGUMENTS)

    assert result.exit_code == 0, result.output
    assert "DRY RUN" in result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_honor_credit_execute_backs_up_before_each_grade(fake_canvas, run_coursewright) -> None:
    arrange_honor_system_quiz(fake_canvas)

    result = run_coursewright([*HONOR_CREDIT_ARGUMENTS, "--execute"])

    assert result.exit_code == 0, result.output
    assert_every_write_was_backed_up_first(
        fake_canvas, minimum_write_count=len(SUBMITTED_STUDENT_IDS)
    )
    # The contract is about safety, but a safe write must still land:
    # each submitter now holds full marks, the non-submitter is untouched.
    for student_id in SUBMITTED_STUDENT_IDS:
        graded = fake_canvas.stored(
            f"/courses/{SYNTHETIC_COURSE_ID}/assignments/{HONOR_QUIZ_ID}/submissions/{student_id}"
        )
        assert graded["score"] == HONOR_QUIZ_POINTS
    untouched = fake_canvas.stored(
        f"/courses/{SYNTHETIC_COURSE_ID}/assignments/{HONOR_QUIZ_ID}"
        f"/submissions/{NON_SUBMITTING_STUDENT_ID}"
    )
    assert untouched["score"] is None


def test_honor_credit_refused_write_is_not_silent(fake_canvas, run_coursewright) -> None:
    arrange_honor_system_quiz(fake_canvas)
    fake_canvas.refuse_writes = True

    result = run_coursewright([*HONOR_CREDIT_ARGUMENTS, "--execute"])

    assert result.exit_code != 0, "a refused Canvas write must fail the command"
