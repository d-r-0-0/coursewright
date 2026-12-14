---
name: organize-units
description: >
  Put the items inside each unit module of a Canvas course in their
  intended order (reading, video, assignment, test) by their title
  prefix.  Use when the instructor says a unit's items are out of
  order, after copying content into a new shell, or as Phase 2 of a
  course build.
---

# Organize units (Phase 2)

## When to use it

- "The items in Unit 04 are scrambled", "put the units in order".
- After a course copy or a publisher import, before discussions and
  dates are added.

## How the order is decided

Every item title starts with a prefix such as `U03A02` (unit 03,
letter `A`, sequence 02).  Inside each `Unit NN` module, items sort by
letter (`R` reading, `V` video, `A` assignment, `T` test with the
default convention) and then by sequence.  Items with no recognised
prefix stay at the end, in place.  The rules are configuration, not
code: `coursewright.design.organization.naming.NamingConvention`
documents them, and its defaults are in
`coursewright.design.organization.naming.DEFAULT_NAMING`.

## Steps

1. Preview.  The dry run lists every item that would move, with its
   old and new position:

   ```
   coursewright design organize unit-order <course-id>
   ```

   An empty preview means the units are already in order; stop there.

2. When the instructor has read the preview and agreed, write:

   ```
   coursewright design organize unit-order <course-id> --execute
   ```

   A timestamped JSON backup of each item is written before it moves.
   The first refused move stops the run, so nothing after a failure is
   half-applied.

3. Confirm with `coursewright design diagnose run <course-id>` (see
   `course-diagnose`).

Library: `coursewright.design.organization.unit_order.plan_unit_order`
and `coursewright.design.organization.unit_order.apply_unit_order`.

## Rules

- **Preview, then execute.**  Never pass `--execute` before the
  instructor has seen the dry run.
- Fix titles, not order, when an item has the wrong prefix: this
  command only moves items, it never renames them.
- A course that uses its own naming scheme passes its own
  `NamingConvention` through the library; do not edit the defaults.
