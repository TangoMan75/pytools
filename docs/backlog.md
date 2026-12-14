# backlog.py

Import dated markdown backlog files into a SQLite database, query tasks
through a CLI or HTTP JSON API, and export every stored task to its own
markdown file.

## Requirements

- Python 3.10+
- PyYAML and Flask (`pip install -r requirements.txt`)

## Usage

```text
python3 backlog.py import SOURCE [--database PATH] [--dry-run] [--quiet]
python3 backlog.py export DESTINATION [--database PATH] [--dry-run] [--quiet]
python3 backlog.py list [FILTERS] [--order-by FIELD] [--direction asc|desc] [--md]
python3 backlog.py serve [--host HOST] [--port PORT] [--database PATH]
```

All commands accept `--verbose`/`-v`, `--quiet`, `--log`, and `--completion`.

## Commands

### `import SOURCE`

Recursively walks `SOURCE` (a file or folder), parses every dated markdown file
named `YYYY-MM-DD.md` or `YYYY-MM-DD_title.md`, and inserts or updates its tasks
in SQLite. When the filename has no title, the list/title slug defaults to
`default`.

- `--database`: SQLite database path (default:
  `~/.local/share/backlog/backlog.db`).
- `--recursive`: accepted for CLI compatibility; folder traversal is always
  recursive.
- `--include` / `--exclude`: glob filters applied while walking paths.
- `--dry-run`: parses and validates files without creating or modifying the
  database.

Re-importing the same files updates existing rows instead of creating
duplicates because task and task-list identifiers are deterministic.

### `export DESTINATION`

Writes one markdown file per task to `DESTINATION`. The destination can also be
passed with `--output`.

- `--database`: SQLite database path (default:
  `~/.local/share/backlog/backlog.db`).
- `--dry-run`: reports the files that would be created without writing them.

### `list`

Lists tasks from SQLite as JSON by default, or Markdown with `--md`.

Filters:

- `--task-list`: task-list title (case-insensitive) or `google_id`.
- `--created`, `--updated`, `--due`: exact date (`YYYY-MM-DD`, or an ISO
  timestamp whose date part is used).
- `--created-from` / `--created-to`, `--updated-from` / `--updated-to`,
  `--due-from` / `--due-to`: inclusive date ranges.
- `--tag` / `--tags`: tag filter, repeatable; every supplied tag must match.
- `--title`: partial, case-insensitive title match (`%` and `_` are literal).
- `--status`: `needsAction` or `completed`.

Ordering:

- `--order-by`: `position`, `date`, `alphabetical`, `created`, `updated`,
  `due`, `task_list`, or `id` (default: `date`).
- `--direction`: `asc` or `desc` (default: `asc`).

Example:

```bash
python3 backlog.py list --task-list Work --tags task,report \
  --due-from 2026-12-01 --order-by position --direction desc --md
```

## Public API

Import `backlog.py` as a module (or load it by path) and query tasks with the
module-level `list_tasks()` helper or `BacklogDatabase.list_tasks()`. Both
return `Task` entities with their `task_list`, `links`, and `tags` populated.

```python
import backlog

tasks = backlog.list_tasks(
    path="~/.local/share/backlog/backlog.db",
    task_list="Work",
    tags=["task", "report"],
    title="weekly",
    created_from="2026-12-01",
    updated_to="2026-12-31",
    due="2026-12-15",
    status="needsAction",
    order_by="position",
    direction="desc",
)
```

Or keep a connection open:

```python
with backlog.open_database(path="~/.local/share/backlog/backlog.db") as database:
    tasks = database.list_tasks(task_list="Work", order_by="alphabetical", direction="asc")
    payload = [task.to_dict() for task in tasks]
```

`list_tasks()` arguments:

- `task_list` / `task_list_id`: filter by list title or `google_id`, or local id.
- `created`, `updated`, `due`: exact date filter.
- `created_from`, `created_to`, `updated_from`, `updated_to`, `due_from`,
  `due_to`: inclusive date bounds.
- `tags`: string or list; all tags must match (`#` prefix optional).
- `title`: partial, case-insensitive title match.
- `status`: exact status match.
- `order_by`: `position`, `date`, `alphabetical` (aliases `title` / `alpha`),
  `created`, `updated`, `due`, `task_list`, or `id`.
- `direction`: `asc` or `desc`; null values sort last.

Invalid dates, order fields, or directions raise `ValueError`.

### `serve`

Starts a threaded Flask application exposing task queries and edits as JSON.

- `--database`: SQLite database path (default:
  `~/.local/share/backlog/backlog.db`).
- `--host`: bind host (default: `127.0.0.1`).
- `--port`: bind port (default: `8000`).

Endpoints (all available under both `/tasks` and `/api/tasks`):

- `GET /tasks` — return a JSON array of task dictionaries with the same shape
  as `list`. Query parameters mirror the `list` filters and ordering:
  - `task_list`, `task_list_id`
  - `created`, `updated`, `due`
  - `created_from` / `created_to`, `updated_from` / `updated_to`,
    `due_from` / `due_to`
  - `tag` or `tags` (repeatable; every tag must match)
  - `title` (partial, case-insensitive)
  - `status`
  - `order_by`: `position`, `date`, `alphabetical`, `created`, `updated`,
    `due`, `task_list`, or `id`
  - `direction`: `asc` or `desc`
