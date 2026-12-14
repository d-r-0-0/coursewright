"""The two promises every Canvas write path makes, written as assertions.

AGENTS.md rule 3.11 ("Safe Canvas writes") boils down to two promises that
must hold for *every* command able to change a live course:

1. **A dry run changes nothing.**  Without ``--execute`` the command may read
   Canvas to build its preview, but it sends no POST, PUT or DELETE, leaves
   the fake course exactly as it found it, and writes no backup (a backup
   would promise a write that never happened).

2. **An executed run backs up first.**  With ``--execute``, before *each*
   write reaches Canvas a new timestamped JSON backup already sits in the
   private workspace, it names the very object being written, and it holds
   that object's state from before the write.

Each test module in this folder sets up one write path and then calls the
two helpers below, so the promises are worded once and checked the same way
everywhere.  A path that breaks a promise fails with a message saying which
request broke it and why.
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from fake_canvas_server import CANVAS_API_PREFIX, FakeCanvasServer, RecordedRequest


def snapshot_fake_course(fake_canvas: FakeCanvasServer) -> dict[str, dict[str, Any]]:
    """Copy the whole fake course so a test can compare before and after."""
    return copy.deepcopy(fake_canvas.stored_objects)


def assert_dry_run_changed_nothing(
    fake_canvas: FakeCanvasServer,
    course_before_the_run: dict[str, dict[str, Any]],
) -> None:
    """Promise 1: no write request, no change to the course, no backup."""
    sent_writes = [f"{request.method} {request.path}" for request in fake_canvas.write_requests]
    assert sent_writes == [], f"a dry run sent writes to Canvas: {sent_writes}"

    assert fake_canvas.stored_objects == course_before_the_run, "a dry run changed the fake course"

    backup_files = _backup_files_in(fake_canvas.backup_directory)
    assert backup_files == [], f"a dry run wrote backups: {backup_files}"


def assert_every_write_was_backed_up_first(
    fake_canvas: FakeCanvasServer,
    *,
    minimum_write_count: int = 1,
) -> None:
    """Promise 2: each write arrived after its own backup of what it changed.

    Args:
        fake_canvas: The fake server the command talked to.
        minimum_write_count: How many writes the scenario must produce.  It
            guards against a vacuous pass: a command that silently wrote
            nothing would otherwise satisfy "every write was backed up".
    """
    write_requests = fake_canvas.write_requests
    assert len(write_requests) >= minimum_write_count, (
        f"expected at least {minimum_write_count} write(s), Canvas received {len(write_requests)}"
    )

    backup_count_at_previous_write = 0
    for write_request in write_requests:
        description = f"{write_request.method} {write_request.path}"
        backups_on_arrival = write_request.backup_files_present_on_arrival

        # A fresh backup appeared since the previous write: one per write.
        assert len(backups_on_arrival) > backup_count_at_previous_write, (
            f"{description} reached Canvas with no new backup written before it"
        )
        backup_count_at_previous_write = len(backups_on_arrival)

        matching_backup = _find_backup_for(fake_canvas.backup_directory, write_request)
        assert matching_backup is not None, (
            f"{description} reached Canvas but no backup on disk names that object"
        )
        assert matching_backup["state_before"] == write_request.stored_object_before_write, (
            f"the backup for {description} does not hold the object's previous state"
        )


def _backup_files_in(backup_directory: Path) -> list[str]:
    """The names of the JSON backups in *backup_directory* (none if missing)."""
    if not backup_directory.is_dir():
        return []
    return sorted(entry.name for entry in backup_directory.glob("*.json"))


def _find_backup_for(
    backup_directory: Path, write_request: RecordedRequest
) -> dict[str, Any] | None:
    """Return the newest backup, present on arrival, that names this request's object.

    A backup's ``target`` reads like ``"course 42 assignment 7 user 101"``
    and the request path like ``/api/v1/courses/42/assignments/7/submissions/101``.
    Both name the same object when they carry the same ids in the same
    order, which is how the two are matched here.
    """
    # Drop the "/api/v1" prefix first, or its "1" would count as an id.
    ids_in_request_path = _integers_in(write_request.path.removeprefix(CANVAS_API_PREFIX))
    for backup_name in reversed(write_request.backup_files_present_on_arrival):
        backup_record = json.loads((backup_directory / backup_name).read_text(encoding="utf-8"))
        if _integers_in(str(backup_record.get("target", ""))) == ids_in_request_path:
            return backup_record
    return None


def _integers_in(text: str) -> list[int]:
    """Every whole number in *text*, in order (``"a 4 b 20"`` -> ``[4, 20]``)."""
    return [int(number) for number in re.findall(r"\d+", text)]
