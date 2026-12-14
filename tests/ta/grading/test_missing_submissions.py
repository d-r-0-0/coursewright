"""Synthetic checks for ta/grading/missing_submissions.py.

These tests moved here from the bulk-comment screen's tests when the
missing-work rule moved from the screen into the library.  Every
student and assignment is made up, and Canvas is a ``MagicMock``.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from coursewright.core.canvas.models import Submission
from coursewright.ta.grading.missing_submissions import (
    summarize_missing_submissions_by_assignment,
)


class _FakeAssignment:
    """Minimal stand-in for a Canvas Assignment model."""

    def __init__(self, assignment_id: int, name: str, points: float) -> None:
        self.id = assignment_id
        self.name = name
        self.points_possible = points


class TestSummarizeMissingSubmissionsByAssignment:
    """Tests for summarize_missing_submissions_by_assignment helper."""

    def test_identifies_missing_students(self):
        """Students with no submitted_at and no grade are flagged as missing."""
        mock_client = MagicMock()
        mock_client.get_assignment_submissions.return_value = [
            Submission(
                id=101,
                user_id=1,
                submitted_at="2025-01-01T00:00:00Z",
                grade="A",
                user={"name": "Alice"},
            ),
            Submission(
                id=102,
                user_id=2,
                submitted_at=None,
                grade=None,
                user={"name": "Bob"},
            ),
        ]
        assignments = [_FakeAssignment(10, "Essay 1", 100.0)]
        result = summarize_missing_submissions_by_assignment(mock_client, 42, assignments)

        assert len(result) == 1
        assert result[0]["missing_count"] == 1
        assert result[0]["missing_students"][0]["name"] == "Bob"
        assert result[0]["total_submissions"] == 2

    def test_skips_null_user_id(self):
        """Submissions with user_id=0 (Test Student) are skipped."""
        mock_client = MagicMock()
        mock_client.get_assignment_submissions.return_value = [
            Submission(id=201, user_id=0, submitted_at=None, grade=None),
            Submission(
                id=202,
                user_id=5,
                submitted_at=None,
                grade=None,
                user={"name": "Charlie"},
            ),
        ]
        assignments = [_FakeAssignment(20, "Quiz 1", 50.0)]
        result = summarize_missing_submissions_by_assignment(mock_client, 42, assignments)

        assert result[0]["total_submissions"] == 1
        assert result[0]["missing_count"] == 1

    def test_handles_api_failure_gracefully(self):
        """If fetching submissions fails, that assignment is skipped."""
        mock_client = MagicMock()
        mock_client.get_assignment_submissions.side_effect = Exception("API down")
        assignments = [_FakeAssignment(30, "Broken", 100.0)]
        result = summarize_missing_submissions_by_assignment(mock_client, 42, assignments)

        assert result == []

    def test_graded_but_not_submitted_is_not_missing(self):
        """A student with a grade but no submission is not flagged."""
        mock_client = MagicMock()
        mock_client.get_assignment_submissions.return_value = [
            Submission(
                id=401,
                user_id=3,
                submitted_at=None,
                grade="B+",
                user={"name": "Dana"},
            ),
        ]
        assignments = [_FakeAssignment(40, "Lab 1", 25.0)]
        result = summarize_missing_submissions_by_assignment(mock_client, 42, assignments)

        assert result[0]["missing_count"] == 0

    def test_fallback_name_when_user_key_missing(self):
        """If 'user' dict is missing, fall back to 'User <id>' format."""
        mock_client = MagicMock()
        mock_client.get_assignment_submissions.return_value = [
            Submission(id=501, user_id=99, submitted_at=None, grade=None),
        ]
        assignments = [_FakeAssignment(50, "Homework 1", 10.0)]
        result = summarize_missing_submissions_by_assignment(mock_client, 42, assignments)

        assert result[0]["missing_students"][0]["name"] == "User 99"
