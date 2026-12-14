"""Contract: ``coursewright design publish content`` writes safely.

Scenario: one unpublished module holding one unpublished page item, and a
second module that is already fully published.  Publishing should touch
only the first module and its item: two writes, each backed up first.
"""

from __future__ import annotations

from fake_canvas_server import FakeCanvasServer
from synthetic_course import SYNTHETIC_COURSE_ID, seed_course, seed_module, seed_module_item
from write_contract import (
    assert_dry_run_changed_nothing,
    assert_every_write_was_backed_up_first,
    snapshot_fake_course,
)

DRAFT_MODULE_ID = 801
DRAFT_PAGE_ITEM_ID = 802
LIVE_MODULE_ID = 811
LIVE_PAGE_ITEM_ID = 812

PUBLISH_CONTENT_ARGUMENTS = ["design", "publish", "content", str(SYNTHETIC_COURSE_ID)]


def arrange_one_draft_and_one_live_module(fake_canvas: FakeCanvasServer) -> None:
    """Build the course described in the module docstring."""
    seed_course(fake_canvas, SYNTHETIC_COURSE_ID)
    seed_module(fake_canvas, SYNTHETIC_COURSE_ID, DRAFT_MODULE_ID, "Unit 01: Draft", position=1)
    seed_module_item(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        DRAFT_MODULE_ID,
        DRAFT_PAGE_ITEM_ID,
        "Unit 01 Overview",
        item_type="Page",
    )
    seed_module(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        LIVE_MODULE_ID,
        "Unit 02: Live",
        position=2,
        published=True,
    )
    seed_module_item(
        fake_canvas,
        SYNTHETIC_COURSE_ID,
        LIVE_MODULE_ID,
        LIVE_PAGE_ITEM_ID,
        "Unit 02 Overview",
        item_type="Page",
        published=True,
    )


def test_publish_content_dry_run_makes_no_writes(fake_canvas, run_coursewright) -> None:
    arrange_one_draft_and_one_live_module(fake_canvas)
    course_before_the_run = snapshot_fake_course(fake_canvas)

    result = run_coursewright(PUBLISH_CONTENT_ARGUMENTS)

    assert result.exit_code == 0, result.output
    assert_dry_run_changed_nothing(fake_canvas, course_before_the_run)


def test_publish_content_execute_backs_up_before_each_publish(
    fake_canvas, run_coursewright
) -> None:
    arrange_one_draft_and_one_live_module(fake_canvas)

    result = run_coursewright([*PUBLISH_CONTENT_ARGUMENTS, "--execute"])

    assert result.exit_code == 0, result.output
    assert_every_write_was_backed_up_first(fake_canvas, minimum_write_count=2)
    written_paths = [request.path for request in fake_canvas.write_requests]
    assert all(str(LIVE_MODULE_ID) not in path for path in written_paths), (
        "an already-published module was written again"
    )
    assert fake_canvas.stored(f"/courses/{SYNTHETIC_COURSE_ID}/modules/{DRAFT_MODULE_ID}")[
        "published"
    ]


def test_publish_content_refused_write_is_reported(fake_canvas, run_coursewright) -> None:
    arrange_one_draft_and_one_live_module(fake_canvas)
    fake_canvas.refuse_writes = True

    result = run_coursewright([*PUBLISH_CONTENT_ARGUMENTS, "--execute"])

    # Like dates apply, publishing records a refused write and carries on;
    # the instructor is shown the failure and the command exits non-zero.
    assert "Failed to publish module" in result.output
    assert "Done." not in result.output
    assert result.exit_code == 1, "a refused Canvas write must fail the command"
