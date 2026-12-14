#!/usr/bin/env python3
"""Tests for md_title module."""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

_SPEC = importlib.util.spec_from_file_location(
    "md_title", Path(__file__).parents[1] / "md-title.py"
)
md_title = importlib.util.module_from_spec(_SPEC)
sys.modules["md_title"] = md_title
_SPEC.loader.exec_module(md_title)


class MockLogger:
    """Logger that records messages for assertions."""

    def __init__(self):
        self.messages = []

    def info(self, message):
        """Record an informational message."""
        self.messages.append(("info", message))

    def success(self, message):
        """Record a success message."""
        self.messages.append(("success", message))

    def warning(self, message):
        """Record a warning message."""
        self.messages.append(("warning", message))

    def danger(self, message):
        """Record an error message."""
        self.messages.append(("danger", message))


class TestTitleBuilder(unittest.TestCase):
    """Tests for TitleBuilder.build."""

    def setUp(self):
        self.builder = md_title.TitleBuilder()

    def test_simple_filename_default_as_is(self):
        """Keep the filename stem as-is without --title-case."""
        title = self.builder.build(path=Path("test.md"))
        self.assertEqual(title, "test")

    def test_simple_filename_title_case(self):
        """Convert a simple filename to Title Case when requested."""
        title = self.builder.build(path=Path("test.md"), title_case=True)
        self.assertEqual(title, "Test")

    def test_hyphens_and_underscores_default_as_is(self):
        """Keep separators when title case is not enabled."""
        title = self.builder.build(path=Path("my_interesting-document.md"))
        self.assertEqual(title, "my_interesting-document")

    def test_hyphens_and_underscores_title_case(self):
        """Replace hyphens and underscores with spaces in title case."""
        title = self.builder.build(
            path=Path("my_interesting-document.md"), title_case=True
        )
        self.assertEqual(title, "My Interesting Document")

    def test_numeric_prefix(self):
        """Skip non-alphabetic characters when capitalising."""
        title = self.builder.build(
            path=Path("001_the_tangoman_method.md"), title_case=True
        )
        self.assertEqual(title, "001 The Tangoman Method")

    def test_uppercase_extension(self):
        """Handle uppercase markdown extensions."""
        title = self.builder.build(path=Path("My-Note.MD"), title_case=True)
        self.assertEqual(title, "My Note")

    def test_preserves_inner_case(self):
        """Keep existing inner capitalisation."""
        title = self.builder.build(
            path=Path("myCamelCase-file.md"), title_case=True
        )
        self.assertEqual(title, "MyCamelCase File")

    def test_non_markdown_suffix(self):
        """Fall back to the regular stem for non-markdown names."""
        title = self.builder.build(path=Path("some-file.txt"), title_case=True)
        self.assertEqual(title, "Some File")

    def test_date_prefix_removed_in_title_case(self):
        """Strip a YYYY-MM-DD_ date prefix in title case."""
        title = self.builder.build(
            path=Path("2024-01-15_my_notes.md"), title_case=True
        )
        self.assertEqual(title, "My Notes")

    def test_date_prefix_with_hyphen_removed_in_title_case(self):
        """Strip a YYYY-MM-DD- date prefix in title case."""
        title = self.builder.build(
            path=Path("2024-01-15-my-notes.md"), title_case=True
        )
        self.assertEqual(title, "My Notes")

    def test_date_prefix_kept_without_title_case(self):
        """Keep the date prefix and separators when title case is off."""
        title = self.builder.build(path=Path("2024-01-15_my_notes.md"))
        self.assertEqual(title, "2024-01-15_my_notes")


