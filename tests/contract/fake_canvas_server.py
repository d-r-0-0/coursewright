"""An in-process fake Canvas server for contract-testing every write path.

Why a fake *server* and not a fake *client*?
--------------------------------------------
Most unit tests in this suite hand the code under test a ``MagicMock`` in
place of :class:`~coursewright.core.canvas.client.CanvasClient`.  That is
quick, but it skips the real client entirely: the URL it builds, the HTTP
verb it picks, the JSON or form body it sends, and the single
``_make_request`` choke point that every call is supposed to pass through.

A *contract test* keeps all of that real.  The real ``CanvasClient`` talks
HTTP, and only the far end of the wire is fake.  We get there without a
socket by plugging a ``requests`` *transport adapter* into the client's
session.  ``requests`` hands every outgoing request to the adapter mounted
for its URL prefix, so the adapter below receives exactly the bytes Canvas
would receive, answers them from a small in-memory course, and writes each
one down in a journal the tests can read afterwards.

How the in-memory course is stored
----------------------------------
Canvas is a REST API, so every object has a path such as
``/api/v1/courses/42/assignments/7``.  The fake stores each object under its
path.  A *collection* (``/api/v1/courses/42/assignments``) is simply every
stored object whose path is one segment longer.  That one rule answers
nearly every read the write paths make, without a hand-written route per
endpoint.  The few Canvas endpoints that do not follow it (grading a
submission, the cross-assignment ``students/submissions`` listing) are
special-cased and documented where they are handled.

Proving "backup first"
----------------------
AGENTS.md rule 3.11 says an executed write saves a timestamped JSON backup
*before* it touches Canvas.  The fake can check that from the outside: when
a write request arrives, it lists the backup folder at that very moment and
stores the list with the request.  A test then asks: "when this PUT
arrived, was there already a backup naming this resource?"  If the code
wrote first and backed up second, the answer is no and the test fails.

Everything here is synthetic.  The host name ends in ``.test`` (a top-level
domain reserved so it can never resolve), and no real course, student or
institution appears anywhere.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import requests
from requests.adapters import BaseAdapter

from coursewright.core.canvas.client import CanvasClient

# ``.test`` is reserved by RFC 2606: a typo can never reach a real server.
FAKE_CANVAS_BASE_URL = "https://canvas.contract.test"

# The only verbs that do not change anything on the server.
READ_ONLY_HTTP_METHODS = frozenset({"GET", "HEAD"})

# Every Canvas REST path starts with this.
CANVAS_API_PREFIX = "/api/v1"


@dataclass(frozen=True)
class RecordedRequest:
    """One HTTP request exactly as the fake server received it.

    Attributes:
        method: The HTTP verb, upper case (``"PUT"``).
        path: The URL path without the query string.
        query: The parsed query string (each key maps to a list of values).
        body: The decoded body: a dict for JSON or form data, else ``None``.
        backup_files_present_on_arrival: The names of the backup files that
            already existed when this request arrived.  Only filled in for
            writes; it is what lets a test prove the backup came first.
        stored_object_before_write: What the fake held at this path just
            before a write changed it, so a test can check the backup saved
            the true previous state.  ``None`` for reads and unknown paths.
    """

    method: str
    path: str
    query: dict[str, list[str]]
    body: Any
    backup_files_present_on_arrival: tuple[str, ...] = ()
    stored_object_before_write: dict[str, Any] | None = None

    @property
    def is_write(self) -> bool:
        """True for every verb that can change Canvas (POST, PUT, DELETE...)."""
        return self.method not in READ_ONLY_HTTP_METHODS


@dataclass
class FakeCanvasServer(BaseAdapter):
    """A tiny Canvas that lives in memory and remembers every request.

    Use :meth:`seed` to put objects in the course, :meth:`build_client` to get
    a real ``CanvasClient`` wired to this fake, and :attr:`journal` to see
    what the code under test sent.

    Attributes:
        backup_directory: Where the code under test is expected to save its
            Canvas backups.  Listed on every write (see module docstring).
        stored_objects: Path to object, the whole fake course.
        journal: Every request, in the order it arrived.
        refuse_writes: When True, every write is answered with HTTP 500 so a
            test can prove a refused write is never silent.
        writes_to_accept_before_refusing: Only read when ``refuse_writes``
            is True.  The first this-many writes are accepted as usual and
            every later one is refused, so a test can prove a command
            reports a *partly* refused run honestly too.  Zero (the
            default) refuses every write.
    """

    backup_directory: Path
    stored_objects: dict[str, dict[str, Any]] = field(default_factory=dict)
    journal: list[RecordedRequest] = field(default_factory=list)
    refuse_writes: bool = False
    writes_to_accept_before_refusing: int = 0
    _writes_accepted_so_far: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        # ``BaseAdapter.__init__`` sets nothing we rely on, but calling it
        # keeps the adapter a well-behaved ``requests`` citizen.
        super().__init__()

    # ------------------------------------------------------------------
    # Setting up the fake course
    # ------------------------------------------------------------------

    def seed(self, path: str, canvas_object: dict[str, Any]) -> None:
        """Store one Canvas object at its REST path.

        Args:
            path: The path *after* ``/api/v1``, e.g. ``"/courses/42"``.
            canvas_object: The JSON Canvas would return for that path.
        """
        self.stored_objects[CANVAS_API_PREFIX + path] = copy.deepcopy(canvas_object)

    def stored(self, path: str) -> dict[str, Any]:
        """Return the object currently stored at *path* (after ``/api/v1``)."""
        return self.stored_objects[CANVAS_API_PREFIX + path]

    def build_client(self) -> CanvasClient:
        """Return a real ``CanvasClient`` whose every request lands here.

        The client is built exactly as production builds it.  The only two
        changes are mounting this adapter on its session (so nothing leaves
        the process) and turning off the polite delay between requests (so
        the suite stays fast).
        """
        client = CanvasClient(FAKE_CANVAS_BASE_URL, "synthetic-contract-test-token")
        client._session.mount(FAKE_CANVAS_BASE_URL + "/", self)
        client._rate_limit_delay = 0
        return client

    # ------------------------------------------------------------------
    # Reading the journal
    # ------------------------------------------------------------------

    @property
    def write_requests(self) -> list[RecordedRequest]:
        """Every request that could have changed Canvas, in arrival order."""
        return [request for request in self.journal if request.is_write]

    # ------------------------------------------------------------------
    # The requests transport-adapter interface
    # ------------------------------------------------------------------

    def send(self, request: requests.PreparedRequest, **_send_options: Any) -> requests.Response:
        """Answer one HTTP request (called by ``requests`` for us).

        The keyword arguments (timeout, verify, proxies...) only matter for a
        real network, so they are accepted and ignored.
        """
        method = (request.method or "GET").upper()
        split_url = urlsplit(request.url or "")
        path = split_url.path.rstrip("/")
        query = parse_qs(split_url.query)
        body = self._decode_body(request)

        is_write = method not in READ_ONLY_HTTP_METHODS
        self.journal.append(
            RecordedRequest(
                method,
                path,
                query,
                body,
                backup_files_present_on_arrival=self._list_backup_files() if is_write else (),
                stored_object_before_write=(
                    copy.deepcopy(self.stored_objects.get(path)) if is_write else None
                ),
            )
        )

        status_code, response_json = self._route(method, path, query, body)
        return self._build_response(request, status_code, response_json)

    def close(self) -> None:
        """Nothing to close: there is no socket."""

    # ------------------------------------------------------------------
    # Routing
    # ------------------------------------------------------------------

    def _route(
        self, method: str, path: str, query: dict[str, list[str]], body: Any
    ) -> tuple[int, Any]:
        """Decide the status code and JSON body for one request."""
        if method in READ_ONLY_HTTP_METHODS:
            return self._answer_read(path, query)
        if self.refuse_writes:
            if self._writes_accepted_so_far >= self.writes_to_accept_before_refusing:
                return 500, {"errors": [{"message": "synthetic refusal"}]}
            self._writes_accepted_so_far += 1
        if method == "PUT" and _SUBMISSION_PATH.fullmatch(path):
            return self._grade_submission(path, body)
        if method == "PUT":
            return self._update_object(path, body)
        # No write path under test creates or deletes, so anything else is a
        # surprise worth failing loudly on rather than pretending to accept.
        return 405, {"errors": [{"message": f"fake Canvas does not handle {method} {path}"}]}

    def _answer_read(self, path: str, query: dict[str, list[str]]) -> tuple[int, Any]:
        """Answer a GET: one stored object, a collection, or a 404."""
        if path in self.stored_objects:
            return 200, copy.deepcopy(self.stored_objects[path])

        if _STUDENTS_SUBMISSIONS_PATH.fullmatch(path):
            return 200, self._list_submissions_across_assignments(path, query)

        children = self._children_of(path)
        if children or not _ends_with_identifier(path):
            # A path ending in a word (``/assignments``) is a collection, and
            # an empty collection is a perfectly good answer: ``[]``.
            return 200, children
        return 404, {"errors": [{"message": "The specified resource does not exist."}]}

    def _children_of(self, collection_path: str) -> list[dict[str, Any]]:
        """Every stored object exactly one path segment below *collection_path*."""
        prefix = collection_path + "/"
        return [
            copy.deepcopy(canvas_object)
            for stored_path, canvas_object in sorted(
                self.stored_objects.items(), key=lambda pair: _natural_sort_key(pair[0])
            )
            if stored_path.startswith(prefix) and "/" not in stored_path[len(prefix) :]
        ]

    def _list_submissions_across_assignments(
        self, path: str, query: dict[str, list[str]]
    ) -> list[dict[str, Any]]:
        """Answer ``/courses/:id/students/submissions``.

        Canvas files submissions under each assignment, but this endpoint
        lists them across assignments, filtered by the optional
        ``assignment_ids[]`` and ``student_ids[]`` query parameters.
        """
        course_prefix = path.removesuffix("/students/submissions") + "/assignments/"
        wanted_assignments = set(query.get("assignment_ids[]", []))
        wanted_students = set(query.get("student_ids[]", [])) - {"all"}
        submissions = []
        for stored_path, canvas_object in self.stored_objects.items():
            if not (
                stored_path.startswith(course_prefix) and _SUBMISSION_PATH.fullmatch(stored_path)
            ):
                continue
            if (
                wanted_assignments
                and str(canvas_object.get("assignment_id")) not in wanted_assignments
            ):
                continue
            if wanted_students and str(canvas_object.get("user_id")) not in wanted_students:
                continue
            submissions.append(copy.deepcopy(canvas_object))
        return submissions

    def _update_object(self, path: str, body: Any) -> tuple[int, Any]:
        """Apply a PUT the way Canvas does: merge the named fields in.

        Canvas wraps an update in the object's type name, for example
        ``{"assignment": {"due_at": ...}}``.  We unwrap that one level and
        merge the fields into the stored object.
        """
        if path not in self.stored_objects:
            return 404, {"errors": [{"message": "The specified resource does not exist."}]}
        updates = body
        if isinstance(body, dict) and len(body) == 1:
            (only_value,) = body.values()
            if isinstance(only_value, dict):
                updates = only_value
        if not isinstance(updates, dict):
            return 400, {"errors": [{"message": "expected a JSON object"}]}
        self.stored_objects[path].update(updates)
        return 200, copy.deepcopy(self.stored_objects[path])

    def _grade_submission(self, path: str, body: Any) -> tuple[int, Any]:
        """Grade one submission (``PUT .../submissions/:user_id``).

        Canvas takes this one as a *form* post, not JSON, with bracketed
        field names: ``submission[posted_grade]`` for the score and
        ``comment[text_comment]`` for an optional comment.
        """
        submission = self.stored_objects.get(path)
        if submission is None:
            return 404, {"errors": [{"message": "The specified resource does not exist."}]}
        form_fields = body if isinstance(body, dict) else {}
        posted_grade = form_fields.get("submission[posted_grade]")
        if posted_grade is not None:
            submission["score"] = float(posted_grade)
            submission["grade"] = str(posted_grade)
            submission["workflow_state"] = "graded"
        comment_text = form_fields.get("comment[text_comment]")
        if comment_text:
            submission.setdefault("submission_comments", []).append({"comment": comment_text})
        return 200, copy.deepcopy(submission)

    # ------------------------------------------------------------------
    # Small helpers
    # ------------------------------------------------------------------

    def _list_backup_files(self) -> tuple[str, ...]:
        """The backup file names present right now (empty if no folder yet)."""
        if not self.backup_directory.is_dir():
            return ()
        return tuple(sorted(entry.name for entry in self.backup_directory.iterdir()))

    @staticmethod
    def _decode_body(request: requests.PreparedRequest) -> Any:
        """Turn the request body back into a dict (JSON or form), if it has one."""
        raw_body = request.body
        if raw_body is None:
            return None
        text = raw_body.decode("utf-8") if isinstance(raw_body, bytes) else str(raw_body)
        content_type = request.headers.get("Content-Type", "")
        if "application/x-www-form-urlencoded" in content_type:
            # parse_qs gives lists; every form field here is single-valued.
            return {key: values[-1] for key, values in parse_qs(text).items()}
        try:
            return json.loads(text)
        except ValueError:
            return text

    @staticmethod
    def _build_response(
        request: requests.PreparedRequest, status_code: int, response_json: Any
    ) -> requests.Response:
        """Wrap a status code and JSON body in a real ``requests.Response``."""
        response = requests.Response()
        response.status_code = status_code
        response._content = json.dumps(response_json).encode("utf-8")
        response.headers["Content-Type"] = "application/json"
        response.url = request.url or ""
        response.request = request
        response.encoding = "utf-8"
        return response


# A single submission: /api/v1/courses/:course/assignments/:assignment/submissions/:user
_SUBMISSION_PATH = re.compile(r"/api/v1/courses/\d+/assignments/\d+/submissions/\d+")

# The cross-assignment submissions listing.
_STUDENTS_SUBMISSIONS_PATH = re.compile(r"/api/v1/courses/\d+/students/submissions")


def _ends_with_identifier(path: str) -> bool:
    """True when the last path segment is a numeric id (a single object)."""
    return path.rsplit("/", 1)[-1].isdigit()


def _natural_sort_key(path: str) -> list[Any]:
    """Sort ``.../items/10`` after ``.../items/9`` the way a person would."""
    return [int(piece) if piece.isdigit() else piece for piece in re.split(r"(\d+)", path)]
