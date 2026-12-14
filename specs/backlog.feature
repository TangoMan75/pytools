Feature: Backlog task import and export
  As a user managing dated markdown backlog files
  I want to import tasks into SQLite and export them as markdown
  So that I can round-trip tasks between markdown and a queryable database.

  Background:
    Given a Python script "backlog.py"
    And a SQLite database "backlog.db"

  Scenario: Import a simple dated backlog file
    Given a file "2026-12-14_todo.md" contains:
      """
      # 2026-12-14_todo

      ## Todo: Something

      #task #todo

      Do the thing.
      """
    When backlog.py imports the source folder into "backlog.db"
    Then the database contains one task titled "Todo: Something"
    And the task date is "2026-12-14"
    And the task list title is "todo"
    And the task has tags "task" and "todo"
    And the task notes are "Do the thing."

  Scenario: Import a date-only backlog file
    Given a file "2026-11-10.md" contains:
      """
      # 2026-11-10

      ## Task without filename title
      """
    When backlog.py imports the source folder into "backlog.db"
    Then the database contains one task titled "Task without filename title"
    And the task date is "2026-11-10"
    And the task list title is "default"

  Scenario: Import source folders recursively
    Given a dated backlog file is in a nested folder under the source folder
    When backlog.py imports the source folder into "backlog.db"
    Then the nested backlog file is imported

  Scenario: Import YAML front matter tasks
    Given a front matter backlog file for "Prepare weekly report" in list "My Tasks"
    And the front matter has a link "https://example.com/dashboard"
    When backlog.py imports the source folder into "backlog.db"
    Then the task keeps its "google_id", "status", "kind", "position", "due", and "self_link"
    And the task list "My Tasks" is stored with its "google_id"
    And the task link is stored with its description and type

  Scenario: Re-importing the same backlog files is idempotent
    Given the same backlog file is imported twice into "backlog.db"
    Then the database still contains one copy of each task

  Scenario: Export tasks with the canonical filename pattern
    Given the database contains a task "Prepare weekly report" in list "My Tasks" dated "2026-12-14"
    When backlog.py exports the database to a destination folder
    Then a file named "2026-12-14_my-tasks_prepare-weekly-report.md" is created
    And the file contains YAML front matter matching the Task schema
    And the file contains the task tags and notes in the markdown body

  Scenario: Export duplicate task names with a numeric suffix
    Given the database contains two tasks with the same date, task list, and title
    When backlog.py exports the database to a destination folder
    Then the files are named "<base>.md" and "<base>_1.md"

  Scenario: Exported markdown can be imported again
    Given tasks are exported from "backlog.db" to a folder
    When that folder is imported into a new database
    Then the exported tasks, tags, notes, and links are restored

  Scenario: Query tasks through the public API
    Given the database contains tasks across multiple lists, dates, and tags
    When backlog.list_tasks is called with a task_list or partial title filter
    Then only matching tasks are returned
    And results include their task list, links, and tags

  Scenario: Filter tasks by dates and tags
    Given the database contains tasks with creation, update, and due dates
    When backlog.list_tasks is called with created, updated, or due dates
    Then date filters match the date part and support inclusive ranges
    And tag filters require every supplied tag

  Scenario: Order task query results
    When backlog.list_tasks is called with "--order-by position --direction desc"
    Then tasks are ordered by position descending with null positions last
    And order_by date orders by backlog date
    And order_by alphabetical orders case-insensitively by title

  Scenario: List tasks from the command line
    When backlog.py list is run with "--task-list Work --order-by position --md"
    Then the command prints a markdown listing of matching tasks
    And the default output is a JSON array of task dictionaries

  Scenario: Serve task queries over HTTP as JSON
    Given the database contains tasks across multiple lists, dates, and tags
    When backlog.py serve is started on a host and port using the Flask app
    And a client sends GET "/tasks?task_list=Work&tags=task&order_by=position&direction=desc"
    Then the server responds with HTTP 200 and JSON task dictionaries
    And tasks match the supplied filters and ordering
    And GET "/api/tasks" returns the same task dictionaries

  Scenario: Create, update, and delete tasks over HTTP
    Given the database contains tasks across multiple lists, dates, and tags
    When a client sends POST "/tasks" with a JSON title and task_list
    Then the server responds with HTTP 201 and the created task
    When a client sends PATCH "/tasks/<id>" with updated fields
    Then the server responds with HTTP 200 and preserves omitted fields
    When a client sends DELETE "/tasks/<id>"
    Then the server responds with HTTP 204 and the task is gone

  Scenario: Serve rejects invalid query parameters and payloads
    When a client sends GET "/tasks?order_by=bogus"
    Then the server responds with HTTP 400 and a JSON error message
    When a client sends POST "/tasks" with invalid JSON or unknown fields
    Then the server responds with HTTP 400 and a JSON error message
    And updating or deleting an unknown task returns HTTP 404
    And unknown paths return HTTP 404
    And unsupported HTTP methods return HTTP 405

  Scenario: Dry-run modes do not modify files
    When backlog.py import or export is run with "--dry-run"
    Then no database or markdown files are created or modified

  Scenario: Quiet mode suppresses non-error output
    When backlog.py is run with "--quiet"
    Then runtime errors are still printed to stderr
    And non-error output is suppressed
