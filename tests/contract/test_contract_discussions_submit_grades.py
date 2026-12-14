"""Contract: ``coursewright ta discussions submit-grades`` writes safely.

Scenario: one graded discussion linked to a Canvas assignment.  Two
students are enrolled; one posted a long initial post, the other posted
nothing.  The analyzer scores both, and an executed run writes both grades
(a zero is still a grade), each of which needs a backup first.

LLM feedback is off by default in a fresh config, so the run is offline
and every comment comes from the built-in templates.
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

DISCUSSION_TOPIC_ID = 1101
DISCUSSION_ASSIGNMENT_ID = 1102
POSTING_STUDENT_ID = 9401
SILENT_STUDENT_ID = 9402
ENROLLED_STUDENT_IDS = (POSTING_STUDENT_ID, SILENT_STUDENT_ID)

# Long enough to pass any minimum-word rule, and obviously synthetic.
SYNTHETIC_POST_TEXT = " ".join(["synthetic"] * 150)

SUBMIT_GRADES_ARGUMENTS = [
    "ta",
    "discussions",
    "submit-grades",
    str(DISCUSSION_TOPIC_ID),
    "--course",
    str(SYNTHETIC_COURSE_ID),
]


def arrange_graded_discussion(fake_canvas: FakeCanvasServer) -> None:
    """Build the course described in the module docstring."""
    seed_course(fake_canvas, SYNTHETIC_COURSE_ID)
    seed_assignment(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        DISCUSSION_ASSIGNMENT_ID,
        "Unit 01 Discussion",
        points_possible=10.0,
        discussion_topic={"id": DISCUSSION_TOPIC_ID},
    )
    for student_number, student_id in enumerate(ENROLLED_STUDENT_IDS, start=1):
        seed_active_student(
            fake_canvas, SYNTHETIC_COURSE_ID, student_id, f"Student {student_number}"
        )
        seed_submission(fake_canvas, SYNTHETIC_COURSE_ID, DISCUSSION_ASSIGNMENT_ID, student_id)

    topic_path = f"/courses/{SYNTHETIC_COURSE_ID}/discussion_topics/{DISCUSSION_TOPIC_ID}"
    fake_canvas.seed(
        topic_path,
        {
            "id": DISCUSSION_TOPIC_ID,
            "title": "Unit 01 Discussion",
            "message": "<p>Introduce yourself.</p>",
            "posted_at": "2020-01-06T12:00:00Z",
            "assignment_id": DISCUSSION_ASSIGNMENT_ID,
            "discussion_subentry_count": 1,
        },
    )
    # Canvas's "full view" of a discussion: who took part, and the posts.
    fake_canvas.seed(
        f"{topic_path}/view",
        {
            "participants": [
                {"id": POSTING_STUDENT_ID, "display_name": "Student 1"},
            ],
            "view": [
                {
                    "id": 1,
                    "user_id": POSTING_STUDENT_ID,
                    "message": f"<p>{SYNTHETIC_POST_TEXT}</p>",
                    "created_at": "2020-01-07T12:00:00Z",
                    "replies": [],
                }
            ],
        },
    )


def submission_path(user_id: int) -> str:
    """The REST path of one student's discussion-assignment submission."""
    return (
        f"/courses/{SYNTHETIC_COURSE_ID}/assignments/{DISCUSSION_ASSIGNMENT_ID}"
        f"/submissions/{user_id}"
    )


def test_submit_grades_dry_run_makes_no_writes(fake_canvas, run_coursewright) -> None:
    arrange_graded_discussion(fake_canvas)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(SUBMIT_GRADES_ARGUMENTS)

    assert result.exit_code == 0, result.output
    assert "DRY RUN" in result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_submit_grades_execute_backs_up_before_each_grade(fake_canvas, run_coursewright) -> None:
    arrange_graded_discussion(fake_canvas)

    result = run_coursewright([*SUBMIT_GRADES_ARGUMENTS, "--execute", "--confirm"])

    assert result.exit_code == 0, result.output
    assert_every_write_was_backed_up_first(
        fake_canvas, minimum_write_count=len(ENROLLED_STUDENT_IDS)
    )
    posting_score = fake_canvas.stored(submission_path(POSTING_STUDENT_ID))["score"]
    silent_score = fake_canvas.stored(submission_path(SILENT_STUDENT_ID))["score"]
    assert posting_score > silent_score


def test_submit_grades_declined_prompt_makes_no_writes(fake_canvas, run_coursewright) -> None:
    arrange_graded_discussion(fake_canvas)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright([*SUBMIT_GRADES_ARGUMENTS, "--execute"], typed_input="n\n")

    assert result.exit_code == 0, result.output
    assert "cancelled" in result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_submit_grades_refused_write_is_reported(fake_canvas, run_coursewright) -> None:
    arrange_graded_discussion(fake_canvas)
    fake_canvas.refuse_writes = True

    result = run_coursewright([*SUBMIT_GRADES_ARGUMENTS, "--execute", "--confirm"])

    # submit-grades counts each refused grade and carries on with the rest,
    # so the promise is that the failures are shown, never swallowed, and
    # that the exit code tells a wrapping script the run was incomplete.
    assert f"Failed to submit {len(ENROLLED_STUDENT_IDS)} grades" in result.output
    assert "Grade submission complete!" not in result.output
    assert result.exit_code == 1, "a refused Canvas write must fail the command"


def test_submit_grades_partly_refused_run_still_fails(fake_canvas, run_coursewright) -> None:
    arrange_graded_discussion(fake_canvas)
    fake_canvas.refuse_writes = True
    fake_canvas.writes_to_accept_before_refusing = 1

    result = run_coursewright([*SUBMIT_GRADES_ARGUMENTS, "--execute", "--confirm"])

    # One grade landed and one was refused.  A mostly successful run is
    # still an incomplete one, so it must not exit 0.
    refused_grade_count = len(ENROLLED_STUDENT_IDS) - 1
    assert "Successfully submitted 1 grades" in result.output
    assert f"Failed to submit {refused_grade_count} grades" in result.output
    assert result.exit_code == 1
