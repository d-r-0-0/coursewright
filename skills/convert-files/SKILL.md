---
name: convert-files
description: >
  Tidy and convert an instructor's local course files: rename files and
  folders to kebab-case, turn caption files into readable transcripts,
  and turn Word, Excel and PDF files into text.  Use when the instructor
  asks to clean up file names, make transcripts, or convert materials
  before they go into a course.
---

# Convert files

These commands change files on the instructor's own disk, never
Canvas.  The files live in the private workspace
(`COURSEWRIGHT_WORKSPACE`), never in this repository.

## When to use it

- "Fix these file names", "make the downloads tidy".
- "Turn the captions into transcripts".
- "Convert the syllabus PDFs", "make CSVs from this workbook".

## Kebab-case names

`Week 3 [Lab] Notes.docx` becomes `week-3-lab-notes.docx`.  Every
file and folder under the folder is checked, deepest first; an
existing target is never overwritten.

1. Preview:

   ```
   coursewright design convert names <folder>
   ```

2. When the instructor has read the preview and agreed:

   ```
   coursewright design convert names <folder> --execute
   ```

   A name that would collide is reported as `exists` and left alone.

Library: `coursewright.design.conversion.rename_to_kebab_case`.

## Caption files to transcripts

The command reads the `.txt` caption files in
`<materials-folder>/panopto_captions/` and writes one reflowed
transcript per file into `<materials-folder>/transcripts/`.

1. Preview:

   ```
   coursewright design convert captions <materials-folder>
   ```

2. When the instructor has read the preview and agreed:

   ```
   coursewright design convert captions <materials-folder> --execute
   ```

   Pass `--viewer-url-prefix` (the viewer address up to and including
   `id=`) to add a "Watch:" link to each transcript.  Existing
   transcripts with the same name are replaced.

Library: `coursewright.design.conversion.convert_caption_folder`.  To
fetch captions first, see `lecture-media` and `unit-pipeline`.

## Other conversions (library only)

These have no command yet; call the library and show the instructor
what was written:

- Word to Markdown: `coursewright.design.conversion.write_docx_markdown`.
- Workbook to one CSV per sheet:
  `coursewright.design.conversion.convert_workbook_to_csv`.
- PDFs to Markdown: `coursewright.design.conversion.convert_pdfs_to_markdown`.
- Check that converted decks and workbooks match their sources:
  `coursewright.design.conversion.build_validation_report`.

## Rules

- **Preview, then execute.**  Never pass `--execute` before the
  instructor has seen the dry run.
- Renaming breaks links that point at the old names.  Rename before
  files are uploaded or linked, not after.
- Transcripts are machine captions: a record of topics and their
  order, not exact quotes.