class TestMarkdownTitlesHandler(unittest.TestCase):
    """Tests for MarkdownTitlesHandler.process_file."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_prepends_title_default_as_is(self):
        """Prepend the filename stem as-is and a blank line by default."""
        path = self.root / "my-note.md"
        path.write_text("Body text.\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "# my-note\n\nBody text.\n")
        self.assertEqual(handler.files_processed, 1)

    def test_prepends_title_case(self):
        """Prepend a Title Case heading when title_case is enabled."""
        path = self.root / "my-note.md"
        path.write_text("Body text.\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(
            logger=MockLogger(), title_case=True
        )
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "# My Note\n\nBody text.\n")
        self.assertEqual(handler.files_processed, 1)

    def test_title_case_strips_date_prefix(self):
        """Remove a leading date prefix from the heading in title case."""
        path = self.root / "2024-01-15_my_notes.md"
        path.write_text("Body text.\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(
            logger=MockLogger(), title_case=True
        )
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "# My Notes\n\nBody text.\n")

    def test_skips_existing_h1(self):
        """Skip files that already start with an H1 heading."""
        path = self.root / "note.md"
        content = "# Existing Title\n\nBody\n"
        path.write_text(content, encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), content)
        self.assertEqual(handler.files_skipped, 1)

    def test_heading_after_blank_lines_is_detected(self):
        """Detect an H1 heading preceded by blank lines."""
        path = self.root / "note.md"
        content = "\n\n# Existing Title\n\nBody\n"
        path.write_text(content, encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), content)
        self.assertEqual(handler.files_skipped, 1)

    def test_heading_with_bom_is_detected(self):
        """Detect an H1 heading after a UTF-8 BOM."""
        path = self.root / "note.md"
        path.write_bytes(b"\xef\xbb\xbf# Existing Title\n\nBody\n")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(path)
        self.assertEqual(path.read_bytes(), b"\xef\xbb\xbf# Existing Title\n\nBody\n")
        self.assertEqual(handler.files_skipped, 1)

    def test_h2_is_not_treated_as_heading(self):
        """Only H1 headings count as an existing title."""
        path = self.root / "note.md"
        path.write_text("## Section\n\nBody\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(path)
        self.assertTrue(path.read_text(encoding="utf-8").startswith("# note\n\n"))

    def test_force_replaces_existing_heading(self):
        """Replace an existing H1 title with --force."""
        path = self.root / "note.md"
        path.write_text("# Existing Title\n\nBody\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(
            logger=MockLogger(), force=True, title_case=True
        )
        handler.process_file(path)
        self.assertEqual(
            path.read_text(encoding="utf-8"),
            "# Note\n\nBody\n",
        )
        self.assertEqual(handler.files_processed, 1)

    def test_force_replaces_existing_heading_as_is(self):
        """Replace an existing H1 title as-is when title case is off."""
        path = self.root / "note.md"
        path.write_text("# Existing Title\n\nBody\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger(), force=True)
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "# note\n\nBody\n")

    def test_force_replaces_heading_after_blank_lines(self):
        """Replace an H1 heading while preserving leading blank lines."""
        path = self.root / "note.md"
        path.write_text("\n\n# Existing Title\n\nBody\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger(), force=True)
        handler.process_file(path)
        self.assertEqual(
            path.read_text(encoding="utf-8"),
            "\n\n# note\n\nBody\n",
        )

    def test_force_replaces_heading_with_bom(self):
        """Replace an H1 heading while preserving a UTF-8 BOM."""
        path = self.root / "note.md"
        path.write_bytes(b"\xef\xbb\xbf# Existing Title\n\nBody\n")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger(), force=True)
        handler.process_file(path)
        self.assertEqual(
            path.read_bytes(),
            b"\xef\xbb\xbf# note\n\nBody\n",
        )

    def test_force_replaces_heading_with_crlf(self):
        """Replace an H1 heading without disturbing CRLF line endings."""
        path = self.root / "note.md"
        path.write_bytes(b"# Existing Title\r\n\r\nBody\r\n")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger(), force=True)
        handler.process_file(path)
        self.assertEqual(
            path.read_bytes(),
            b"# note\r\n\r\nBody\r\n",
        )

    def test_force_prepends_when_no_heading(self):
        """Prepend a title with --force when the file has no heading."""
        path = self.root / "note.md"
        path.write_text("Body\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger(), force=True)
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "# note\n\nBody\n")
        self.assertEqual(handler.files_processed, 1)

    def test_dry_run_does_not_modify(self):
        """Leave the file unchanged during a dry run."""
        path = self.root / "note.md"
        path.write_text("Body\n", encoding="utf-8")
        logger = MockLogger()
        handler = md_title.MarkdownTitlesHandler(logger=logger)
        handler.process_file(path, dry_run=True)
        self.assertEqual(path.read_text(encoding="utf-8"), "Body\n")
        self.assertEqual(handler.files_processed, 1)
        self.assertTrue(any("DRY RUN" in message for _, message in logger.messages))

    def test_skips_non_markdown_file(self):
        """Skip files whose extension is not markdown."""
        path = self.root / "note.txt"
        path.write_text("Body\n", encoding="utf-8")
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "Body\n")
        self.assertEqual(handler.files_skipped, 1)
        self.assertEqual(handler.files_processed, 0)

    def test_writes_to_output_file(self):
        """Write the modified content to an explicit output file."""
        path = self.root / "note.md"
        path.write_text("Body\n", encoding="utf-8")
        output = self.root / "out.md"
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(path, output=output)
        self.assertEqual(path.read_text(encoding="utf-8"), "Body\n")
        self.assertEqual(output.read_text(encoding="utf-8"), "# note\n\nBody\n")

    def test_writes_to_output_directory_mirroring(self):
        """Mirror relative paths into an output directory."""
        source = self.root / "src"
        nested = source / "sub"
        nested.mkdir(parents=True)
        path = nested / "note.md"
        path.write_text("Body\n", encoding="utf-8")
        output = self.root / "dist"
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.output_directory = True
        handler.input_root = source
        handler.process_file(path, output=output)
        target = output / "sub" / "note.md"
        self.assertEqual(target.read_text(encoding="utf-8"), "# note\n\nBody\n")

    def test_missing_file_records_error(self):
        """Report an error when the file cannot be read."""
        handler = md_title.MarkdownTitlesHandler(logger=MockLogger())
        handler.process_file(self.root / "missing.md")
        self.assertEqual(handler.errors, 1)


class TestCli(unittest.TestCase):
    """End-to-end tests for the command line interface."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.root = Path(self.test_dir)
        self.script = Path(__file__).parents[1] / "md-title.py"

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def run_cli(self, *args):
        """Run md-title.py with the given arguments."""
        return subprocess.run(
            [sys.executable, str(self.script), *args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_process_directory_recursively(self):
        """Process nested markdown files with --recursive."""
        nested = self.root / "sub"
        nested.mkdir()
        top = self.root / "top-note.md"
        top.write_text("Top\n", encoding="utf-8")
        inner = nested / "inner-note.md"
        inner.write_text("Inner\n", encoding="utf-8")
        result = self.run_cli(str(self.root), "--recursive")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(top.read_text(encoding="utf-8"), "# top-note\n\nTop\n")
        self.assertEqual(inner.read_text(encoding="utf-8"), "# inner-note\n\nInner\n")

    def test_process_directory_recursively_title_case(self):
        """Convert headings to Title Case with --title-case."""
        nested = self.root / "sub"
        nested.mkdir()
        inner = nested / "2024-01-15_inner-note.md"
        inner.write_text("Inner\n", encoding="utf-8")
        result = self.run_cli(str(self.root), "--recursive", "--title-case")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(inner.read_text(encoding="utf-8"), "# Inner Note\n\nInner\n")

    def test_non_recursive_skips_nested_files(self):
        """Do not descend into subdirectories without --recursive."""
        nested = self.root / "sub"
        nested.mkdir()
        top = self.root / "top-note.md"
        top.write_text("Top\n", encoding="utf-8")
        inner = nested / "inner-note.md"
        inner.write_text("Inner\n", encoding="utf-8")
        result = self.run_cli(str(self.root))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(top.read_text(encoding="utf-8"), "# top-note\n\nTop\n")
        self.assertEqual(inner.read_text(encoding="utf-8"), "Inner\n")

    def test_dry_run_cli(self):
        """Do not change files when --dry-run is used."""
        path = self.root / "note.md"
        path.write_text("Body\n", encoding="utf-8")
        result = self.run_cli(str(path), "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(path.read_text(encoding="utf-8"), "Body\n")

    def test_missing_input_exits_one(self):
        """Exit with status 1 when the input does not exist."""
        result = self.run_cli(str(self.root / "missing"))
        self.assertEqual(result.returncode, 1)

    def test_quiet_suppresses_output(self):
        """Suppress non-error output with --quiet."""
        path = self.root / "note.md"
        path.write_text("Body\n", encoding="utf-8")
        result = self.run_cli(str(path), "--quiet", "-v")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(path.read_text(encoding="utf-8"), "# note\n\nBody\n")

    def test_completion_prints_script(self):
        """Print a bash completion script and exit."""
        result = self.run_cli("--completion")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("complete -f -F _md_title_completions", result.stdout)

    def test_help_advertises_common_options(self):
        """Advertise the common CLI options in help output."""
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0, result.stderr)
        for option in (
            "--output",
            "--recursive",
            "--include",
            "--exclude",
            "--dry-run",
            "--title-case",
            "--force",
            "--verbose",
            "--quiet",
            "--log",
        ):
            self.assertIn(option, result.stdout)

    def test_completion_uses_script_name(self):
        """Generate completion names from the program path."""
        self.assertTrue(self.script.exists())
        self.assertEqual(os.path.basename(str(self.script)), "md-title.py")


if __name__ == "__main__":
    unittest.main()
