"""Contract: ``coursewright design dates apply`` writes safely.

Scenario: one module, "Unit 01: Getting Started", holding one assignment.
The schedule file gives Unit 01 an unlock day and a due day, so applying it
should write the module's ``unlock_at`` and the assignment's dates: two
writes, each of which needs its own backup first.
"""

from __future__ import annotations

from pathlib import Path

from fake_canvas_server import FakeCanvasServer
from synthetic_course import (
    SYNTHETIC_COURSE_ID,
    seed_assignment,
    seed_course,
    seed_module,
    seed_module_item,
)
from write_contract import (
    assert_dry_run_changed_nothing,
    assert_every_write_was_backed_up_first,
    snapshot_fake_course,
)

UNIT_MODULE_ID = 701
UNIT_ASSIGNMENT_ID = 702
UNIT_ASSIGNMENT_ITEM_ID = 703

# Tab-separated, in the format documented in design/dates/schedule.py.  The
# year is far in the future on purpose: it can never be a real term.
SYNTHETIC_SCHEDULE_TEXT = (
    "# Synthetic schedule for contract tests\n"
    "Unit\tAssigned\t1st Post (@ noon)\tDue (@ noon)\n"
    "Unit 01\t09/02/2030\t\t09/13/2030\n"
)


def arrange_one_scheduled_unit(fake_canvas: FakeCanvasServer, workspace: Path) -> Path:
    """Build the course and write the schedule file; return the file's path."""
    seed_course(fake_canvas, SYNTHETIC_COURSE_ID)
    seed_module(
        fake_canvas, SYNTHETIC_COURSE_ID, UNIT_MODULE_ID, "Unit 01: Getting Started", position=1
    )
    seed_assignment(
        fake_canvas, SYNTHETIC_COURSE_ID, UNIT_ASSIGNMENT_ID, "Unit 01 Lab", due_at=None
    )
    seed_module_item(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        UNIT_MODULE_ID,
        UNIT_ASSIGNMENT_ITEM_ID,
        "Unit 01 Lab",
        item_type="Assignment",
        content_id=UNIT_ASSIGNMENT_ID,
    )
    schedule_file = workspace / "synthetic-schedule.tsv"
    schedule_file.write_text(SYNTHETIC_SCHEDULE_TEXT, encoding="utf-8")
    return schedule_file


def dates_apply_arguments(schedule_file: Path) -> list[str]:
    """The command line an instructor would type."""
    return ["design", "dates", "apply", str(SYNTHETIC_COURSE_ID), str(schedule_file)]


def test_dates_apply_dry_run_makes_no_writes(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    schedule_file = arrange_one_scheduled_unit(fake_canvas, contract_workspace)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(dates_apply_arguments(schedule_file))

    assert result.exit_code == 0, result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_dates_apply_execute_backs_up_before_each_date_write(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    schedule_file = arrange_one_scheduled_unit(fake_canvas, contract_workspace)

    result = run_coursewright([*dates_apply_arguments(schedule_file), "--execute"])

    assert result.exit_code == 0, result.output
    # One write for the module, one for the assignment inside it.
    assert_every_write_was_backed_up_first(fake_canvas, minimum_write_count=2)

    written_assignment = fake_canvas.stored(
        f"/courses/{SYNTHETIC_COURSE_ID}/assignments/{UNIT_ASSIGNMENT_ID}"
    )
    # AGENTS.md 3.10: Canvas dates are sent without a "Z" suffix.
    assert written_assignment["due_at"].startswith("2030-09-13T12:00:00")
    assert not written_assignment["due_at"].endswith("Z")


def test_dates_apply_refused_write_is_reported(
    fake_canvas, run_coursewright, contract_workspace
) -> None:
    schedule_file = arrange_one_scheduled_unit(fake_canvas, contract_workspace)
    fake_canvas.refuse_writes = True

    result = run_coursewright([*dates_apply_arguments(schedule_file), "--execute"])

    # dates apply records a refused write and moves on to the next object
    # (as its source script did).  "Not silent" means both: the failure is
    # shown to the instructor, and the command exits non-zero for scripts.
    assert "Failed to update module" in result.output
    assert "Done." not in result.output
    assert result.exit_code == 1, "a refused Canvas write must fail the command"
