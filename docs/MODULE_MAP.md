# Architecture guide

This guide explains how Coursewright's source code is organised and
why.  Read it before you change code, or as a map while you read the
code for the first time.  The hard rules it refers to are in
`AGENTS.md` section 3; the patterns every remote client follows are
in `docs/HOUSE_STYLE.md`.

## The big picture

Coursewright does two jobs for an instructor who teaches in Canvas:

- **ta** helps *run* a live course: read discussions, draft replies,
  score participation, import grades and check attendance.
- **design** helps *build* a course, in five phases: diagnose,
  organise, write discussions, apply dates, then publish.

Both jobs sit on a shared **core** (talking to Canvas, to language
models and to the file system), and both are reached by people
through a **ui** (a command line and a full-screen terminal app).

```
              ui        Typer command line, Textual application
           /      \
         ta      design     the two jobs, which never import each other
           \      /
             core       Canvas, auth, LLM, config, export, traffic, inbox
```

## The layering rule

Imports only point *down* the picture above (AGENTS.md rule 3.6):

| Layer | May import | Must never import |
| --- | --- | --- |
| `core` | the standard library and third-party packages | `ta`, `design`, `ui` |
| `ta` | `core` | `design`, `ui` |
| `design` | `core` | `ta`, `ui` |
| `ui` | `core`, `ta`, `design` | nothing above it, because nothing is |

Why bother?  Because each layer can then be understood, tested and
reused on its own.  You can read `core/canvas` without knowing that a
terminal app exists, and you can call `ta` from a notebook without
starting one.  `tests/test_scaffold.py` reads every import in the
source tree and fails if a layer reaches upward or sideways.

Two more rules make the layers useful:

- **Library code is silent** (rule 3.8).  `core`, `ta` and `design`
  return data and raise exceptions.  Only `ui` prints, colours text or
  asks the user a question.
- **Three faces per capability** (rule 3.7).  Every capability is a
  library function first.  The `coursewright` command and the agent
  skill in `skills/` are thin wrappers that call it.

## core: shared foundations

Everything that talks to the outside world, used by both halves.

| Package | What it does |
| --- | --- |
| `core/canvas` | The one Canvas LMS client and its Pydantic models.  `safe_write.py` holds `SafeCanvasWriter`, which every Canvas write goes through: dry run by default, a JSON backup before a real write, and no silent failures (rule 3.11).  `dates.py` formats Canvas dates without the `Z` suffix (rule 3.10). |
| `core/auth` | Finds credentials in the OS keyring, then the environment, then a file.  Secrets are handed out as masked values and are never printed.  The optional browser login lives in `browser_login.py`. |
| `core/llm` | The one client for language-model providers, a registry of models and their prices, a cost log, and the bundled prompt files. |
| `core/config` | Application settings, semester and term-calendar helpers, logging, and the path to the instructor's private workspace. |
| `core/export` | Writes Markdown, CSV and Excel reports, by default into the private workspace. |
| `core/traffic` | A small publish/subscribe bus.  Every remote round trip publishes an event here so that `ui` can show it (rule 3.16). |
| `core/inbox` | Finds a file the instructor exported from a website, looking in the Downloads folder first.  It returns a candidate for `ui` to confirm; it never imports a file unasked (rule 3.15). |

A good first read is `core/canvas/client.py`: one class, one private
`_make_request` method that every call passes through, and one named
public method per Canvas operation.  `docs/HOUSE_STYLE.md` section 1
explains why it is built that way.

## ta: running a live course

| Package | What it does |
| --- | --- |
| `ta/discussions` | Analyses discussion posts, checks for near-duplicate posts, drafts instructor replies with a language model, and builds the daily digest.  Posting a reply is a separate, dry-run-by-default call. |
| `ta/grading` | Scores participation, with or without a language model, generates feedback, and writes grades to Canvas through the safe writer. |
| `ta/attendance` | Finds inactive students, analyses a course's activity, and prepares warning messages. |
| `ta/zybooks` | Imports a zyBooks score report into Canvas grades. |
| `ta/gradeliner` | Maps a publisher gradebook (Cisco NetAcad, MindTap) onto Canvas assignments and students, previews the differences, then writes grades.  Also home to honor-system credit and zeroing past-due work. |
| `ta/packettracer` | Finds Packet Tracer assignments, checks that each submission holds the required files, and gives completeness feedback. |

## design: building a course

The five phases run in order; `standards`, `conversion` and `media`
support them.