- `POST /tasks` — create a task from a JSON object and return it with HTTP
  `201`. `title` is required. `task_list` accepts a title string or an object
  with `title` / `google_id` (defaults to `Inbox`). `tags` accepts a string or
  list, and `links` accepts a list of `{description, link, type}` objects.
  Missing `google_id`, `self_link`, `created`, `updated`, and `date` values
  are generated automatically.
- `GET /tasks/<id>` — return one task dictionary, or `404` with
  `{"error": "task not found"}`.
- `PUT /tasks/<id>` and `PATCH /tasks/<id>` — partially update an existing
  task with a JSON object and return the updated dictionary. Omitted fields
  are preserved; `updated` is refreshed unless supplied explicitly.
- `DELETE /tasks/<id>` — delete a task and return HTTP `204`, or `404` if it
  does not exist.

Supported task fields: `google_id`, `title`, `notes`, `status`, `kind`,
`etag`, `position`, `due`, `completed`, `deleted`, `hidden`, `created`,
`updated`, `self_link`, `web_view_link`, `date`, `task_list`, `links`, `tags`.

Example:

```bash
python3 backlog.py serve --port 8000
curl "http://127.0.0.1:8000/tasks?task_list=Work&tags=task&order_by=position&direction=desc"
curl -X POST "http://127.0.0.1:8000/tasks" \
  -H "Content-Type: application/json" \
  -d '{"title": "Book flights", "task_list": "Work", "tags": ["travel"]}'
curl -X PATCH "http://127.0.0.1:8000/tasks/1" \
  -H "Content-Type: application/json" \
  -d '{"status": "completed", "tags": ["travel", "done"]}'
curl -X DELETE "http://127.0.0.1:8000/tasks/1"
```

Responses use `Content-Type: application/json`. Invalid query parameters or
JSON payloads return HTTP `400` with `{"error": "..."}`, missing tasks return
`404`, unknown paths return `404`, conflicting identifiers return `409`, and
unsupported methods return `405`.

## Markdown formats

### Simple backlog file

```markdown
# 2026-12-14_todo

## Todo: Something

#task #todo

Do the thing.
```

- The filename supplies the date (`2026-12-14`) and default task-list title
  (`todo`).
- Each H2 section is one task. Its title is the heading text, and the hashtags
  on the tag line become its tags.
- Any remaining body text becomes the task notes.

### YAML front matter file

Exported files and Google Tasks style files use the Task front matter schema
with snake_case keys:

```markdown
---
google_id: "MTc0NTgzNzI1MDAwMDAwMDAwMDE"
title: "Prepare weekly report"
status: needsAction
kind: tasks#task
etag: null
position: "00000000000000000003"
due: "2026-12-15T00:00:00Z"
completed: null
deleted: false
hidden: false
created: "2026-12-14T10:30:00Z"
updated: "2026-12-14T10:30:00Z"
self_link: "https://www.googleapis.com/tasks/v1/lists/MTc0NTgzNzI1MDAwMDAwMDAwMDA/tasks/MTc0NTgzNzI1MDAwMDAwMDAwMDE"
web_view_link: null
task_list:
  google_id: "MTc0NTgzNzI1MDAwMDAwMDAwMDA"
  title: "My Tasks"
links:
  - description: "Project dashboard"
    link: "https://example.com/dashboard"
    type: generic
---

# 2026-12-14_my-tasks (My Tasks)

## Prepare weekly report (My Tasks)

#example-tag #task #todo

Gather metrics from the dashboard and summarize the blockers for the Monday meeting.
```

Notes live in the markdown body. `position` is stored as text so leading zeros
are preserved. Timestamps are ISO-8601 / RFC 3339 strings.

## SQLite schema

The database mirrors the GTasks `TaskList`, `Task`, and `Link` entities using
snake_case columns, plus a `task_tag` table and a `task.date` backlog date.

- `task_list`: `id`, `google_id`, `title`, `kind`, `etag`, `updated`,
  `self_link`.
- `task`: `id`, `task_list_id`, `google_id`, `title`, `notes`, `status`, `kind`,
  `etag`, `position`, `due`, `completed`, `deleted`, `hidden`, `created`,
  `updated`, `self_link`, `web_view_link`, `date`.
- `link`: `id`, `task_id`, `description`, `link`, `type`.
- `task_tag`: `task_id`, `tag`, `position`.

Foreign keys cascade deletes from tasks to links and tags.

## Exported filenames

Each task is written as:

```text
{task.date}_{task_list.title-kebab}_{task.title-kebab}{_N}.md
```

Example: `2026-12-14_my-tasks_prepare-weekly-report.md`. Duplicate names within
the same export get `_1`, `_2`, and so on. Kebab-case lowercases the title and
replaces runs of non-alphanumeric characters with hyphens.

## Exit codes

- `0`: success.
- `1`: runtime error (missing source, missing database, invalid input).
- `2`: invalid command-line usage.
