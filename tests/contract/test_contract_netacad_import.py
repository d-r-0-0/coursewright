"""Contract: ``coursewright ta netacad-import`` writes safely.

Scenario: a NetAcad export with one student and one exam column.  The
mapping caches (NetAcad column to Canvas assignment, NetAcad student to
Canvas user) are already approved in the workspace, which is the weekly
"fast path": no LLM is needed, so the test runs fully offline.

With ``--execute`` the command still asks "Submit to Canvas?", so the
executed tests type ``y`` at that prompt.
"""

from __future__ import annotations

from pathlib import Path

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

from coursewright.ta.gradeliner.models import (
    AssignmentMapCache,
    AssignmentMapping,
    StudentMapCache,
    StudentMapping,
)

EXAM_ASSIGNMENT_ID = 901
EXAM_CANVAS_POINTS = 50.0
NETACAD_EXAM_COLUMN = "Module Group Exam"
STUDENT_USER_ID = 9201
STUDENT_NETACAD_NAME = "Student One"
STUDENT_EMAIL = "student.one@example.invalid"
NETACAD_RAW_PERCENT = 80

# The course code that seed_course stores; the mapping caches live in a
# workspace folder named after it.
SYNTHETIC_COURSE_CODE = "SYN-101"


def arrange_cached_netacad_import(fake_canvas: FakeCanvasServer, workspace: Path) -> Path:
    """Build the course, the approved mapping caches and the export file.

    Returns:
        The path of the synthetic NetAcad export.
    """
    seed_course(fake_canvas, SYNTHETIC_COURSE_ID)
    seed_assignment(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        EXAM_ASSIGNMENT_ID,
        "Unit 01 Exam",
        points_possible=EXAM_CANVAS_POINTS,
    )
    seed_active_student(
        fake_canvas, SYNTHETIC_COURSE_ID, STUDENT_USER_ID, STUDENT_NETACAD_NAME, STUDENT_EMAIL
    )
    seed_submission(fake_canvas, SYNTHETIC_COURSE_ID, EXAM_ASSIGNMENT_ID, STUDENT_USER_ID)

    cache_folder = workspace / "exports" / SYNTHETIC_COURSE_CODE
    cache_folder.mkdir(parents=True)
    assignment_cache = AssignmentMapCache(
        course_id=SYNTHETIC_COURSE_ID,
        canvas_course_name="Synthetic Course 101",
        mappings=[
            AssignmentMapping(
                netacad_column=NETACAD_EXAM_COLUMN,
                canvas_assignment_name="Unit 01 Exam",
                canvas_assignment_id=EXAM_ASSIGNMENT_ID,
                canvas_points_possible=EXAM_CANVAS_POINTS,
                netacad_points_possible=100.0,
                confidence="high",
            )
        ],
    )
    student_cache = StudentMapCache(
        course_id=SYNTHETIC_COURSE_ID,
        students=[
            StudentMapping(
                netacad_name=STUDENT_NETACAD_NAME,
                netacad_email=STUDENT_EMAIL,
                canvas_user_id=STUDENT_USER_ID,
                canvas_name=STUDENT_NETACAD_NAME,
                canvas_login_id=STUDENT_EMAIL,
                match_method="email_exact",
                confidence="high",
            )
        ],
    )
    (cache_folder / "gradeliner_assignment_map.json").write_text(
        assignment_cache.model_dump_json(), encoding="utf-8"
    )
    (cache_folder / "gradeliner_student_map.json").write_text(
        student_cache.model_dump_json(), encoding="utf-8"
    )

    netacad_export = workspace / "synthetic-netacad-export.csv"
    netacad_export.write_text(
        f"NAME,EMAIL,{NETACAD_EXAM_COLUMN}\n"
        f"{STUDENT_NETACAD_NAME},{STUDENT_EMAIL},{NETACAD_RAW_PERCENT}\n",
        encoding="utf-8",
    )
    return netacad_export


def netacad_import_arguments(netacad_export: Path) -> list[str]:
    """The command line an instructor would type."""
    return [
        "ta",
        "netacad-import",
        "--netacad",
        str(netacad_export),
        "--course",
        str(SYNTHETIC_COURSE_ID),
    ]


def exam_submission_path() -> str:
    """The REST path of the student's exam submission."""
    return (
        f"/courses/{SYNTHETIC_COURSE_ID}/assignments/{EXAM_ASSIGNMENT_ID}"
        f"/submissions/{STUDENT_USER_ID}"
    )


def test_netacad_import_dry_run_makes_no_writes(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    netacad_export = arrange_cached_netacad_import(fake_canvas, contract_workspace)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(netacad_import_arguments(netacad_export))

    assert result.exit_code == 0, result.output
    assert "DRY RUN" in result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_netacad_import_execute_backs_up_before_each_grade(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    netacad_export = arrange_cached_netacad_import(fake_canvas, contract_workspace)

    result = run_coursewright(
        [*netacad_import_arguments(netacad_export), "--execute"], typed_input="y\n"
    )

    assert result.exit_code == 0, result.output
    assert_every_write_was_backed_up_first(fake_canvas, minimum_write_count=1)
    # 80% on a 50-point Canvas exam scales to 40 points.
    assert fake_canvas.stored(exam_submission_path())["score"] == 40.0


def test_netacad_import_declined_prompt_makes_no_writes(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    netacad_export = arrange_cached_netacad_import(fake_canvas, contract_workspace)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(
        [*netacad_import_arguments(netacad_export), "--execute"], typed_input="n\n"
    )

    assert result.exit_code == 0, result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_netacad_import_refused_write_is_not_silent(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    netacad_export = arrange_cached_netacad_import(fake_canvas, contract_workspace)
    fake_canvas.refuse_writes = True

    result = run_coursewright(
        [*netacad_import_arguments(netacad_export), "--execute"], typed_input="y\n"
    )

    assert result.exit_code == 1, "a refused Canvas write must fail the command"
    # A clean exit, not a crash: ``typer.Exit`` surfaces as ``SystemExit``,
    # whereas an escaped ``WriteFailedError`` would be the exception here.
    assert isinstance(result.exception, SystemExit), result.exception
    assert "Canvas refused a grade" in result.output
    assert "0 of 1 grade(s) were written" in " ".join(result.output.split())