| Package | What it does |
| --- | --- |
| `design/diagnostics` | **Phase 1.**  Audits a course shell and inventories its content.  Strictly read-only against Canvas. |
| `design/organization` | **Phase 2.**  Renames and reorders modules and items, and standardises the gradebook. |
| `design/discussions` | **Phase 3.**  Drafts discussion prompts with a language model, and creates them in Canvas as a separate, safe write. |
| `design/dates` | **Phase 4.**  Applies unlock and due dates from a schedule file and checks them against the term calendar. |
| `design/publishing` | **Phase 5.**  Announcements, syllabus, publishing content, and copying a course. |
| `design/standards` | A rubric engine that audits a course against a quality rubric loaded from a data file.  OSCQR is bundled; Quality Matters is bundled by reference only (see Decisions). |
| `design/conversion` | Turns Office documents, spreadsheets, PDFs and captions into course-ready text. |
| `design/media` | Lecture video (Panopto) and quiz templates (Kahoot). |

## ui: human interfaces

| Package | What it does |
| --- | --- |
| `ui/cli` | The Typer command line.  `main.py` builds the `coursewright` command and attaches the `ta`, `design`, `auth` and `config` command groups; each other module holds one group or workflow. |
| `ui/tui` | The Textual full-screen application, started with `coursewright tui`.  `app.py` owns navigation and shared state; each workflow is a screen in `screens/`; the live traffic log draws the events from `core/traffic`. |

This is the only layer that uses Rich, Typer or Textual, and the only
layer that prints (rule 3.9: panels, tables, spinners and progress,
never a bare `print`).

## Around the source tree

| Folder | What it holds |
| --- | --- |
| `skills/` | One folder per capability, each with a `SKILL.md` an AI agent can load.  A skill names the command or function to call and holds no logic of its own.  `skills/README.md` lists them. |
| `cantrips/` | Short scripts that keep long commands under 80 characters (rule 3.1).  `cantrips/verify.py` runs the full gate defined in `verify.toml`. |
| `tests/` | Mirrors `src/coursewright/`, so the tests for `ta/zybooks` are under `tests/ta/zybooks`.  All test data is synthetic. |
| `docs/` | Focused guides: house style, testing, auth, the user guide and the private workspace. |

## Following one request through the layers

Here is what happens when an instructor drafts a reply to a
discussion post:

1. `ui` collects the course and the discussion from the user.
2. `ui` calls a function in `ta/discussions`, which asks
   `core/canvas` for the posts and `core/llm` for a draft.
3. Each remote round trip passes through its client's single request
   method, which publishes a `core/traffic` event; `ui` shows it.
4. `ta/discussions` returns the draft as data.  It has printed
   nothing.
5. `ui` shows the draft.  Posting it is a second call that is a dry
   run until the user explicitly confirms it (on the command line, with
   `--execute`).

## Decisions

- **This is a public repository.**  Anyone can read every commit,
  branch and pull request, so nothing private may ever be committed:
  no student data, no course materials, no institution- or
  course-specific code, no secrets, no Quality Matters rubric text
  (rule 3.13).  Tests and fixtures use synthetic data only.
- **Course work lives outside this repository.**  Materials,
  schedules, exports and course-specific scripts live in a separate
  private workspace whose path is set by `COURSEWRIGHT_WORKSPACE`
  (`docs/workspace.md`).  The ignored `workspace/` folder here is
  only a safety net.  Contact details, policy text, calendars and
  template names come from configuration or that workspace.
- **Quality rubrics.**  Quality Matters text is copyrighted and may
  not be copied without written permission, so no QM wording ships
  here.  `design/standards` loads a rubric file instead:
  - **Bundled default:** OSCQR (SUNY Online Course Quality Review),
    50 standards, CC BY 4.0, with attribution to SUNY Online.
  - **QM by reference:** standard numbers only, each linking to QM's
    own page: no text, section names or point values.  A subscribing
    institution can keep full QM text as `rubrics/qm-he-7.toml` in its
    private workspace, which overrides the bundled file.
  - `tests/test_rubric.py` fails if any text is added to the QM file.

## Where the code came from

Coursewright merges two earlier private projects: discussorator,
which became `ta` and most of `core` and `ui`, and COURSE_BUILDER,
which became `design`.  The move was done as a behaviour-preserving
refactor (rule 3.5); `docs/PORTING.md` describes the method.  Course
materials, schedules, session notes and course-specific scripts from
those projects were deliberately left behind.
