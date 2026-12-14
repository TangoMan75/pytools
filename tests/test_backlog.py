#!/usr/bin/env python3
"""Tests for backlog module."""

import importlib.util
import io
import json
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

_SPEC = importlib.util.spec_from_file_location(
    "backlog", Path(__file__).parents[1] / "backlog.py"
)
backlog = importlib.util.module_from_spec(_SPEC)
sys.modules["backlog"] = backlog
_SPEC.loader.exec_module(backlog)

FIXTURES = Path(__file__).parent / "fixtures" / "backlog"


class TemporaryDirectoryTest(unittest.TestCase):
    """Base class providing an isolated working directory."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp_dir)


class TestSlug(TemporaryDirectoryTest):
    """Tests for Slug.kebab."""

    def test_kebab_conversion(self):
        """Spaces become hyphens and letters are lowercased."""
        self.assertEqual(backlog.Slug.kebab("My Tasks"), "my-tasks")
        self.assertEqual(backlog.Slug.kebab("Prepare weekly report"), "prepare-weekly-report")

    def test_strips_punctuation_and_accents(self):
        """Accents and punctuation are normalized away."""
        self.assertEqual(backlog.Slug.kebab("Résumé: Élève & Co!"), "resume-eleve-co")
        self.assertEqual(backlog.Slug.kebab("  --Work--  "), "work")

    def test_empty_values(self):
        """Empty or missing titles produce empty slugs."""
        self.assertEqual(backlog.Slug.kebab(""), "")
        self.assertEqual(backlog.Slug.kebab(None), "")


class TestMarkdownParser(TemporaryDirectoryTest):
    """Tests for MarkdownParser."""

    def test_parse_filename(self):
        """A dated backlog filename yields its date and title slug."""
        parsed = backlog.MarkdownParser.parse_filename(filename="2026-12-14_todo.md")
        self.assertEqual(parsed, {"date": "2026-12-14", "slug": "todo"})
        parsed = backlog.MarkdownParser.parse_filename(filename="2026-12-14.md")
        self.assertEqual(parsed, {"date": "2026-12-14", "slug": "default"})
        self.assertIsNone(backlog.MarkdownParser.parse_filename(filename="notes.md"))
        self.assertIsNone(backlog.MarkdownParser.parse_filename(filename="2026-13-45_todo.md"))

    def test_split_front_matter(self):
        """YAML front matter is loaded and removed from the body."""
        content = FIXTURES.joinpath(
            "2026-12-14_my-tasks_prepare-weekly-report.md"
        ).read_text(encoding="utf-8")
        front_matter, body = backlog.MarkdownParser.split_front_matter(content=content)
        self.assertEqual(front_matter["google_id"], "MTc0NTgzNzI1MDAwMDAwMDAwMDE")
        self.assertEqual(front_matter["task_list"]["title"], "My Tasks")
        self.assertTrue(body.startswith("# 2026-12-14_my-tasks"))

    def test_split_front_matter_without_front_matter(self):
        """Markdown without front matter is returned untouched."""
        content = "# 2026-12-14_todo\n\n## Task\n"
        front_matter, body = backlog.MarkdownParser.split_front_matter(content=content)
        self.assertIsNone(front_matter)
        self.assertEqual(body, content)

    def test_split_h2_ignores_code_fences(self):
        """H2 headings inside code fences are preserved as notes."""
        content = (
            "## First\nBody one.\n```\n## Not a section\n```\n"
            "## Second\nBody two."
        )
        sections = backlog.MarkdownParser.split_h2(content=content)
        self.assertEqual([section["title"] for section in sections], ["First", "Second"])
        self.assertIn("## Not a section", sections[0]["body"])

    def test_extract_tags_and_notes(self):
        """Hashtags are extracted and removed from the remaining notes."""
        tags, notes = backlog.MarkdownParser.extract_tags_and_notes(
            body="#task #todo\n\nDo the thing."
        )
        self.assertEqual(tags, ["task", "todo"])
        self.assertEqual(notes, "Do the thing.")

    def test_derive_list_title(self):
        """The list title comes from the H1 annotation or filename slug."""
        self.assertEqual(
            backlog.MarkdownParser.derive_list_title(
                filename_slug="my-tasks_prepare-weekly-report",
                h1="2026-12-14_my-tasks (My Tasks)",
            ),
            "My Tasks",
        )
        self.assertEqual(
            backlog.MarkdownParser.derive_list_title(
                filename_slug="todo",
                h1="2026-12-14_todo",
            ),
            "todo",
        )


class TestImport(TemporaryDirectoryTest):
    """Tests for importing backlog markdown files into SQLite."""

    def run_app(self, argv):
        """Run BacklogApp with captured streams and return (rc, stdout, stderr)."""
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = backlog.BacklogApp().run(argv)
        return rc, out.getvalue(), err.getvalue()

    def copy_fixture(self, *, name, target):
        """Copy a backlog fixture into a target path."""
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / name, target)
        return target

    def test_import_recursively_populates_schema(self):
        """Nested backlog files populate task_list, task, link, and task_tag."""
        source = self.temp_dir / "source"
        self.copy_fixture(name="2026-12-14_todo.md", target=source / "2026-12-14_todo.md")
        self.copy_fixture(
            name="2026-12-14_my-tasks_prepare-weekly-report.md",
            target=source / "nested" / "2026-12-14_my-tasks_prepare-weekly-report.md",
        )
        database_path = self.temp_dir / "data" / "backlog.db"

        rc, _, _ = self.run_app([
            "import", str(source), "--database", str(database_path), "--quiet",
        ])
        self.assertEqual(rc, 0)
        self.assertTrue(database_path.exists())

        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        try:
            task_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(task)")
            }
            for column in (
                "google_id", "title", "notes", "status", "kind", "etag",
                "position", "due", "completed", "deleted", "hidden", "created",
                "updated", "self_link", "web_view_link", "task_list_id", "date",
            ):
                self.assertIn(column, task_columns)

            tasks = connection.execute(
                "SELECT * FROM task ORDER BY title"
            ).fetchall()
            self.assertEqual(len(tasks), 2)
            weekly = next(task for task in tasks if task["title"] == "Prepare weekly report")
            self.assertEqual(weekly["google_id"], "MTc0NTgzNzI1MDAwMDAwMDAwMDE")
            self.assertEqual(weekly["status"], "needsAction")
            self.assertEqual(weekly["kind"], "tasks#task")
            self.assertEqual(weekly["position"], "00000000000000000003")
            self.assertEqual(weekly["due"], "2026-12-15T00:00:00Z")
            self.assertEqual(weekly["self_link"], "https://www.googleapis.com/tasks/v1/lists/MTc0NTgzNzI1MDAwMDAwMDAwMDA/tasks/MTc0NTgzNzI1MDAwMDAwMDAwMDE")
            self.assertEqual(weekly["date"], "2026-12-14")
            self.assertIn("Gather metrics", weekly["notes"])

            simple = next(task for task in tasks if task["title"] == "Todo: Something")
            self.assertEqual(simple["date"], "2026-12-14")
            self.assertEqual(simple["notes"], "Do the thing.")
            self.assertTrue(simple["google_id"].startswith("local-"))

            links = connection.execute("SELECT * FROM link").fetchall()
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0]["description"], "Project dashboard")
            self.assertEqual(links[0]["link"], "https://example.com/dashboard")
            self.assertEqual(links[0]["type"], "generic")

            tags = {
                row["tag"] for row in connection.execute("SELECT tag FROM task_tag")
            }
            self.assertEqual(tags, {"example-tag", "task", "todo"})
            lists = connection.execute("SELECT title FROM task_list").fetchall()
            self.assertEqual({row["title"] for row in lists}, {"My Tasks", "todo"})
        finally:
            connection.close()

    def test_reimport_is_idempotent(self):
        """Importing the same files twice updates instead of duplicating."""
        source = self.temp_dir / "source"
        self.copy_fixture(name="2026-12-14_todo.md", target=source / "2026-12-14_todo.md")
        database_path = self.temp_dir / "backlog.db"
        argv = ["import", str(source), "--database", str(database_path), "--quiet"]
        self.assertEqual(self.run_app(argv)[0], 0)
        self.assertEqual(self.run_app(argv)[0], 0)
        connection = sqlite3.connect(database_path)
        try:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM task").fetchone()[0], 1)
        finally:
            connection.close()

    def test_dry_run_does_not_create_database(self):
        """Dry-run parses files without creating the database."""
        source = self.temp_dir / "source"
        self.copy_fixture(name="2026-12-14_todo.md", target=source / "2026-12-14_todo.md")
        database_path = self.temp_dir / "missing" / "backlog.db"
        rc, _, _ = self.run_app([
            "import", str(source), "--database", str(database_path), "--dry-run", "--quiet",
        ])
        self.assertEqual(rc, 0)
        self.assertFalse(database_path.exists())

    def test_missing_source_returns_1(self):
        """A missing source folder reports an error and returns 1."""
        rc, _, err = self.run_app([
            "import", str(self.temp_dir / "nope"),
            "--database", str(self.temp_dir / "backlog.db"),
            "--quiet",
        ])
        self.assertEqual(rc, 1)
        self.assertIn("input path not found", err)

    def test_import_date_only_filename_uses_default_list(self):
        """A dated file without a title is imported into the default list."""
        source = self.temp_dir / "source"
        source.mkdir()
        (source / "2026-11-10.md").write_text(
            "# 2026-11-10\n\n## Task without filename title\n",
            encoding="utf-8",
        )
        database_path = self.temp_dir / "backlog.db"
        rc, _, _ = self.run_app([
            "import", str(source), "--database", str(database_path), "--quiet",
        ])
        self.assertEqual(rc, 0)
        connection = sqlite3.connect(database_path)
        connection.row_factory = sqlite3.Row
        try:
            task = connection.execute("SELECT * FROM task").fetchone()
            self.assertIsNotNone(task)
            self.assertEqual(task["title"], "Task without filename title")
            self.assertEqual(task["date"], "2026-11-10")
            task_list = connection.execute("SELECT title FROM task_list").fetchone()
            self.assertEqual(task_list["title"], "default")
        finally:
            connection.close()

    def test_skips_unrelated_files(self):
        """Markdown files without a dated name are skipped."""
        source = self.temp_dir / "source"
        source.mkdir()
        (source / "notes.md").write_text("# Notes\n", encoding="utf-8")
        database_path = self.temp_dir / "backlog.db"
        rc, _, _ = self.run_app([
            "import", str(source), "--database", str(database_path), "--quiet",
        ])
        self.assertEqual(rc, 0)
        connection = sqlite3.connect(database_path)
        try:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM task").fetchone()[0], 0)
        finally:
            connection.close()


class TestExport(TemporaryDirectoryTest):
    """Tests for exporting SQLite tasks to markdown files."""

    def run_app(self, argv):
        """Run BacklogApp with captured streams and return (rc, stdout, stderr)."""
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = backlog.BacklogApp().run(argv)
        return rc, out.getvalue(), err.getvalue()

    def prepare_database(self):
        """Import fixtures and return the database path."""
        source = self.temp_dir / "source"
        source.mkdir()
        for fixture in FIXTURES.glob("*.md"):
            shutil.copy(fixture, source / fixture.name)
        database_path = self.temp_dir / "backlog.db"
        rc, _, _ = self.run_app([
            "import", str(source), "--database", str(database_path), "--quiet",
        ])
        self.assertEqual(rc, 0)
        return database_path

    def test_export_creates_one_file_per_task(self):
        """Export writes front-matter markdown using the required filename pattern."""
        database_path = self.prepare_database()
        output = self.temp_dir / "output"
        rc, _, _ = self.run_app([
            "export", str(output), "--database", str(database_path), "--quiet",
        ])
        self.assertEqual(rc, 0)
        filenames = sorted(path.name for path in output.glob("*.md"))
        self.assertEqual(filenames, [
            "2026-12-14_my-tasks_prepare-weekly-report.md",
            "2026-12-14_todo_todo-something.md",
        ])

        import yaml
        content = (output / "2026-12-14_my-tasks_prepare-weekly-report.md").read_text(
            encoding="utf-8"
        )
        front_matter, body = backlog.MarkdownParser.split_front_matter(content=content)
        for required in ("google_id", "title", "status", "kind", "updated", "self_link"):
            self.assertIn(required, front_matter)
        self.assertEqual(front_matter["google_id"], "MTc0NTgzNzI1MDAwMDAwMDAwMDE")
        self.assertEqual(front_matter["position"], "00000000000000000003")
        self.assertEqual(front_matter["task_list"]["title"], "My Tasks")
        self.assertEqual(front_matter["links"][0]["link"], "https://example.com/dashboard")
        self.assertIsNone(yaml.safe_load("completed: null")["completed"])
        self.assertIn("# 2026-12-14_my-tasks (My Tasks)", body)
        self.assertIn("## Prepare weekly report (My Tasks)", body)
        self.assertIn("#example-tag #task #todo", body)
        self.assertIn("Gather metrics", body)

    def test_duplicate_names_get_integer_suffix(self):
        """Two tasks with the same date, list, and title get _1 suffixed."""
        source = self.temp_dir / "source"
        source.mkdir()
        (source / "2026-12-14_todo.md").write_text(
            "# 2026-12-14_todo\n\n## Same Task\n\n#task\n\nFirst.\n\n"
            "## Same Task\n\n#task\n\nSecond.\n",
            encoding="utf-8",
        )
        database_path = self.temp_dir / "backlog.db"
        self.assertEqual(self.run_app([
            "import", str(source), "--database", str(database_path), "--quiet",
        ])[0], 0)
        output = self.temp_dir / "output"
        self.assertEqual(self.run_app([
            "export", str(output), "--database", str(database_path), "--quiet",
        ])[0], 0)
        self.assertEqual(sorted(path.name for path in output.glob("*.md")), [
            "2026-12-14_todo_same-task.md",
            "2026-12-14_todo_same-task_1.md",
        ])

    def test_export_accepts_output_option(self):
        """The export destination can be supplied with --output."""
        database_path = self.prepare_database()
        output = self.temp_dir / "output-option"
        rc, _, _ = self.run_app([
            "export", "--output", str(output), "--database", str(database_path), "--quiet",
        ])
        self.assertEqual(rc, 0)
        self.assertEqual(len(list(output.glob("*.md"))), 2)

    def test_export_dry_run_creates_nothing(self):
        """Dry-run export reports without writing files."""
        database_path = self.prepare_database()
        output = self.temp_dir / "output"
        rc, _, _ = self.run_app([
            "export", str(output), "--database", str(database_path),
            "--dry-run", "--quiet",
        ])
        self.assertEqual(rc, 0)
        self.assertFalse(output.exists())

    def test_missing_database_returns_1(self):
        """Exporting from a missing database reports an error and returns 1."""
        rc, _, err = self.run_app([
            "export", str(self.temp_dir / "output"),
            "--database", str(self.temp_dir / "missing.db"), "--quiet",
        ])
        self.assertEqual(rc, 1)
        self.assertIn("database not found", err)

    def test_roundtrip_export_then_import(self):
        """Exported markdown can be re-imported into an equivalent database."""
        database_path = self.prepare_database()
        output = self.temp_dir / "output"
        self.assertEqual(self.run_app([
            "export", str(output), "--database", str(database_path), "--quiet",
        ])[0], 0)
        roundtrip_db = self.temp_dir / "roundtrip.db"
        self.assertEqual(self.run_app([
            "import", str(output), "--database", str(roundtrip_db), "--quiet",
        ])[0], 0)
        connection = sqlite3.connect(roundtrip_db)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(
                "SELECT * FROM task ORDER BY title"
            ).fetchall()
            self.assertEqual(len(rows), 2)
            weekly = next(row for row in rows if row["title"] == "Prepare weekly report")
            self.assertEqual(weekly["google_id"], "MTc0NTgzNzI1MDAwMDAwMDAwMDE")
            self.assertEqual(weekly["position"], "00000000000000000003")
            self.assertEqual(weekly["notes"], "Gather metrics from the dashboard and summarize the blockers for the Monday meeting.")
            self.assertEqual(
                connection.execute("SELECT description FROM link").fetchone()["description"],
                "Project dashboard",
            )
            tags = {
                row["tag"] for row in connection.execute("SELECT tag FROM task_tag")
            }
            self.assertEqual(tags, {"example-tag", "task", "todo"})
        finally:
            connection.close()


class TestQueryAPI(TemporaryDirectoryTest):
    """Tests for filtering and ordering tasks through the public API."""

    def setUp(self):
        super().setUp()
        self.database_path = self.temp_dir / "backlog.db"
        database = backlog.BacklogDatabase(path=self.database_path).open()
        try:
            self._seed(database=database)
        finally:
            database.close()

    @staticmethod
    def _task(
        *,
        task_list,
        google_id,
        title,
        date,
        position,
        created,
        updated,
        due=None,
        tags=None,
        status="needsAction",
    ):
        """Build a task for query tests."""
        return backlog.Task(
            google_id=google_id,
            title=title,
            notes=f"Notes for {title}",
            status=status,
            kind="tasks#task",
            position=position,
            due=due,
            deleted=False,
            hidden=False,
            created=created,
            updated=updated,
            self_link=f"https://example.com/tasks/{google_id}",
            date=date,
            task_list=task_list,
            tags=tags or [],
        )

    def _seed(self, *, database):
        """Insert tasks across lists, dates, tags, and positions."""
        work = backlog.TaskList(
            google_id="list-work",
            title="Work",
            updated="2026-12-14T10:00:00Z",
            self_link="https://example.com/lists/work",
        )
        personal = backlog.TaskList(
            google_id="list-personal",
            title="Personal",
            updated="2026-12-14T10:00:00Z",
            self_link="https://example.com/lists/personal",
        )
        rows = [
            self._task(
                task_list=work,
                google_id="task-write",
                title="Write report",
                date="2026-12-12",
                position="00000000000000000002",
                created="2026-12-12T10:30:00Z",
                updated="2026-12-15T08:00:00Z",
                due="2026-12-16T00:00:00Z",
                tags=["task", "report"],
            ),
            self._task(
                task_list=work,
                google_id="task-alpha",
                title="Alpha plan",
                date="2026-12-13",
                position="00000000000000000001",
                created="2026-12-13T09:00:00Z",
                updated="2026-12-13T09:00:00Z",
                due="2026-12-20T00:00:00Z",
                tags=["task"],
            ),
            self._task(
                task_list=personal,
                google_id="task-buy",
                title="Buy milk",
                date="2026-12-14",
                position="00000000000000000003",
                created="2026-12-14T07:00:00Z",
                updated="2026-12-14T07:00:00Z",
                due=None,
                tags=["home", "task"],
                status="completed",
            ),
            self._task(
                task_list=personal,
                google_id="task-call",
                title="Call 100% friend",
                date="2026-12-10",
                position=None,
                created="2026-12-10T08:00:00Z",
                updated="2026-12-10T08:00:00Z",
                due="2026-12-17T00:00:00Z",
                tags=["home"],
            ),
        ]
        for task in rows:
            database.upsert_task(task=task)

    def query(self, **kwargs):
        """Run the module-level list_tasks API."""
        return backlog.list_tasks(path=self.database_path, **kwargs)

    def titles(self, **kwargs):
        """Return titles for a query."""
        return [task.title for task in self.query(**kwargs)]

    def test_filter_by_task_list_title_and_google_id(self):
        """Tasks can be filtered by list title or list google_id."""
        self.assertEqual(
            self.titles(task_list="work"),
            ["Write report", "Alpha plan"],
        )
        self.assertEqual(
            self.titles(task_list="list-personal", order_by="alphabetical"),
            ["Buy milk", "Call 100% friend"],
        )
        self.assertEqual(
            self.titles(task_list="WORK", order_by="alphabetical"),
            ["Alpha plan", "Write report"],
        )

    def test_filter_by_created_updated_and_due_dates(self):
        """Date filters match the date part and support inclusive ranges."""
        self.assertEqual(self.titles(created="2026-12-14"), ["Buy milk"])
        self.assertEqual(
            self.titles(created_from="2026-12-13", created_to="2026-12-14", order_by="alphabetical"),
            ["Alpha plan", "Buy milk"],
        )
        self.assertEqual(self.titles(updated="2026-12-15"), ["Write report"])
        self.assertEqual(
            self.titles(updated_from="2026-12-14", updated_to="2026-12-15", order_by="date"),
            ["Write report", "Buy milk"],
        )
        self.assertEqual(self.titles(due="2026-12-16"), ["Write report"])
        self.assertEqual(
            self.titles(due_from="2026-12-16", due_to="2026-12-17", order_by="alphabetical"),
            ["Call 100% friend", "Write report"],
        )

    def test_filter_by_tags_requires_all_tags(self):
        """Tag filters use AND semantics and accept hashes or strings."""
        self.assertEqual(
            self.titles(tags=["task"], order_by="alphabetical"),
            ["Alpha plan", "Buy milk", "Write report"],
        )
        self.assertEqual(self.titles(tags=["task", "report"]), ["Write report"])
        self.assertEqual(self.titles(tags="#home task"), ["Buy milk"])
        self.assertEqual(self.titles(tags="home, report"), [])

    def test_filter_by_partial_title_escapes_wildcards(self):
        """Partial title matching is case-insensitive and treats % literally."""
        self.assertEqual(self.titles(title="REPORT"), ["Write report"])
        self.assertEqual(self.titles(title="%"), ["Call 100% friend"])
        self.assertEqual(self.titles(title="milk"), ["Buy milk"])

    def test_filter_by_status_and_combine_filters(self):
        """Status and combined filters narrow results together."""
        self.assertEqual(self.titles(status="completed"), ["Buy milk"])
        self.assertEqual(
            self.titles(task_list="work", tags=["task"], title="plan"),
            ["Alpha plan"],
        )

    def test_order_by_position_asc_and_desc(self):
        """Position ordering is zero-padded text order with nulls last."""
        self.assertEqual(
            self.titles(order_by="position", direction="asc"),
            ["Alpha plan", "Write report", "Buy milk", "Call 100% friend"],
        )
        self.assertEqual(
            self.titles(order_by="position", direction="desc"),
            ["Buy milk", "Write report", "Alpha plan", "Call 100% friend"],
        )

    def test_order_by_date_asc_and_desc(self):
        """Date ordering follows the backlog date."""
        self.assertEqual(
            self.titles(order_by="date", direction="asc"),
            ["Call 100% friend", "Write report", "Alpha plan", "Buy milk"],
        )
        self.assertEqual(
            self.titles(order_by="date", direction="desc"),
            ["Buy milk", "Alpha plan", "Write report", "Call 100% friend"],
        )

    def test_order_by_alphabetical_asc_and_desc(self):
        """Alphabetical ordering is case-insensitive on task title."""
        self.assertEqual(
            self.titles(order_by="alphabetical", direction="asc"),
            ["Alpha plan", "Buy milk", "Call 100% friend", "Write report"],
        )
        self.assertEqual(
            self.titles(order_by="alphabetical", direction="desc"),
            ["Write report", "Call 100% friend", "Buy milk", "Alpha plan"],
        )
        self.assertEqual(
            self.titles(order_by="title", direction="asc"),
            ["Alpha plan", "Buy milk", "Call 100% friend", "Write report"],
        )

    def test_invalid_query_options_raise_value_error(self):
        """Invalid dates, ordering fields, and directions are rejected."""
        with self.assertRaises(ValueError):
            self.query(created="not-a-date")
        with self.assertRaises(ValueError):
            self.query(order_by="unknown")
        with self.assertRaises(ValueError):
            self.query(direction="sideways")
        with self.assertRaises(ValueError):
            self.query(created_from="2026-12-14", created_to="2026-12-10")

    def test_result_entities_serialize_with_relations(self):
        """Query results expose task_list, links, tags, and to_dict()."""
        tasks = self.query(title="Write report")
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        self.assertEqual(task.task_list.title, "Work")
        self.assertEqual(task.tags, ["task", "report"])
        payload = task.to_dict()
        self.assertEqual(payload["title"], "Write report")
        self.assertEqual(payload["task_list"]["title"], "Work")
        self.assertEqual(payload["tags"], ["task", "report"])

    def test_open_database_context_manager(self):
        """open_database returns a closable database for direct queries."""
        database = backlog.open_database(path=self.database_path)
        with database as connection:
            tasks = connection.list_tasks(tags=["report"])
        self.assertEqual([task.title for task in tasks], ["Write report"])


class TestServe(TemporaryDirectoryTest):
    """Tests for the HTTP JSON API server."""

    def setUp(self):
        super().setUp()
        self.database_path = self.temp_dir / "backlog.db"
        database = backlog.BacklogDatabase(path=self.database_path).open()
        try:
            self._seed(database=database)
        finally:
            database.close()
        self.app = backlog.BacklogApi.create_app(
            database_path=self.database_path,
            logger=backlog.NullLogger(),
        )
        self.client = self.app.test_client()

    @staticmethod
    def _task(
        *,
        task_list,
        google_id,
        title,
        date,
        position,
        created,
        updated,
        due=None,
        tags=None,
        status="needsAction",
    ):
        """Build a task for server tests."""
        return backlog.Task(
            google_id=google_id,
            title=title,
            notes=f"Notes for {title}",
            status=status,
            kind="tasks#task",
            position=position,
            due=due,
            deleted=False,
            hidden=False,
            created=created,
            updated=updated,
            self_link=f"https://example.com/tasks/{google_id}",
            date=date,
            task_list=task_list,
            tags=tags or [],
        )

    def _seed(self, *, database):
        """Insert tasks used by HTTP API tests."""
        work = backlog.TaskList(
            google_id="list-work",
            title="Work",
            updated="2026-12-14T10:00:00Z",
            self_link="https://example.com/lists/work",
        )
        personal = backlog.TaskList(
            google_id="list-personal",
            title="Personal",
            updated="2026-12-14T10:00:00Z",
            self_link="https://example.com/lists/personal",
        )
        rows = [
            self._task(
                task_list=work,
                google_id="task-write",
                title="Write report",
                date="2026-12-12",
                position="00000000000000000002",
                created="2026-12-12T10:30:00Z",
                updated="2026-12-15T08:00:00Z",
                due="2026-12-16T00:00:00Z",
                tags=["task", "report"],
            ),
            self._task(
                task_list=work,
                google_id="task-alpha",
                title="Alpha plan",
                date="2026-12-13",
                position="00000000000000000001",
                created="2026-12-13T09:00:00Z",
                updated="2026-12-13T09:00:00Z",
                tags=["task"],
            ),
            self._task(
                task_list=personal,
                google_id="task-buy",
                title="Buy milk",
                date="2026-12-14",
                position="00000000000000000003",
                created="2026-12-14T07:00:00Z",
                updated="2026-12-14T07:00:00Z",
                tags=["home", "task"],
                status="completed",
            ),
        ]
        for task in rows:
            database.upsert_task(task=task)

    def request(self, path, *, method="GET", payload=None):
        """Send a request through the Flask test client and decode JSON."""
        if payload is not None:
            response = self.client.open(path, method=method, json=payload)
        else:
            response = self.client.open(path, method=method)
        return response.status_code, response.get_json(silent=True), response.headers.get("Content-Type")

    def test_list_endpoint_returns_json_tasks(self):
        """GET /tasks returns the ordered task list as JSON."""
        status, payload, content_type = self.request("/tasks")
        self.assertEqual(status, 200)
        self.assertIn("application/json", content_type)
        self.assertEqual(
            [task["title"] for task in payload],
            ["Write report", "Alpha plan", "Buy milk"],
        )
        self.assertEqual(payload[0]["task_list"]["title"], "Work")
        self.assertEqual(payload[0]["tags"], ["task", "report"])

    def test_api_alias_returns_tasks(self):
        """GET /api/tasks is an alias of /tasks."""
        status, payload, _ = self.request("/api/tasks?title=milk")
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in payload], ["Buy milk"])

    def test_filters_tasks(self):
        """Query parameters filter by list, dates, tags, title, and status."""
        status, payload, _ = self.request(
            "/tasks?task_list=work&tags=task&title=report&created=2026-12-12"
        )
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in payload], ["Write report"])
        status, payload, _ = self.request("/tasks?updated=2026-12-15")
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in payload], ["Write report"])
        status, payload, _ = self.request("/tasks?due=2026-12-16")
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in payload], ["Write report"])
        status, payload, _ = self.request("/tasks?due_from=2026-12-15&due_to=2026-12-16")
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in payload], ["Write report"])
        status, payload, _ = self.request("/tasks?tag=task&tag=report")
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in payload], ["Write report"])
        status, payload, _ = self.request("/tasks?tags=home,task&status=completed")
        self.assertEqual(status, 200)
        self.assertEqual([task["title"] for task in payload], ["Buy milk"])

    def test_orders_tasks_asc_and_desc(self):
        """order_by and direction control position, date, and alphabetical order."""
        status, payload, _ = self.request("/tasks?order_by=position&direction=desc")
        self.assertEqual(status, 200)
        self.assertEqual(
            [task["title"] for task in payload],
            ["Buy milk", "Write report", "Alpha plan"],
        )
        status, payload, _ = self.request("/tasks?order_by=date&direction=desc")
        self.assertEqual(status, 200)
        self.assertEqual(
            [task["title"] for task in payload],
            ["Buy milk", "Alpha plan", "Write report"],
        )
        status, payload, _ = self.request("/tasks?order_by=alphabetical&direction=desc")
        self.assertEqual(status, 200)
        self.assertEqual(
            [task["title"] for task in payload],
            ["Write report", "Buy milk", "Alpha plan"],
        )

    def test_invalid_requests_return_json_errors(self):
        """Invalid query options return 400, unknown paths 404, bad methods 405."""
        status, payload, _ = self.request("/tasks?order_by=bogus")
        self.assertEqual(status, 400)
        self.assertIn("invalid order_by", payload["error"])
        status, payload, _ = self.request("/tasks?created=not-a-date")
        self.assertEqual(status, 400)
        self.assertIn("invalid created date", payload["error"])
        status, payload, _ = self.request("/tasks?task_list_id=nope")
        self.assertEqual(status, 400)
        self.assertIn("task_list_id", payload["error"])
        status, payload, _ = self.request("/missing")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"], "not found")
        status, payload, _ = self.request("/tasks", method="PUT")
        self.assertEqual(status, 405)
        self.assertEqual(payload["error"], "method not allowed")

    def test_trailing_slash_and_method_errors(self):
        """Trailing slashes work and unsupported methods return JSON 405."""
        status, payload, _ = self.request("/tasks/")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload), 3)
        for method in ("PUT", "PATCH", "DELETE"):
            status, payload, _ = self.request("/tasks", method=method)
            self.assertEqual(status, 405)
            self.assertEqual(payload["error"], "method not allowed")
        status, payload, _ = self.request("/tasks/1", method="POST")
        self.assertEqual(status, 405)
        self.assertEqual(payload["error"], "method not allowed")

    def test_create_task_posts_json_task(self):
        """POST /tasks creates a task with normalized fields."""
        payload = {
            "title": "Book flights",
            "task_list": "Work",
            "notes": "Check baggage rules",
            "tags": ["#travel", "work", "travel"],
            "links": [
                {
                    "description": "Airline",
                    "link": "https://example.com/air",
                    "type": "generic",
                }
            ],
            "due": "2026-12-20",
            "status": "needsAction",
        }
        status, task, _ = self.request("/tasks", method="POST", payload=payload)
        self.assertEqual(status, 201)
        self.assertEqual(task["title"], "Book flights")
        self.assertEqual(task["task_list"]["title"], "Work")
        self.assertEqual(task["task_list"]["google_id"], "list-work")
        self.assertEqual(task["tags"], ["travel", "work"])
        self.assertEqual(task["links"][0]["link"], "https://example.com/air")
        self.assertEqual(task["due"], "2026-12-20T00:00:00Z")
        self.assertEqual(task["status"], "needsAction")
        self.assertFalse(task["deleted"])
        self.assertFalse(task["hidden"])
        self.assertTrue(task["google_id"].startswith("local-"))
        self.assertTrue(task["self_link"].startswith("https://backlog.local/tasks/"))
        self.assertEqual(len(task["date"]), 10)
        status, listed, _ = self.request("/tasks?task_list=Work&title=flights")
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in listed], [task["id"]])

    def test_create_task_defaults_and_alias(self):
        """POST /api/tasks defaults the task list to Inbox and fills timestamps."""
        status, task, _ = self.request(
            "/api/tasks",
            method="POST",
            payload={"title": "Quick note"},
        )
        self.assertEqual(status, 201)
        self.assertEqual(task["task_list"]["title"], "Inbox")
        self.assertEqual(task["status"], "needsAction")
        self.assertIsNone(task["notes"])
        self.assertEqual(task["tags"], [])
        self.assertEqual(task["links"], [])
        self.assertTrue(task["created"].endswith("Z"))
        self.assertTrue(task["updated"].endswith("Z"))

    def test_create_task_validation_errors(self):
        """Invalid JSON payloads return 400 with an error message."""
        status, payload, _ = self.request("/tasks", method="POST", payload={})
        self.assertEqual(status, 400)
        self.assertIn("title is required", payload["error"])
        status, payload, _ = self.request(
            "/tasks",
            method="POST",
            payload={"title": "Bad", "bogus": 1},
        )
        self.assertEqual(status, 400)
        self.assertIn("unknown task field", payload["error"])
        status, payload, _ = self.request(
            "/tasks",
            method="POST",
            payload={"title": "Bad", "task_list": 42},
        )
        self.assertEqual(status, 400)
        self.assertIn("task_list", payload["error"])
        status, payload, _ = self.request(
            "/tasks",
            method="POST",
            payload={"title": "Bad", "date": "not-a-date"},
        )
        self.assertEqual(status, 400)
        self.assertIn("invalid date", payload["error"])
        status, payload, _ = self.request(
            "/tasks",
            method="POST",
            payload={"title": "Bad", "tags": {"nope": True}},
        )
        self.assertEqual(status, 400)
        self.assertIn("tags", payload["error"])
        response = self.client.post(
            "/tasks",
            data="not json",
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("request body", response.get_json()["error"])

    def test_get_task_detail_and_not_found(self):
        """GET /tasks/<id> returns one task and unknown ids return 404."""
        status, tasks, _ = self.request("/tasks?title=report")
        self.assertEqual(status, 200)
        task_id = tasks[0]["id"]
        status, task, _ = self.request(f"/tasks/{task_id}")
        self.assertEqual(status, 200)
        self.assertEqual(task["title"], "Write report")
        status, payload, _ = self.request("/tasks/999999")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"], "task not found")

    def test_patch_and_put_update_task(self):
        """PATCH and PUT update existing tasks and preserve omitted fields."""
        status, tasks, _ = self.request("/tasks?title=report")
        task_id = tasks[0]["id"]
        status, task, _ = self.request(
            f"/tasks/{task_id}",
            method="PATCH",
            payload={
                "title": "Write summary",
                "notes": None,
                "status": "completed",
                "completed": "2026-12-15",
                "tags": ["done"],
                "links": [{"link": "https://example.com/report"}],
                "task_list": {"title": "Personal"},
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(task["title"], "Write summary")
        self.assertIsNone(task["notes"])
        self.assertEqual(task["status"], "completed")
        self.assertEqual(task["completed"], "2026-12-15T00:00:00Z")
        self.assertEqual(task["tags"], ["done"])
        self.assertEqual(task["links"][0]["type"], "generic")
        self.assertEqual(task["task_list"]["title"], "Personal")
        self.assertEqual(task["date"], "2026-12-12")
        status, listed, _ = self.request("/tasks?task_list=Personal&title=summary")
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in listed], [task_id])
        status, tasks, _ = self.request("/tasks?title=Alpha")
        self.assertEqual(status, 200)
        alpha_id = tasks[0]["id"]
        status, task, _ = self.request(
            f"/api/tasks/{alpha_id}",
            method="PUT",
            payload={"position": "00000000000000000009"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(task["position"], "00000000000000000009")
        self.assertEqual(task["title"], "Alpha plan")
        status, payload, _ = self.request(
            "/tasks/999999",
            method="PATCH",
            payload={"title": "Missing"},
        )
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"], "task not found")
        status, payload, _ = self.request(
            f"/tasks/{task_id}",
            method="PATCH",
            payload={},
        )
        self.assertEqual(status, 400)
        self.assertIn("no task fields supplied", payload["error"])
        status, payload, _ = self.request(
            f"/tasks/{task_id}",
            method="PATCH",
            payload={"title": ""},
        )
        self.assertEqual(status, 400)
        self.assertIn("title cannot be empty", payload["error"])

    def test_delete_task(self):
        """DELETE /tasks/<id> removes a task and returns 204."""
        status, tasks, _ = self.request("/tasks?title=milk")
        self.assertEqual(status, 200)
        task_id = tasks[0]["id"]
        status, payload, _ = self.request(f"/tasks/{task_id}", method="DELETE")
        self.assertEqual(status, 204)
        self.assertIsNone(payload)
        status, payload, _ = self.request(f"/tasks/{task_id}")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"], "task not found")
        status, payload, _ = self.request(f"/tasks/{task_id}", method="DELETE")
        self.assertEqual(status, 404)
        self.assertEqual(payload["error"], "task not found")

    def test_create_app_requires_database(self):
        """BacklogApi.create_app rejects a missing database."""
        with self.assertRaises(FileNotFoundError):
            backlog.BacklogApi.create_app(
                database_path=self.temp_dir / "missing.db",
                logger=backlog.NullLogger(),
            )


class TestCli(TemporaryDirectoryTest):
    """Tests for command-line behavior."""

    def test_help_lists_commands_and_common_options(self):
        """Top-level help shows import/export and common options."""
        parser = backlog.BacklogApp().build_parser()
        help_text = parser.format_help()
        self.assertIn("import", help_text)
        self.assertIn("export", help_text)
        self.assertIn("list", help_text)
        self.assertIn("serve", help_text)
        self.assertIn("--verbose", help_text)
        self.assertIn("--quiet", help_text)

    def test_serve_missing_database_returns_1(self):
        """The serve command reports a missing database without starting."""
        err = io.StringIO()
        with redirect_stderr(err):
            rc = backlog.BacklogApp().run([
                "serve", "--database", str(self.temp_dir / "missing.db"),
                "--port", "0", "--quiet",
            ])
        self.assertEqual(rc, 1)
        self.assertIn("database not found", err.getvalue())

    def test_list_command_filters_and_orders_json(self):
        """The list command exposes filters and ordering as JSON."""
        source = self.temp_dir / "source"
        source.mkdir()
        shutil.copy(FIXTURES / "2026-12-14_todo.md", source / "2026-12-14_todo.md")
        shutil.copy(
            FIXTURES / "2026-12-14_my-tasks_prepare-weekly-report.md",
            source / "2026-12-14_my-tasks_prepare-weekly-report.md",
        )
        database_path = self.temp_dir / "backlog.db"
        self.assertEqual(backlog.BacklogApp().run([
            "import", str(source), "--database", str(database_path), "--quiet",
        ]), 0)
        out = io.StringIO()
        with redirect_stdout(out):
            rc = backlog.BacklogApp().run([
                "list", "--database", str(database_path),
                "--task-list", "My Tasks",
                "--tag", "task",
                "--title", "report",
                "--order-by", "alphabetical",
                "--direction", "desc",
            ])
        self.assertEqual(rc, 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["title"], "Prepare weekly report")
        self.assertEqual(payload[0]["task_list"]["title"], "My Tasks")
        self.assertEqual(payload[0]["tags"], ["example-tag", "task", "todo"])
        self.assertEqual(payload[0]["links"][0]["link"], "https://example.com/dashboard")

    def test_list_command_markdown_and_missing_database(self):
        """The list command renders markdown and reports missing databases."""
        source = self.temp_dir / "source"
        source.mkdir()
        shutil.copy(FIXTURES / "2026-12-14_todo.md", source / "2026-12-14_todo.md")
        database_path = self.temp_dir / "backlog.db"
        self.assertEqual(backlog.BacklogApp().run([
            "import", str(source), "--database", str(database_path), "--quiet",
        ]), 0)
        out = io.StringIO()
        with redirect_stdout(out):
            rc = backlog.BacklogApp().run([
                "list", "--database", str(database_path), "--md",
            ])
        self.assertEqual(rc, 0)
        self.assertIn("# Backlog tasks", out.getvalue())
        self.assertIn("## Todo: Something", out.getvalue())
        self.assertIn("- **Tags:** #task #todo", out.getvalue())
        err = io.StringIO()
        with redirect_stderr(err):
            rc = backlog.BacklogApp().run([
                "list", "--database", str(self.temp_dir / "nope.db"), "--quiet",
            ])
        self.assertEqual(rc, 1)
        self.assertIn("database not found", err.getvalue())

    def test_completion_script_is_generated(self):
        """Completion generation returns a bash function."""
        out = io.StringIO()
        with redirect_stdout(out):
            rc = backlog.BacklogApp().run(["--completion"])
        self.assertEqual(rc, 0)
        self.assertIn("_backlog_completions", out.getvalue())

    def test_quiet_suppresses_success_output(self):
        """Quiet mode suppresses non-error output."""
        source = self.temp_dir / "source"
        source.mkdir()
        shutil.copy(FIXTURES / "2026-12-14_todo.md", source / "2026-12-14_todo.md")
        out = io.StringIO()
        with redirect_stdout(out):
            rc = backlog.BacklogApp().run([
                "import", str(source), "--database", str(self.temp_dir / "backlog.db"),
                "--quiet", "-v",
            ])
        self.assertEqual(rc, 0)
        self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
