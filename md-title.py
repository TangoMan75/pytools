#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Prepend a Markdown title derived from each file name to markdown files.

By default the filename stem (without the .md extension) is prepended as-is.
With --title-case, hyphens and underscores become spaces, repeated whitespace
is collapsed, the first letter of each word is capitalised, and a leading
YYYY-MM-DD date prefix is removed. Files that already start with a level-one
heading are skipped unless --force is used, in which case the existing heading
title is replaced.

Usage:
    python3 md-title.py notes.md
    python3 md-title.py ./notes --recursive --title-case --dry-run
"""

import argparse
import datetime
import re
import shlex
import sys
from pathlib import Path

#--------------------------------------------------
# Console: semantic console output
#--------------------------------------------------


class Console:
    """Console output with semantic colors and alert blocks."""

    quiet = False

    ALERT_PRIMARY = "\033[1;104;97m"
    ALERT_SECONDARY = "\033[1;45;97m"
    ALERT_SUCCESS = "\033[1;42;97m"
    ALERT_DANGER = "\033[1;41;97m"
    ALERT_WARNING = "\033[1;43;97m"
    ALERT_INFO = "\033[1;44;97m"
    ALERT_LIGHT = "\033[1;47;90m"
    ALERT_DARK = "\033[1;40;37m"

    PRIMARY = "\033[97m"
    SECONDARY = "\033[94m"
    SUCCESS = "\033[32m"
    DANGER = "\033[31m"
    WARNING = "\033[33m"
    INFO = "\033[95m"
    LIGHT = "\033[47;90m"
    DARK = "\033[40;37m"
    DEFAULT = "\033[0m"
    EOL = "\033[0m\n"

    @staticmethod
    def _pad_and_indent(text, *, indent=0, padding=0):
        """Return indentation, text, and right padding."""
        pad = max(0, padding - len(text))
        return " " * indent, text, " " * pad

    @staticmethod
    def _alert_block(color, *, text):
        text = " ".join(str(text).splitlines())[:63]
        top = f"{Console.EOL}{color}{'':>64}{Console.EOL}"
        middle = f"{color} {text:<63}{Console.EOL}"
        bottom = f"{color}{'':>64}{Console.EOL}\n"
        print(top + middle + bottom, end="")

    @staticmethod
    def alert_primary(text):
        """Print primary alert block."""
        Console._alert_block(Console.ALERT_PRIMARY, text=text)

    @staticmethod
    def alert_secondary(text):
        """Print secondary alert block."""
        Console._alert_block(Console.ALERT_SECONDARY, text=text)

    @staticmethod
    def alert_success(text):
        """Print success alert block."""
        Console._alert_block(Console.ALERT_SUCCESS, text=text)

    @staticmethod
    def alert_danger(text):
        """Print danger alert block."""
        Console._alert_block(Console.ALERT_DANGER, text=text)

    @staticmethod
    def alert_warning(text):
        """Print warning alert block."""
        Console._alert_block(Console.ALERT_WARNING, text=text)

    @staticmethod
    def alert_info(text):
        """Print info alert block."""
        Console._alert_block(Console.ALERT_INFO, text=text)

    @staticmethod
    def alert_light(text):
        """Print light alert block."""
        Console._alert_block(Console.ALERT_LIGHT, text=text)

    @staticmethod
    def alert_dark(text):
        """Print dark alert block."""
        Console._alert_block(Console.ALERT_DARK, text=text)

    @staticmethod
    def primary(text, *, indent=0, padding=0):
        """Print text in primary color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.PRIMARY}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def secondary(text, *, indent=0, padding=0):
        """Print text in secondary color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.SECONDARY}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def success(text, *, indent=0, padding=0):
        """Print text in success color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.SUCCESS}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def danger(text, *, indent=0, padding=0):
        """Print text in danger color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.DANGER}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def warning(text, *, indent=0, padding=0):
        """Print text in warning color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.WARNING}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def info(text, *, indent=0, padding=0):
        """Print text in info color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.INFO}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def light(text, *, indent=0, padding=0):
        """Print text in light color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.LIGHT}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def dark(text, *, indent=0, padding=0):
        """Print text in dark color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.DARK}{t}{Console.DEFAULT}{p}", end="")

    @staticmethod
    def error(message):
        """Print error message to stderr."""
        print(f"{Console.DANGER}error: {message}{Console.DEFAULT}", file=sys.stderr)

#--------------------------------------------------
# Logger: file logging and output
#--------------------------------------------------


class Logger:
    """Log messages to file and console based on verbosity."""

    def __init__(self, *, verbose=0, script_file=None, quiet=False):
        self.verbose = verbose
        self.quiet = quiet
        self.script_file = script_file or Path(sys.argv[0]).resolve()
        self.script_dir = self.script_file.parent
        self.name = self.script_file.stem
        self.log_dir = self.script_dir / "log"
        self.log_file = self.log_dir / f"{datetime.date.today().isoformat()}_{self.name}.log"

    def print(self):
        """Print the log file contents to stdout and return whether it exists."""
        if self.log_file.exists():
            if self.verbose > 0:
                Console.info(f"{self.log_file}\n")
            print(self.log_file.read_text(encoding="utf-8"), end="")
            return True
        Console.error(f'"{self.log_file}" file not found.')
        return False

    def log(self, message, *, loglevel=0):
        """Log message to file and console with appropriate coloring."""
        self.log_dir.mkdir(parents=True, exist_ok=True)
        level = "ERROR" if loglevel == 0 else "SUCCESS" if loglevel == 1 else "WARNING" if loglevel == 2 else "INFO"
        timestamp = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S.%f")
        line = f"{timestamp} {level} {message}"
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        if loglevel == 0:
            Console.danger(f"{message}\n")
        elif not self.quiet and self.verbose >= loglevel:
            if loglevel == 1:
                Console.success(f"{message}\n")
            elif loglevel == 2:
                Console.warning(f"{message}\n")
            else:
                Console.info(f"{message}\n")

    def info(self, message):
        """Log info message."""
        self.log(message, loglevel=3)

    def warning(self, message):
        """Log warning message."""
        self.log(message, loglevel=2)

    def success(self, message):
        """Log success message."""
        self.log(message, loglevel=1)

    def danger(self, message):
        """Log danger/error message."""
        self.log(message, loglevel=0)


class NullLogger:
    """No-op logger used when no logger is injected."""

    def __init__(self, *, verbose=0, quiet=False):
        self.verbose = verbose
        self.quiet = quiet

    def print(self):
        """Discard log print request."""
        return False

    def info(self, message):
        """Discard an informational message."""

    def warning(self, message):
        """Discard a warning message."""

    def success(self, message):
        """Discard a success message."""

    def danger(self, message):
        """Discard an error message."""

#--------------------------------------------------
# Completion: bash completion script generator
#--------------------------------------------------


class Completion:
    """Bash completion script generator."""

    @staticmethod
    def classify_parser_actions(*, arg_parser):
        """Walk the parser actions and return ``(all_opts, categories)``."""
        all_opts = set()
        categories = {"boolean": [], "verbose": [], "file": [], "glob": []}
        file_keys = ("output", "file", "path", "dest")
        glob_keys = ("include", "exclude", "glob", "pattern")
        for action in arg_parser._actions:  # noqa: SLF001
            opts = action.option_strings
            if not opts:
                continue
            all_opts.update(opts)
            joined = " ".join(opts).lower()
            if action.nargs == 0 and action.const is True:
                categories["boolean"].extend(opts)
            if action.__class__.__name__ == "_CountAction":
                categories["verbose"].extend(opts)
            if any(key in joined for key in file_keys):
                categories["file"].extend(opts)
            if any(key in joined for key in glob_keys):
                categories["glob"].extend(opts)
        return all_opts, categories

    @staticmethod
    def render_completion_case(*, opt, kind):
        """Return the bash case branch for the given option kind."""
        bodies = {
            "boolean": "            COMPREPLY=()\n",
            "verbose": '            COMPREPLY=( $(compgen -W "-v -vv -vvv" -- "${cur}") )\n',
            "file": '            COMPREPLY=( $(compgen -f -- "${cur}") )\n',
            "glob": '            COMPREPLY=( $(compgen -G "${cur}*") )\n',
        }
        return f"        {opt})\n{bodies[kind]}            return 0\n            ;;\n"

    @staticmethod
    def render_completion_script(*, all_opts, categories, name):
        """Build the final bash completion script string."""
        blocks = []
        for kind, opts in categories.items():
            for opt in sorted(set(opts)):
                blocks.append(Completion.render_completion_case(opt=opt, kind=kind))
        option_case = "".join(blocks)
        completion_name = re.sub(r"[^a-zA-Z0-9_]", "_", name)
        sorted_opts = sorted(all_opts, key=lambda o: (not o.startswith("--"), o.lower()))
        opts_str = " ".join(sorted_opts)
        return f'''#!/bin/bash

_{completion_name}_completions()
{{
    local cur prev opts
    COMPREPLY=()
    cur="${{COMP_WORDS[COMP_CWORD]}}"
    prev="${{COMP_WORDS[COMP_CWORD-1]}}"

    opts="{opts_str}"

    case "${{prev}}" in
{option_case}        *)
            COMPREPLY=( $(compgen -W "${{opts}}" -- "${{cur}}") )
            return 0
            ;;
    esac
}}

complete -f -F _{completion_name}_completions {shlex.quote(name)}
'''

    @staticmethod
    def generate(*, parser, name):
        """Return a bash completion script string for the given argparse parser."""
        all_opts, categories = Completion.classify_parser_actions(arg_parser=parser)
        return Completion.render_completion_script(
            all_opts=all_opts,
            categories=categories,
            name=name,
        )

#--------------------------------------------------
# FileHandler: common path traversal
#--------------------------------------------------


class FileHandler:
    """Base handler with consistent path traversal."""

    def __init__(self, *, logger=None):
        self.logger = logger if logger is not None else NullLogger()
        self.files_processed = 0
        self.files_skipped = 0
        self.errors = 0

    @staticmethod
    def walk_paths(input_path, *, recursive=False, include=None, exclude=None):
        """Yield file paths from input, optionally filtered and recursively."""
        path = Path(input_path)
        if not path.exists():
            raise FileNotFoundError(f"input path not found: {path}")
        if path.is_file():
            if (not include or path.match(include)) and (not exclude or not path.match(exclude)):
                yield path
            return
        iterator = path.rglob("*") if recursive else path.glob("*")
        for item in sorted(iterator):
            if not item.is_file():
                continue
            if include and not item.match(include):
                continue
            if exclude and item.match(exclude):
                continue
            yield item

#--------------------------------------------------
# TitleBuilder: derive title from file name
#--------------------------------------------------


class TitleBuilder:
    """Turn a markdown file name into a title."""

    DATE_PREFIX_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}[_-]?(.*)$")
    SEPARATORS = re.compile(r"[_-]+")
    WHITESPACE = re.compile(r"\s+")
    FIRST_LETTER = re.compile(r"[A-Za-z]")

    def build(self, *, path, title_case=False):
        """Return a title derived from the given path."""
        path = Path(path)
        stem = path.name[:-3] if path.name.lower().endswith(".md") else path.stem
        if not title_case:
            return stem
        match = self.DATE_PREFIX_PATTERN.match(stem)
        if match and match.group(1):
            stem = match.group(1)
        words = self.SEPARATORS.sub(" ", stem)
        words = self.WHITESPACE.sub(" ", words).strip()
        return " ".join(self._capitalize(word=word) for word in words.split(" "))

    def _capitalize(self, *, word):
        """Upper-case the first alphabetic character of a word."""
        return self.FIRST_LETTER.sub(
            lambda match: match.group(0).upper(), word, count=1
        )

#--------------------------------------------------
# MarkdownTitlesHandler: prepend titles
#--------------------------------------------------


class MarkdownTitlesHandler(FileHandler):
    """Prepend a title derived from the filename to markdown files."""

    MARKDOWN_SUFFIX = ".md"
    H1_PATTERN = re.compile(r"^#\s")
    BOM = b"\xef\xbb\xbf"

    def __init__(self, *, logger=None, force=False, title_case=False, builder=None):
        super().__init__(logger=logger)
        self._force = force
        self._title_case = title_case
        self._builder = builder if builder is not None else TitleBuilder()
        self.output_directory = False
        self.input_root = None

    def process_file(self, path, *, output=None, dry_run=False):
        """Prepend the generated title to one markdown file."""
        path = Path(path)
        if path.suffix.lower() != self.MARKDOWN_SUFFIX:
            self.logger.info(f"Skipping non-markdown file: {path}")
            self.files_skipped += 1
            return

        try:
            content = path.read_bytes()
        except OSError as error:
            self.logger.danger(f"Cannot read {path}: {error}")
            self.errors += 1
            return

        has_heading = self._has_heading(content=content)
        if has_heading and not self._force:
            self.logger.info(f"Skipping file with existing heading: {path}")
            self.files_skipped += 1
            return

        title = self._builder.build(path=path, title_case=self._title_case)
        target = self._resolve_target(path=path, output=output)
        action = "replace" if has_heading else "prepend"

        if dry_run:
            self.files_processed += 1
            self.logger.success(
                f"[DRY RUN] Would {action} title in {target}: # {title}"
            )
            return

        if has_heading:
            updated = self._replace_heading(content=content, title=title)
        else:
            updated = f"# {title}\n\n".encode("utf-8") + content

        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(updated)
        except OSError as error:
            self.logger.danger(f"Cannot write {target}: {error}")
            self.errors += 1
            return

        self.files_processed += 1
        self.logger.success(f"Updated title in {target}: # {title}")

    def _resolve_target(self, path, output):
        """Return the destination path for an input file."""
        if not output:
            return path
        target = Path(output)
        if self.output_directory or target.is_dir():
            relative = Path(path.name)
            if self.input_root is not None:
                try:
                    relative = path.resolve().relative_to(self.input_root.resolve())
                except ValueError:
                    relative = Path(path.name)
            return target / relative
        return target

    def _has_heading(self, *, content):
        """Return True when the file starts with a level-one heading."""
        text = content.removeprefix(self.BOM)
        head = text[:512].decode("utf-8", errors="ignore").lstrip()
        first_line = head.splitlines()[0] if head else ""
        return bool(self.H1_PATTERN.match(first_line))

    def _replace_heading(self, *, content, title):
        """Replace the first H1 heading line with the given title."""
        bom = self.BOM if content.startswith(self.BOM) else b""
        body = content[len(bom):]
        text = body.decode("utf-8", errors="surrogateescape")
        start = len(text) - len(text.lstrip())
        line_end = text.find("\n", start)
        if line_end == -1:
            line_end = len(text)
        content_end = line_end
        if content_end > start and text[content_end - 1] == "\r":
            content_end -= 1
        updated = text[:start] + f"# {title}" + text[content_end:]
        return bom + updated.encode("utf-8", errors="surrogateescape")

#--------------------------------------------------
# Kernel: CLI runner
#--------------------------------------------------


class Kernel:
    """CLI application with metadata and execution."""

    def __init__(self, *, author, title, description):
        self.author = author
        self.title = title
        self.description = description
        self.script_file = Path(sys.argv[0]).resolve()
        self.name = self.script_file.stem
        self.quiet = False
        self.logger = None
        self.args = None

    def build_early_parser(self):
        """Build parser for early arguments (before required input)."""
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--log", action="store_true")
        parser.add_argument("--verbose", "-v", action="count", default=0)
        parser.add_argument(
            "--quiet",
            action="store_true",
            help="Suppress non-error output; runtime errors are still reported",
        )
        parser.add_argument(
            "--completion",
            action="store_true",
            help="Print bash completion script to stdout and exit",
        )
        return parser

    def build_parser(self):
        """Build and return argument parser."""
        parser = argparse.ArgumentParser(description=self.description)
        parser.add_argument("input", help="File or directory to process")
        parser.add_argument("--output", help="Output file or directory")
        parser.add_argument("--recursive", action="store_true", help="Enable recursive directory traversal")
        parser.add_argument("--include", help="Include filter (glob pattern)")
        parser.add_argument("--exclude", help="Exclude filter (glob pattern)")
        parser.add_argument("--dry-run", action="store_true", help="Simulate actions without modifying anything")
        parser.add_argument(
            "--title-case",
            action="store_true",
            help="Convert the filename to Title Case and strip a leading YYYY-MM-DD date",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Replace the existing heading title when the file already starts with a heading",
        )
        parser.add_argument("--log", action="store_true", help="Output log file to terminal")
        parser.add_argument("--verbose", "-v", action="count", default=0, help="Increase verbosity (stackable)")
        parser.add_argument(
            "--quiet",
            action="store_true",
            help="Suppress non-error output; runtime errors are still reported",
        )
        parser.add_argument(
            "--completion",
            action="store_true",
            help="Print bash completion script to stdout and exit",
        )
        return parser

    def hero(self):
        """Print hero to the terminal."""
        Console.alert_primary(self.title)

    def generate_completion(self):
        """Return the bash completion script for this script."""
        return Completion.generate(parser=self.build_parser(), name=self.name)

    def _handle_early_arguments(self):
        """Handle options that must run before the required input is parsed."""
        early_args, _ = self.build_early_parser().parse_known_args()
        self.quiet = early_args.quiet
        Console.quiet = early_args.quiet
        self.logger = Logger(
            verbose=early_args.verbose,
            script_file=self.script_file,
            quiet=early_args.quiet,
        )

        if not self.quiet and early_args.verbose >= 1:
            self.hero()

        if early_args.completion:
            print(self.generate_completion())
            return True

        if early_args.log:
            self.logger.print()
            return True
        return False

    def _configure_handler(self, handler):
        """Apply application-specific arguments to a handler."""
        input_path = Path(self.args.input)
        handler.output_directory = input_path.is_dir()
        handler.input_root = input_path if input_path.is_dir() else input_path.parent

    def run(self, handler_class=None):
        """Run the application with the given handler class."""
        if self._handle_early_arguments():
            return

        self.args = self.build_parser().parse_args()

        if handler_class is None:
            handler_class = MarkdownTitlesHandler
        handler = handler_class(
            logger=self.logger,
            force=self.args.force,
            title_case=self.args.title_case,
        )
        self._configure_handler(handler)

        try:
            file_paths = handler.walk_paths(
                self.args.input,
                recursive=self.args.recursive,
                include=self.args.include,
                exclude=self.args.exclude,
            )
            for file_path in file_paths:
                handler.process_file(
                    file_path,
                    output=self.args.output,
                    dry_run=self.args.dry_run,
                )
        except FileNotFoundError as err:
            Console.error(str(err))
            sys.exit(1)

        self.logger.success(
            f"Updated {handler.files_processed} file(s), skipped {handler.files_skipped} file(s)."
        )
        if handler.errors > 0:
            sys.exit(1)


def main():
    """Run the markdown titles CLI."""
    app = Kernel(
        author="TangoMan75",
        title="Markdown Titles",
        description="Prepend a Markdown title derived from each file name.",
    )
    app.run(MarkdownTitlesHandler)


if __name__ == "__main__":
    main()
