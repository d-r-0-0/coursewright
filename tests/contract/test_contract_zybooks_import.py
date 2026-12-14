"""Contract: ``coursewright ta zybooks-import`` writes safely.

Scenario: a zyBooks score report for chapter 2 (one reading section and six
lab sections) and one Canvas student who appears in it.  The course has two
assignments whose descriptions mention "Chapter 2", which is how the
importer maps the report onto Canvas without any saved mapping:

* ``U01A01: zyBook Participation & Challenge`` takes the reading scores;
* ``U01A02: zyLabs`` takes the best-five-labs score.

So an executed import writes two grades, each of which needs a backup
first.  ``--confirm-distinct-labs`` is the instructor's sign-off that the
six lab sections really are six different labs.
"""

from __future__ import annotations

import csv
import json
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

READING_ASSIGNMENT_ID = 1001
LAB_ASSIGNMENT_ID = 1002
STUDENT_USER_ID = 9301
STUDENT_EMAIL = "student.one@example.invalid"

# The chapter the report covers, and the six lab scores (best five count).
REPORT_CHAPTER = 2
LAB_SCORES = (100, 90, 80, 70, 60, 50)


def write_synthetic_zybooks_report(report_path: Path) -> Path:
    """Write a one-student zyBooks report in the export's real column layout.

    zyBooks names each column ``"<section> - <category> (<max points>)"``.
    Section 2.1 carries the participation and challenge scores; sections
    2.10 to 2.15 carry one lab each.  A cell for a category a section does
    not have reads ``N/A``.
    """
    reading_section = f"{REPORT_CHAPTER}.1"
    lab_sections = [f"{REPORT_CHAPTER}.{10 + index}" for index in range(len(LAB_SCORES))]
    score_columns: list[tuple[str, object]] = []
    for category in ("Participation", "Challenge", "Lab"):
        for section in [reading_section, *lab_sections]:
            if section == reading_section and category == "Participation":
                score_columns.append((f"{section} - {category} (10)", 80))
            elif section == reading_section and category == "Challenge":
                score_columns.append((f"{section} - {category} (5)", 60))
            elif section != reading_section and category == "Lab":
                lab_score = LAB_SCORES[lab_sections.index(section)]
                score_columns.append((f"{section} - {category} (10)", lab_score))
            else:
                score_columns.append((f"{section} - {category} (0)", "N/A"))

    lab_total_points = 10 * len(LAB_SCORES)
    header_row = [
        "Last name",
        "First name",
        "Primary email",
        "Class section",
        f"Total ({15 + lab_total_points})",
        "Participation total (10)",
        "Challenge total (5)",
        f"Lab total ({lab_total_points})",
        *(column_name for column_name, _ in score_columns),
    ]
    student_row = [
        "One",
        "Student",
        STUDENT_EMAIL,
        "",
        70,
        80,
        60,
        75,
        *(score for _, score in score_columns),
    ]
    with report_path.open("w", newline="", encoding="utf-8") as report_file:
        report_writer = csv.writer(report_file)
        report_writer.writerow(header_row)
        report_writer.writerow(student_row)
    return report_path


def arrange_chapter_two_import(fake_canvas: FakeCanvasServer, workspace: Path) -> Path:
    """Build the course and the report; return the report's path."""
    seed_course(fake_canvas, SYNTHETIC_COURSE_ID)
    seed_assignment(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        READING_ASSIGNMENT_ID,
        "U01A01: zyBook Participation & Challenge",
        points_possible=50.0,
        description=f"<p>Chapter {REPORT_CHAPTER}</p>",
    )
    seed_assignment(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        LAB_ASSIGNMENT_ID,
        "U01A02: zyLabs",
        points_possible=50.0,
        description=f"<p>Chapter {REPORT_CHAPTER}</p>",
    )
    seed_active_student(
        fake_canvas, SYNTHETIC_COURSE_ID, STUDENT_USER_ID, "Student One", STUDENT_EMAIL
    )
    for assignment_id in (READING_ASSIGNMENT_ID, LAB_ASSIGNMENT_ID):
        seed_submission(fake_canvas, SYNTHETIC_COURSE_ID, assignment_id, STUDENT_USER_ID)
    # The importer reads the book id from the file name ("<book>_report_<n>").
    return write_synthetic_zybooks_report(workspace / "SyntheticBook_report_1.csv")


def zybooks_import_arguments(report_path: Path) -> list[str]:
    """The command line an instructor would type."""
    return [
        "ta",
        "zybooks-import",
        "--course",
        str(SYNTHETIC_COURSE_ID),
        "--file",
        str(report_path),
        "--confirm-distinct-labs",
    ]


def test_zybooks_import_dry_run_makes_no_writes(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    report_path = arrange_chapter_two_import(fake_canvas, contract_workspace)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(zybooks_import_arguments(report_path))

    assert result.exit_code == 0, result.output
    assert "DRY RUN" in result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_zybooks_import_execute_backs_up_before_each_grade(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    report_path = arrange_chapter_two_import(fake_canvas, contract_workspace)

    result = run_coursewright([*zybooks_import_arguments(report_path), "--execute"])

    assert result.exit_code == 0, result.output
    assert_every_write_was_backed_up_first(fake_canvas, minimum_write_count=2)
    graded_assignment_ids = {
        int(request.path.rsplit("/submissions/", 1)[0].rsplit("/", 1)[-1])
        for request in fake_canvas.write_requests
    }
    assert graded_assignment_ids == {READING_ASSIGNMENT_ID, LAB_ASSIGNMENT_ID}


def test_zybooks_import_refused_write_is_not_silent(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    report_path = arrange_chapter_two_import(fake_canvas, contract_workspace)
    fake_canvas.refuse_writes = True

    result = run_coursewright([*zybooks_import_arguments(report_path), "--execute"])

    # The importer verifies each row after posting and reports the ones
    # Canvas refused instead of stopping at the first.  The summary shows
    # that no row landed, and the exit code tells a wrapping script so.
    assert "Verified: 0/2" in result.output, result.output
    assert "zyBooks import incomplete" in result.output
    assert result.exit_code == 1, "a refused Canvas write must fail the command"


def test_zybooks_import_refused_write_marks_json_incomplete(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    report_path = arrange_chapter_two_import(fake_canvas, contract_workspace)
    fake_canvas.refuse_writes = True

    result = run_coursewright([*zybooks_import_arguments(report_path), "--execute", "--json"])

    # A script reading --json gets the same answer twice: in the payload's
    # status, and in the exit code.  The output stays parseable JSON.
    payload = json.loads(result.output)
    assert payload["status"] == "incomplete"
    assert payload["verification"]["failed"] == 2
    assert result.exit_code == 1
