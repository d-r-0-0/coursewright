---
name: create-discussions
description: >
  Create one graded, threaded discussion topic at the top of each
  odd-numbered unit module of a Canvas course, optionally with prompts
  drafted from lecture transcripts.  Use when the instructor asks to
  add the term's discussions or as Phase 3 of a course build.
---

# Create discussions (Phase 3)

## When to use it

- "Add the discussions", "every other unit needs a discussion".
- After the units are in order (`organize-units`) and before dates
  are applied (`apply-dates`).

## What gets created

One topic in each odd-numbered `Unit N` module up to `--last-unit`,
placed first in the module.  Unit 1 gets a "Getting to Know You"
introduction; every other unit gets a general reflection prompt.
Topics are graded (`--points`), threaded, require an initial post
before students can see replies, and stay **unpublished** until
Phase 5 (`publish-content`).

## Optional: draft prompts first

To replace the generic prompt with one written from what was said in
class, draft it from the unit's transcript with
`coursewright.design.discussions.draft_discussion_starter_post` (it
calls the language model and touches no course).  Show each draft to
the instructor.  Reviewed drafts are passed to
`coursewright.design.discussions.create_discussions` through its
`drafts_by_module_name` argument; the command line always uses the
generic prompts.

## Steps

1. Preview.  The dry run lists each module, the topic title and its
   points:

   ```
   coursewright design discussions create <course-id> --last-unit 13
   ```

   Check that the list of units matches the instructor's plan.

2. When the instructor has read the preview and agreed, write:

   ```
   coursewright design discussions create <course-id> --last-unit 13 --execute
   ```

   A timestamped backup is written before each write.  A module that
   Canvas refuses is listed as an error and the next module still runs.

Library: `coursewright.design.discussions.select_unit_modules` and
`coursewright.design.discussions.create_discussions`.

## Rules

- **Preview, then execute.**  Never pass `--execute` before the
  instructor has seen the dry run.
- **Execute once.**  The command does not look for topics it made
  before, so a second `--execute` creates duplicates.  Check the
  course with `coursewright design diagnose run <course-id>` first if
  you are not sure whether it already ran.
- Drafted prompts are suggestions: never create a topic from a draft
  the instructor has not read.
