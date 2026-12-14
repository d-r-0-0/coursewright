---
name: lecture-media
description: >
  Find a course's lecture recordings on the Panopto video service, list
  a folder's sessions, bulk-download their captions into the private
  workspace, and check a Kahoot quiz-game question bank.  Use when the
  instructor asks which videos a course links to, wants every caption
  file for a term, or hands over a quiz bank to check.
---

# Lecture media

The media capability is a library today: there is no media command
under `coursewright design` yet.  Call the functions named here and
show the instructor their results.  For one new lecture, the shorter
path is the `unit-pipeline` skill.

Nothing here writes to Canvas.  Files are written only into a folder
the instructor names in the private workspace
(`COURSEWRIGHT_WORKSPACE`), never into this repository.

## When to use it

- "Which recordings does this course link to?"
- "Get me the captions for every lecture this term."
- "What's in the recordings folder, newest first?"
- "Check this Kahoot CSV before I upload it."

## Credentials

The video service needs a client id and secret, which the instructor
stores once.  Check before any call with
`coursewright.design.media.check_panopto_client_status` (local only;
it never contacts the service).  If none is found, ask the
instructor to store a pair themselves, either through
`coursewright.design.media.login_panopto_client` (it saves to the
operating system's vault) or by setting the
`COURSEWRIGHT_PANOPTO_CLIENT_ID` and `COURSEWRIGHT_PANOPTO_CLIENT_SECRET`
environment variables.  Never ask for the secret in chat, and never
print it.

Build the client with `coursewright.design.media.create_panopto_client`,
passing the organisation's own service address (`base_url`): the
bundled default is a placeholder, not a real host.

## Find recordings

- Every recording linked from a course's pages:
  `coursewright.design.media.scan_canvas_course`, given the Canvas
  client (`coursewright.core.canvas.create_canvas_client`) and a
  course id.  Confirm the course is reachable first with
  `coursewright auth test`.
- Every session in one folder: `coursewright.design.media.scan_panopto_folder`.
- Sessions by folder or search text, newest first:
  `coursewright.design.media.find_panopto_sessions`, one line each with
  `coursewright.design.media.describe_session`.

## Download captions

1. Show the instructor the list of recordings found above and agree
   which ones to fetch and into which materials folder.
2. `coursewright.design.media.download_captions` saves one caption
   file per session into the folder it is given (pass
   `<materials-folder>/panopto_captions`) and returns a status for
   each (`downloaded`, `no-captions`, `invalid-url` or
   `error`).  Report every status that is not `downloaded`.
3. `coursewright.design.media.write_outputs` saves a JSON manifest
   and a Markdown summary beside them.
4. To turn the captions into transcripts, preview with:

   ```
   coursewright design convert captions <materials-folder>
   ```

   and follow the `convert-files` skill.  That command reads only
   `.txt` caption files; for `.srt` or `.vtt` files call
   `coursewright.design.conversion.convert` on each one.

## Check a quiz bank

`coursewright.design.media.validate_kahoot_csv` checks an exported
question bank row by row (question and answer length, answer count,
time limit, correct-answer slot).  Show the instructor every failing
row.  To write a new bank, follow the quiz-bank stage of
`unit-pipeline`.

## Rules

- **Read first, ask before writing.**  Agree the folder before any
  download; never fetch a whole folder on a guess.
- If the service answers with a login page or refuses, the recording
  is probably not shared yet.  Tell the instructor; do not work
  around it.
- Caption files and manifests are course materials: they stay in the
  private workspace.
