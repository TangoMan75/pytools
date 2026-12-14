#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Import dated markdown backlog files into SQLite and export tasks back to markdown.
"""

import argparse
import datetime
import hashlib
import json
import logging
import re
import shlex
import sqlite3
import sys
import unicodedata
import uuid
from pathlib import Path

#--------------------------------------------------
# Console: semantic output
#--------------------------------------------------


class Console:
    """Console output with semantic coloring and alert blocks."""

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
        """Return (indentation, text, padding)."""
        pad = max(0, padding - len(text))
        return " " * indent, text, " " * pad

    @staticmethod
    def _alert_block(color, *, text):
        text = " ".join(str(text).splitlines())[:63]
        top = f"{Console.EOL}{color}{'':>64}{Console.EOL}"
        middle = f"{color} {text:<63}{Console.EOL}"
        bottom = f"{color}{'':>64}{Console.EOL}\n"
        print(top + middle + bottom, end='')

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
        print(f"{i}{Console.PRIMARY}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def secondary(text, *, indent=0, padding=0):
        """Print text in secondary color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.SECONDARY}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def success(text, *, indent=0, padding=0):
        """Print text in success color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.SUCCESS}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def danger(text, *, indent=0, padding=0):
        """Print text in danger color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.DANGER}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def warning(text, *, indent=0, padding=0):
        """Print text in warning color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.WARNING}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def info(text, *, indent=0, padding=0):
        """Print text in info color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.INFO}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def light(text, *, indent=0, padding=0):
        """Print text in light color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.LIGHT}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def dark(text, *, indent=0, padding=0):
        """Print text in dark color."""
        i, t, p = Console._pad_and_indent(text, indent=indent, padding=padding)
        print(f"{i}{Console.DARK}{t}{Console.DEFAULT}{p}", end='')

    @staticmethod
    def error(message):
        """Print an error message to stderr."""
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
        self.log_dir = self.script_dir / 'log'
        self.log_file = self.log_dir / f"{datetime.date.today().isoformat()}_{self.name}.log"

    def print(self):
        """Print the log file contents to stdout and return whether it exists."""
        if self.log_file.exists():
            if self.verbose > 0:
                Console.info(f"{self.log_file}\n")
            print(self.log_file.read_text(encoding='utf-8'), end='')
            return True
        Console.error(f"\"{self.log_file}\" file not found.")
        return False

    def log(self, message, *, loglevel=0):
        """Log message to file and console with appropriate coloring."""
        self.log_dir.mkdir(parents=True, exist_ok=True)
        level = 'ERROR' if loglevel == 0 else 'SUCCESS' if loglevel == 1 else 'WARNING' if loglevel == 2 else 'INFO'
        timestamp = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S.%f')
        line = f"{timestamp} {level} {message}"
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        if loglevel == 0:
            Console.error(message)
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
        """Discard the log print request."""

    def info(self, message):
        """Discard an informational message."""

    def success(self, message):
        """Discard a success message."""

    def warning(self, message):
        """Discard a warning message."""

    def danger(self, message):
        """Discard an error message."""

#--------------------------------------------------
# Completion: bash completion
#--------------------------------------------------


class Completion:
    """Bash completion script generator for argparse parsers."""

    FILE_KEYS = ("output", "file", "path", "dest")
    GLOB_KEYS = ("include", "exclude", "glob", "pattern")
    NAME_PATTERN = re.compile(r"[^a-zA-Z0-9_]")
    BODIES = {
        "boolean": "            COMPREPLY=()\n",
        "verbose": "            COMPREPLY=( $(compgen -W \"-v -vv -vvv\" -- \"${cur}\") )\n",
        "file": "            COMPREPLY=( $(compgen -f -- \"${cur}\") )\n",
        "glob": "            COMPREPLY=( $(compgen -G \"${cur}*\") )\n",
    }

    @classmethod
    def classify_parser_actions(cls, *, parser):
        """Walk the parser actions and return ``(all_opts, categories)``."""
        all_opts = set()
        categories = {"boolean": [], "verbose": [], "file": [], "glob": []}
        for action in parser._actions:  # noqa: SLF001
            opts = action.option_strings
            if not opts:
                continue
            all_opts.update(opts)
            joined = " ".join(opts).lower()
            if action.nargs == 0 and action.const is True:
                categories["boolean"].extend(opts)
            if action.__class__.__name__ == "_CountAction":
                categories["verbose"].extend(opts)
            if any(key in joined for key in cls.FILE_KEYS):
                categories["file"].extend(opts)
            if any(key in joined for key in cls.GLOB_KEYS):
                categories["glob"].extend(opts)
        return all_opts, categories

    @classmethod
    def render_completion_case(cls, *, option, kind):
        """Return the bash case branch for the given option kind."""
        return f"        {option})\n{cls.BODIES[kind]}            return 0\n            ;;\n"

    @classmethod
    def render_completion_script(cls, *, all_opts, categories, name):
        """Build the final bash completion script string."""
        blocks = []
        for kind, opts in categories.items():
            for option in sorted(set(opts)):
                blocks.append(cls.render_completion_case(option=option, kind=kind))
        option_case = "".join(blocks)
        completion_name = cls.NAME_PATTERN.sub("_", name)
        sorted_opts = sorted(
            all_opts, key=lambda option: (not option.startswith("--"), option.lower())
        )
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

    @classmethod
    def generate(cls, *, parser, name):
        """Return a bash completion script string for the given parser."""
        all_opts, categories = cls.classify_parser_actions(parser=parser)
        return cls.render_completion_script(all_opts=all_opts, categories=categories, name=name)

#--------------------------------------------------
# FileHandler: common path traversal
#--------------------------------------------------


class FileHandler:
    """Base handler with the traversal behavior used by this tool."""

    def __init__(self, *, logger=None):
        self.logger = logger if logger is not None else NullLogger()
        self.files_processed = 0
        self.files_skipped = 0

    @staticmethod
    def walk_paths(input_path, *, recursive=False, include=None, exclude=None):
        """Yield files matching the requested path filters."""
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

    def process_file(self, path, *, output=None, dry_run=False):
        """Process a single file."""
        self.files_skipped += 1

#--------------------------------------------------
# YAML: front matter loading
#--------------------------------------------------


class YamlLoader:
    """Load YAML documents, reporting a missing PyYAML dependency."""

    MISSING_MESSAGE = (
        "PyYAML library not found. Please install it using 'pip install PyYAML'."
    )

    @classmethod
    def ensure_available(cls):
        """Exit with a clear message when PyYAML is not installed."""
        cls._import_module()

    @classmethod
    def load(cls, text):
        """Return ``(data, error)`` for a YAML document."""
        yaml_module = cls._import_module()
        try:
            return yaml_module.safe_load(text), None
        except yaml_module.YAMLError as err:
            return None, err

    @classmethod
    def _import_module(cls):
        try:
            import yaml
        except ImportError:
            Console.error(cls.MISSING_MESSAGE)
            sys.exit(1)
        return yaml

#--------------------------------------------------
# FlaskLoader: web framework loading
#--------------------------------------------------


class FlaskLoader:
    """Load Flask, reporting a missing dependency."""

    MISSING_MESSAGE = (
        "Flask library not found. Please install it using 'pip install Flask'."
    )

    @classmethod
    def ensure_available(cls):
        """Exit with a clear message when Flask is not installed."""
        return cls._import_module()

    @classmethod
    def _import_module(cls):
        try:
            import flask
        except ImportError:
            Console.error(cls.MISSING_MESSAGE)
            sys.exit(1)
        return flask

#--------------------------------------------------
# Slug: filename-safe kebab-case conversion
#--------------------------------------------------


class Slug:
    """Convert display titles to lower-train-case slugs."""

    @staticmethod
    def kebab(value):
        """Lower-train-case: ``"My Tasks"`` -> ``"my-tasks"``."""
        normalized = unicodedata.normalize("NFKD", value or "")
        normalized = normalized.encode("ascii", "ignore").decode("ascii")
        normalized = normalized.lower().strip()
        normalized = re.sub(r"[^a-z0-9]+", "-", normalized)
        return normalized.strip("-")

#--------------------------------------------------
# MarkdownParser: backlog markdown parsing
#--------------------------------------------------


class MarkdownParser:
    """Parse dated backlog files, YAML front matter, sections, and tags."""

    FILENAME_PATTERN = re.compile(
        r"^(?P<date>\d{4}-\d{2}-\d{2})(?:_(?P<slug>.+))?\.md$",
        flags=re.IGNORECASE,
    )
    DEFAULT_SLUG = "default"
    H1_PATTERN = re.compile(
        r"^(?P<date>\d{4}-\d{2}-\d{2})_(?P<slug>.+?)(?:\s+\((?P<list>.+)\))?$"
    )
    TAG_TOKEN_PATTERN = re.compile(r"(?:^|(?<=\s))#([\w-]+)", flags=re.UNICODE)
    TAG_INLINE_PATTERN = re.compile(r"(?:(?<=\s)|^)#[\w-]+", flags=re.UNICODE)
    CODE_FENCE = "```"
    H2_PREFIX = "## "

    @classmethod
    def parse_filename(cls, *, filename):
        """Return date and slug from ``YYYY-MM-DD[_title].md`` or None."""
        match = cls.FILENAME_PATTERN.match(filename)
        if not match:
            return None
        date_value = match.group("date")
        try:
            datetime.datetime.strptime(date_value, "%Y-%m-%d")
        except ValueError:
            return None
        slug = match.group("slug") or cls.DEFAULT_SLUG
        return {"date": date_value, "slug": slug}

    @classmethod
    def split_front_matter(cls, *, content):
        """Split optional YAML front matter from markdown content."""
        lines = content.splitlines()
        if not lines or lines[0].strip() != "---":
            return None, content
        closing = None
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                closing = index
                break
        if closing is None:
            return None, content
        raw_yaml = "\n".join(lines[1:closing])
        data, error = YamlLoader.load(raw_yaml)
        if error is not None:
            raise ValueError(f"invalid YAML front matter: {error}")
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ValueError("YAML front matter must be a mapping")
        body = "\n".join(lines[closing + 1:]).lstrip("\n")
        return data, body

    @classmethod
    def extract_h1(cls, *, body):
        """Return the first H1 heading text outside code fences, if any."""
        in_code = False
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.startswith(cls.CODE_FENCE):
                in_code = not in_code
                continue
            if in_code:
                continue
            if stripped.startswith("# "):
                return stripped[2:].strip()
            if stripped.startswith(cls.H2_PREFIX):
                return None
        return None

    @classmethod
    def split_h2(cls, *, content):
        """Split content into consecutive H2 sections, ignoring code fences."""
        lines = content.splitlines()
        positions = []
        in_code = False
        for index, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith(cls.CODE_FENCE):
                in_code = not in_code
                continue
            if not in_code and stripped.startswith(cls.H2_PREFIX):
                positions.append((index, stripped[len(cls.H2_PREFIX):].strip()))
        sections = []
        for position_index, (line_index, title) in enumerate(positions):
            if position_index + 1 < len(positions):
                next_index = positions[position_index + 1][0]
            else:
                next_index = len(lines)
            body = "\n".join(lines[line_index + 1:next_index]).strip()
            sections.append({"title": title, "body": body})
        return sections

    @classmethod
    def parse_single_section(cls, *, body):
        """Return the first H2 title with the remaining body preserved."""
        lines = body.splitlines()
        in_code = False
        for index, line in enumerate(lines):
            stripped = line.strip()
            if stripped.startswith(cls.CODE_FENCE):
                in_code = not in_code
                continue
            if not in_code and stripped.startswith(cls.H2_PREFIX):
                title = stripped[len(cls.H2_PREFIX):].strip()
                remainder = "\n".join(lines[index + 1:]).strip()
                return title, remainder
        return None, body.strip()

    @classmethod
    def derive_list_title(cls, *, filename_slug, h1):
        """Resolve the task-list title from H1 or filename slug."""
        if h1:
            match = cls.H1_PATTERN.match(h1)
            if match:
                if match.group("list"):
                    return match.group("list").strip()
                return match.group("slug").strip()
        return filename_slug

    @classmethod
    def extract_tags_and_notes(cls, *, body):
        """Extract hashtags and clean markdown notes from a section body."""
        tags = []
        note_lines = []
        in_code = False
        for line in body.splitlines():
            stripped = line.strip()
            if stripped.startswith(cls.CODE_FENCE):
                in_code = not in_code
                note_lines.append(line)
                continue
            if in_code:
                note_lines.append(line)
                continue
            found = cls.TAG_TOKEN_PATTERN.findall(line)
            if not found:
                note_lines.append(line)
                continue
            for tag in found:
                if tag not in tags:
                    tags.append(tag)
            cleaned = cls.TAG_INLINE_PATTERN.sub("", line)
            cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()
            if cleaned:
                note_lines.append(cleaned)
        notes = "\n".join(note_lines).strip()
        return tags, notes

    @staticmethod
    def strip_list_suffix(*, title, list_title):
        """Remove the exported ``(Task List)`` suffix from an H2 title."""
        if title and list_title:
            suffix = f" ({list_title})"
            if title.endswith(suffix):
                return title[:-len(suffix)].strip()
        return title

#--------------------------------------------------
# Entities: GTasks TaskList, Task, Link models
#--------------------------------------------------


class TaskList:
    """Converted GTasks TaskList entity with snake_case fields."""

    def __init__(
        self,
        *,
        id=None,
        google_id=None,
        title=None,
        kind="tasks#taskList",
        etag=None,
        updated=None,
        self_link=None,
    ):
        self.id = id
        self.google_id = google_id
        self.title = title
        self.kind = kind
        self.etag = etag
        self.updated = updated
        self.self_link = self_link

    @classmethod
    def from_row(cls, row):
        """Build a TaskList from a SQLite row."""
        return cls(
            id=row["id"],
            google_id=row["google_id"],
            title=row["title"],
            kind=row["kind"],
            etag=row["etag"],
            updated=row["updated"],
            self_link=row["self_link"],
        )

    def to_dict(self):
        """Serialize the task list to a plain dictionary."""
        return {
            "id": self.id,
            "google_id": self.google_id,
            "title": self.title,
            "kind": self.kind,
            "etag": self.etag,
            "updated": self.updated,
            "self_link": self.self_link,
        }


class Link:
    """Converted GTasks Link entity with snake_case fields."""

    def __init__(
        self,
        *,
        id=None,
        task_id=None,
        description=None,
        link=None,
        type="generic",
    ):
        self.id = id
        self.task_id = task_id
        self.description = description
        self.link = link
        self.type = type

    @classmethod
    def from_row(cls, row):
        """Build a Link from a SQLite row."""
        return cls(
            id=row["id"],
            task_id=row["task_id"],
            description=row["description"],
            link=row["link"],
            type=row["type"],
        )

    def to_dict(self):
        """Serialize the link to a plain dictionary."""
        return {
            "id": self.id,
            "task_id": self.task_id,
            "description": self.description,
            "link": self.link,
            "type": self.type,
        }


class Task:
    """Converted GTasks Task entity with snake_case fields and backlog tags."""

    def __init__(
        self,
        *,
        id=None,
        task_list_id=None,
        google_id=None,
        title=None,
        notes=None,
        status="needsAction",
        kind="tasks#task",
        etag=None,
        position=None,
        due=None,
        completed=None,
        deleted=False,
        hidden=False,
        created=None,
        updated=None,
        self_link=None,
        web_view_link=None,
        date=None,
        task_list=None,
        links=None,
        tags=None,
    ):
        self.id = id
        self.task_list_id = task_list_id
        self.google_id = google_id
        self.title = title
        self.notes = notes
        self.status = status
        self.kind = kind
        self.etag = etag
        self.position = position
        self.due = due
        self.completed = completed
        self.deleted = deleted
        self.hidden = hidden
        self.created = created
        self.updated = updated
        self.self_link = self_link
        self.web_view_link = web_view_link
        self.date = date
        self.task_list = task_list
        self.links = list(links) if links else []
        self.tags = list(tags) if tags else []

    @classmethod
    def from_row(cls, row, *, task_list=None):
        """Build a Task from a SQLite row."""
        return cls(
            id=row["id"],
            task_list_id=row["task_list_id"],
            google_id=row["google_id"],
            title=row["title"],
            notes=row["notes"],
            status=row["status"],
            kind=row["kind"],
            etag=row["etag"],
            position=row["position"],
            due=row["due"],
            completed=row["completed"],
            deleted=bool(row["deleted"]) if row["deleted"] is not None else None,
            hidden=bool(row["hidden"]) if row["hidden"] is not None else None,
            created=row["created"],
            updated=row["updated"],
            self_link=row["self_link"],
            web_view_link=row["web_view_link"],
            date=row["date"],
            task_list=task_list,
        )

    def to_dict(self):
        """Serialize the task and its relations to a plain dictionary."""
        return {
            "id": self.id,
            "task_list_id": self.task_list_id,
            "google_id": self.google_id,
            "title": self.title,
            "notes": self.notes,
            "status": self.status,
            "kind": self.kind,
            "etag": self.etag,
            "position": self.position,
            "due": self.due,
            "completed": self.completed,
            "deleted": self.deleted,
            "hidden": self.hidden,
            "created": self.created,
            "updated": self.updated,
            "self_link": self.self_link,
            "web_view_link": self.web_view_link,
            "date": self.date,
            "task_list": self.task_list.to_dict() if self.task_list is not None else None,
            "links": [link.to_dict() for link in self.links],
            "tags": list(self.tags),
        }

#--------------------------------------------------
# BacklogDatabase: SQLite persistence
#--------------------------------------------------


class BacklogDatabase:
    """SQLite database mirroring the GTasks entities with backlog metadata."""

    SCHEMA = """
CREATE TABLE IF NOT EXISTS task_list (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    google_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    kind TEXT,
    etag TEXT,
    updated TEXT,
    self_link TEXT
);

CREATE TABLE IF NOT EXISTS task (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_list_id INTEGER NOT NULL REFERENCES task_list(id) ON DELETE CASCADE,
    google_id TEXT NOT NULL,
    title TEXT NOT NULL,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'needsAction',
    kind TEXT NOT NULL DEFAULT 'tasks#task',
    etag TEXT,
    position TEXT,
    due TEXT,
    completed TEXT,
    deleted INTEGER,
    hidden INTEGER,
    created TEXT,
    updated TEXT NOT NULL,
    self_link TEXT NOT NULL,
    web_view_link TEXT,
    date TEXT NOT NULL,
    UNIQUE (task_list_id, google_id)
);

CREATE TABLE IF NOT EXISTS link (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL REFERENCES task(id) ON DELETE CASCADE,
    description TEXT,
    link TEXT NOT NULL,
    type TEXT NOT NULL DEFAULT 'generic'
);

CREATE TABLE IF NOT EXISTS task_tag (
    task_id INTEGER NOT NULL REFERENCES task(id) ON DELETE CASCADE,
    tag TEXT NOT NULL,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (task_id, tag)
);

CREATE INDEX IF NOT EXISTS idx_task_date ON task(date);
CREATE INDEX IF NOT EXISTS idx_task_task_list_id ON task(task_list_id);
CREATE INDEX IF NOT EXISTS idx_link_task_id ON link(task_id);
"""

    def __init__(self, *, path):
        self.path = Path(path).expanduser()
        self.connection = None

    def open(self, *, create=True):
        """Open the SQLite database and ensure the schema exists."""
        if create:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        elif not self.path.exists():
            raise FileNotFoundError(f"database not found: {self.path}")
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self.connection.executescript(self.SCHEMA)
        return self

    def close(self):
        """Close the database connection."""
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def find_task_list(self, *, google_id=None, title=None):
        """Find a task list by google_id, then by title."""
        row = None
        if google_id:
            row = self.connection.execute(
                "SELECT * FROM task_list WHERE google_id = ?",
                (google_id,),
            ).fetchone()
        if row is None and title:
            row = self.connection.execute(
                "SELECT * FROM task_list WHERE title = ? ORDER BY id LIMIT 1",
                (title,),
            ).fetchone()
        return TaskList.from_row(row) if row is not None else None

    def upsert_task_list(self, *, task_list):
        """Insert or update a task list and return its local id."""
        existing = self.find_task_list(
            google_id=task_list.google_id,
            title=task_list.title,
        )
        if existing is not None:
            google_id = existing.google_id
            if task_list.google_id and not str(existing.google_id).startswith("local-"):
                google_id = existing.google_id
            elif task_list.google_id:
                google_id = task_list.google_id
            values = (
                google_id,
                task_list.title or existing.title,
                task_list.kind or existing.kind,
                task_list.etag if task_list.etag is not None else existing.etag,
                task_list.updated or existing.updated,
                task_list.self_link or existing.self_link,
                existing.id,
            )
            self.connection.execute(
                """
                UPDATE task_list
                SET google_id = ?, title = ?, kind = ?, etag = ?, updated = ?, self_link = ?
                WHERE id = ?
                """,
                values,
            )
            return existing.id
        cursor = self.connection.execute(
            """
            INSERT INTO task_list (google_id, title, kind, etag, updated, self_link)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                task_list.google_id,
                task_list.title,
                task_list.kind,
                task_list.etag,
                task_list.updated,
                task_list.self_link,
            ),
        )
        return cursor.lastrowid

    def upsert_task(self, *, task):
        """Insert or update a task, replacing its links and tags."""
        if task.task_list is None:
            raise ValueError(f"task '{task.title}' has no task list")
        task.task_list_id = self.upsert_task_list(task_list=task.task_list)
        existing = self.connection.execute(
            """
            SELECT id FROM task
            WHERE task_list_id = ? AND google_id = ?
            """,
            (task.task_list_id, task.google_id),
        ).fetchone()
        return self._save_task(
            task=task,
            task_id=existing["id"] if existing is not None else None,
        )

    def update_task(self, *, task):
        """Update an existing task by local id, replacing its links and tags."""
        if task.id is None:
            raise ValueError(f"task '{task.title}' has no local id")
        if task.task_list is None:
            raise ValueError(f"task '{task.title}' has no task list")
        task.task_list_id = self.upsert_task_list(task_list=task.task_list)
        return self._save_task(task=task, task_id=task.id)

    def get_task(self, *, task_id):
        """Return one hydrated task by local id, or None."""
        row = self.connection.execute(
            "SELECT * FROM task WHERE id = ?",
            (task_id,),
        ).fetchone()
        if row is None:
            return None
        return self._hydrate_tasks(rows=[row])[0]

    def delete_task(self, *, task_id):
        """Delete a task by local id and return whether a row was removed."""
        cursor = self.connection.execute(
            "DELETE FROM task WHERE id = ?",
            (task_id,),
        )
        self.connection.commit()
        return cursor.rowcount > 0

    def _save_task(self, *, task, task_id):
        """Insert or update a task row and replace its links and tags."""
        values = (
            task.task_list_id,
            task.google_id,
            task.title,
            task.notes,
            task.status,
            task.kind,
            task.etag,
            task.position,
            task.due,
            task.completed,
            self._bool_to_db(task.deleted),
            self._bool_to_db(task.hidden),
            task.created,
            task.updated,
            task.self_link,
            task.web_view_link,
            task.date,
        )
        if task_id is not None:
            self.connection.execute(
                """
                UPDATE task
                SET task_list_id = ?, google_id = ?, title = ?, notes = ?, status = ?,
                    kind = ?, etag = ?, position = ?, due = ?, completed = ?,
                    deleted = ?, hidden = ?, created = ?, updated = ?, self_link = ?,
                    web_view_link = ?, date = ?
                WHERE id = ?
                """,
                values + (task_id,),
            )
        else:
            cursor = self.connection.execute(
                """
                INSERT INTO task (
                    task_list_id, google_id, title, notes, status, kind, etag,
                    position, due, completed, deleted, hidden, created, updated,
                    self_link, web_view_link, date
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            task_id = cursor.lastrowid
        task.id = task_id
        self.connection.execute("DELETE FROM link WHERE task_id = ?", (task_id,))
        for link in task.links:
            self.connection.execute(
                """
                INSERT INTO link (task_id, description, link, type)
                VALUES (?, ?, ?, ?)
                """,
                (
                    task_id,
                    link.description,
                    link.link,
                    link.type or "generic",
                ),
            )
        self.connection.execute("DELETE FROM task_tag WHERE task_id = ?", (task_id,))
        for position, tag in enumerate(task.tags):
            self.connection.execute(
                """
                INSERT OR IGNORE INTO task_tag (task_id, tag, position)
                VALUES (?, ?, ?)
                """,
                (task_id, tag, position),
            )
        self.connection.commit()
        return task_id

    ORDER_COLUMNS = {
        "position": "task.position",
        "date": "task.date",
        "alphabetical": "LOWER(task.title)",
        "title": "LOWER(task.title)",
        "alpha": "LOWER(task.title)",
        "created": "task.created",
        "updated": "task.updated",
        "due": "task.due",
        "task_list": "LOWER(task_list.title)",
        "id": "task.id",
    }
    ORDER_ALIASES = {
        "title": "alphabetical",
        "alpha": "alphabetical",
        "task-list": "task_list",
    }
    NULLABLE_ORDER_KEYS = {"position", "created", "updated", "due"}

    def list_tasks(
        self,
        *,
        task_list=None,
        task_list_id=None,
        created=None,
        updated=None,
        due=None,
        created_from=None,
        created_to=None,
        updated_from=None,
        updated_to=None,
        due_from=None,
        due_to=None,
        tags=None,
        title=None,
        status=None,
        order_by="date",
        direction="asc",
    ):
        """Return tasks matching optional filters and ordering.

        ``task_list`` matches a task-list title (case-insensitive) or google_id;
        pass ``task_list_id`` to filter by local id. Date filters accept a
        ``YYYY-MM-DD`` date or an ISO timestamp whose date part is used.
        ``tags`` requires every supplied tag. ``title`` is a partial,
        case-insensitive title match. ``order_by`` accepts ``position``,
        ``date``, ``alphabetical`` (alias ``title``), ``created``, ``updated``,
        ``due``, ``task_list``, or ``id``; ``direction`` is ``asc`` or ``desc``.
        """
        clauses = []
        params = []
        if task_list_id is not None:
            clauses.append("task.task_list_id = ?")
            params.append(task_list_id)
        if task_list is not None:
            if isinstance(task_list, int) and not isinstance(task_list, bool):
                clauses.append("task.task_list_id = ?")
                params.append(task_list)
            else:
                clauses.append(
                    "(LOWER(task_list.title) = LOWER(?) OR task_list.google_id = ?)"
                )
                params.extend([str(task_list), str(task_list)])
        date_filters = (
            ("created", created, None, None),
            ("updated", updated, None, None),
            ("due", due, None, None),
            ("created", None, created_from, created_to),
            ("updated", None, updated_from, updated_to),
            ("due", None, due_from, due_to),
        )
        for column, exact_value, range_start, range_end in date_filters:
            if exact_value is not None:
                normalized = self._normalize_filter_date(value=exact_value, name=column)
                clauses.append(f"substr(task.{column}, 1, 10) = ?")
                params.append(normalized)
            if range_start is not None:
                normalized_start = self._normalize_filter_date(
                    value=range_start, name=f"{column}_from"
                )
                clauses.append(f"substr(task.{column}, 1, 10) >= ?")
                params.append(normalized_start)
            if range_end is not None:
                normalized_end = self._normalize_filter_date(
                    value=range_end, name=f"{column}_to"
                )
                clauses.append(f"substr(task.{column}, 1, 10) <= ?")
                params.append(normalized_end)
        for column, start_value, end_value in (
            ("created", created_from, created_to),
            ("updated", updated_from, updated_to),
            ("due", due_from, due_to),
        ):
            if start_value is not None and end_value is not None:
                start_date = self._normalize_filter_date(value=start_value, name=f"{column}_from")
                end_date = self._normalize_filter_date(value=end_value, name=f"{column}_to")
                if start_date > end_date:
                    raise ValueError(f"{column}_from must be before or equal to {column}_to")
        for tag in self._normalize_tags(tags=tags):
            clauses.append(
                "EXISTS (SELECT 1 FROM task_tag WHERE task_tag.task_id = task.id "
                "AND LOWER(task_tag.tag) = LOWER(?))"
            )
            params.append(tag)
        if title is not None:
            title_text = str(title).strip()
            if title_text:
                escaped = self._escape_like(value=title_text.lower())
                clauses.append("LOWER(task.title) LIKE ? ESCAPE '!'")
                params.append(f"%{escaped}%")
        if status is not None:
            clauses.append("task.status = ?")
            params.append(str(status))
        where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order_clause = self._order_clause(order_by=order_by, direction=direction)
        query = f"""
            SELECT task.*
            FROM task
            LEFT JOIN task_list ON task_list.id = task.task_list_id
            {where_clause}
            ORDER BY {order_clause}
        """
        rows = self.connection.execute(query, params).fetchall()
        return self._hydrate_tasks(rows=rows)

    def _hydrate_tasks(self, *, rows):
        """Hydrate task rows with their task list, links, and tags."""
        tasks = []
        for row in rows:
            task_list = None
            if row["task_list_id"] is not None:
                list_row = self.connection.execute(
                    "SELECT * FROM task_list WHERE id = ?",
                    (row["task_list_id"],),
                ).fetchone()
                if list_row is not None:
                    task_list = TaskList.from_row(list_row)
            task = Task.from_row(row, task_list=task_list)
            link_rows = self.connection.execute(
                "SELECT * FROM link WHERE task_id = ? ORDER BY id",
                (task.id,),
            ).fetchall()
            task.links = [Link.from_row(link_row) for link_row in link_rows]
            tag_rows = self.connection.execute(
                "SELECT tag FROM task_tag WHERE task_id = ? ORDER BY position, tag",
                (task.id,),
            ).fetchall()
            task.tags = [tag_row["tag"] for tag_row in tag_rows]
            tasks.append(task)
        return tasks

    def _order_clause(self, *, order_by, direction):
        """Validate ordering options and build a SQL ORDER BY clause."""
        key = str(order_by if order_by is not None else "date").strip().lower()
        key = self.ORDER_ALIASES.get(key, key)
        if key not in self.ORDER_COLUMNS:
            allowed = ", ".join(sorted(self.ORDER_COLUMNS))
            raise ValueError(f"invalid order_by '{order_by}'; expected one of: {allowed}")
        direction_value = str(direction if direction is not None else "asc").strip().lower()
        if direction_value not in {"asc", "desc"}:
            raise ValueError(f"invalid direction '{direction}'; expected 'asc' or 'desc'")
        column = self.ORDER_COLUMNS[key]
        sql_direction = direction_value.upper()
        parts = []
        if key in self.NULLABLE_ORDER_KEYS:
            parts.append(f"({column} IS NULL) ASC")
        parts.append(f"{column} {sql_direction}")
        if key == "position":
            parts.extend(["task.date ASC", "task.id ASC"])
        elif key in {"date", "alphabetical", "created", "updated", "due", "id"}:
            parts.append("task.id ASC")
        elif key == "task_list":
            parts.extend(["task.date ASC", "task.id ASC"])
        return ", ".join(parts)

    @staticmethod
    def _normalize_filter_date(*, value, name):
        """Validate a date filter and return its ``YYYY-MM-DD`` date part."""
        if isinstance(value, datetime.datetime):
            return value.date().isoformat()
        if isinstance(value, datetime.date):
            return value.isoformat()
        text = str(value).strip()
        date_text = text[:10]
        try:
            datetime.datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError as err:
            raise ValueError(f"invalid {name} date: {value}") from err
        return date_text

    @staticmethod
    def _normalize_tags(*, tags):
        """Normalize tag filters into a deduplicated list without ``#``."""
        if tags is None:
            return []
        items = []
        if isinstance(tags, str):
            raw_values = [tags]
        elif isinstance(tags, (list, tuple, set)):
            raw_values = list(tags)
        else:
            raw_values = [str(tags)]
        for raw in raw_values:
            if raw is None:
                continue
            for part in re.split(r"[\s,]+", str(raw)):
                cleaned = part.strip().lstrip("#")
                if cleaned and cleaned not in items:
                    items.append(cleaned)
        return items

    @staticmethod
    def _escape_like(*, value):
        """Escape SQL LIKE wildcard characters using ``!`` as escape."""
        return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")

    @staticmethod
    def _bool_to_db(value):
        """Convert a nullable boolean into a SQLite value."""
        if value is None:
            return None
        return 1 if value else 0

    def count_tasks(self):
        """Return the number of stored tasks."""
        row = self.connection.execute("SELECT COUNT(*) AS total FROM task").fetchone()
        return row["total"]

#--------------------------------------------------
# BacklogImporter: parse markdown and populate database
#--------------------------------------------------


class BacklogImporter(FileHandler):
    """Import dated backlog markdown files into a SQLite database."""

    MARKDOWN_SUFFIX = ".md"

    def __init__(self, *, logger=None, database=None):
        super().__init__(logger=logger)
        self.database = database
        self.tasks_imported = 0

    def process_file(self, path, *, output=None, dry_run=False):
        """Parse one backlog markdown file and upsert its tasks."""
        if path.suffix.lower() != self.MARKDOWN_SUFFIX:
            self.logger.warning(f"Skipping non-markdown file: {path}")
            self.files_skipped += 1
            return
        filename_match = MarkdownParser.parse_filename(filename=path.name)
        if filename_match is None:
            self.logger.warning(f"Skipping file without YYYY-MM-DD.md or YYYY-MM-DD_title.md name: {path}")
            self.files_skipped += 1
            return
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as err:
            self.logger.warning(f"Skipping unreadable file {path}: {err}")
            self.files_skipped += 1
            return
        try:
            front_matter, body = MarkdownParser.split_front_matter(content=content)
        except ValueError as err:
            self.logger.warning(f"Skipping {path}: {err}")
            self.files_skipped += 1
            return
        file_date = filename_match["date"]
        filename_slug = filename_match["slug"]
        h1 = MarkdownParser.extract_h1(body=body)
        if front_matter is not None:
            tasks = self._build_front_matter_tasks(
                path=path,
                file_date=file_date,
                filename_slug=filename_slug,
                h1=h1,
                front_matter=front_matter,
                body=body,
            )
        else:
            tasks = self._build_simple_tasks(
                file_date=file_date,
                filename_slug=filename_slug,
                h1=h1,
                body=body,
            )
        if not tasks:
            self.logger.warning(f"No tasks found in: {path}")
            self.files_skipped += 1
            return
        for task in tasks:
            if not dry_run:
                if self.database is None:
                    raise ValueError("database is required when not in dry-run mode")
                self.database.upsert_task(task=task)
            self.tasks_imported += 1
            self.logger.info(f"Imported task: {task.title}")
        self.files_processed += 1

    def _build_simple_tasks(self, *, file_date, filename_slug, h1, body):
        """Build tasks from a plain backlog file without front matter."""
        sections = MarkdownParser.split_h2(content=body)
        if not sections:
            return []
        list_title = MarkdownParser.derive_list_title(
            filename_slug=filename_slug,
            h1=h1,
        )
        timestamp = f"{file_date}T00:00:00Z"
        list_google_id = self._local_id(kind="task_list", key=list_title)
        task_list = TaskList(
            google_id=list_google_id,
            title=list_title,
            kind="tasks#taskList",
            updated=timestamp,
            self_link=f"https://backlog.local/tasklists/{list_google_id}",
        )
        tasks = []
        for index, section in enumerate(sections):
            tags, notes = MarkdownParser.extract_tags_and_notes(body=section["body"])
            title = section["title"]
            if not title:
                self.logger.warning("Skipping section without title")
                continue
            task_google_id = self._local_id(
                kind="task",
                key=f"{list_google_id}|{file_date}|{title}|{index}",
            )
            tasks.append(Task(
                google_id=task_google_id,
                title=title,
                notes=notes or None,
                status="needsAction",
                kind="tasks#task",
                position=f"{index + 1:020d}",
                deleted=False,
                hidden=False,
                created=timestamp,
                updated=timestamp,
                self_link=f"https://backlog.local/tasks/{task_google_id}",
                date=file_date,
                task_list=task_list,
                tags=tags,
            ))
        return tasks

    def _build_front_matter_tasks(
        self,
        *,
        path,
        file_date,
        filename_slug,
        h1,
        front_matter,
        body,
    ):
        """Build the single task described by one front-matter markdown file."""
        raw_task_list = front_matter.get("task_list")
        if isinstance(raw_task_list, dict):
            list_title = self._text(raw_task_list.get("title"))
            list_google_id = self._text(raw_task_list.get("google_id"))
        else:
            list_title = None
            list_google_id = None
        if not list_title:
            list_title = MarkdownParser.derive_list_title(
                filename_slug=filename_slug,
                h1=h1,
            )
        if not list_google_id:
            list_google_id = self._local_id(kind="task_list", key=list_title)
        section_title, section_body = MarkdownParser.parse_single_section(body=body)
        tags, notes = MarkdownParser.extract_tags_and_notes(body=section_body)
        extra_tags = front_matter.get("tags")
        if isinstance(extra_tags, list):
            for tag in extra_tags:
                cleaned = str(tag).lstrip("#")
                if cleaned and cleaned not in tags:
                    tags.append(cleaned)
        elif isinstance(extra_tags, str):
            for tag in extra_tags.replace(",", " ").split():
                cleaned = tag.lstrip("#")
                if cleaned and cleaned not in tags:
                    tags.append(cleaned)
        title = self._text(front_matter.get("title"))
        if not title and section_title:
            title = MarkdownParser.strip_list_suffix(
                title=section_title,
                list_title=list_title,
            )
        if not title:
            title = filename_slug
        google_id = self._text(front_matter.get("google_id"))
        if not google_id:
            google_id = self._local_id(
                kind="task",
                key=f"{list_google_id}|{file_date}|{title}|0",
            )
        timestamp = f"{file_date}T00:00:00Z"
        updated = self._normalize_time(front_matter.get("updated")) or timestamp
        created = self._normalize_time(front_matter.get("created")) or timestamp
        self_link = self._text(front_matter.get("self_link"))
        if not self_link:
            self_link = f"https://backlog.local/tasks/{google_id}"
        position = front_matter.get("position")
        if position is not None:
            position = str(position)
        notes_value = self._text(front_matter.get("notes"))
        task_list = TaskList(
            google_id=list_google_id,
            title=list_title,
            kind="tasks#taskList",
            updated=updated,
            self_link=f"https://backlog.local/tasklists/{list_google_id}",
        )
        task = Task(
            google_id=google_id,
            title=title,
            notes=notes if notes else notes_value,
            status=self._text(front_matter.get("status")) or "needsAction",
            kind=self._text(front_matter.get("kind")) or "tasks#task",
            etag=self._text(front_matter.get("etag")),
            position=position,
            due=self._normalize_time(front_matter.get("due")),
            completed=self._normalize_time(front_matter.get("completed")),
            deleted=self._bool(front_matter.get("deleted"), default=False),
            hidden=self._bool(front_matter.get("hidden"), default=False),
            created=created,
            updated=updated,
            self_link=self_link,
            web_view_link=self._text(front_matter.get("web_view_link")),
            date=file_date,
            task_list=task_list,
            links=self._build_links(front_matter.get("links")),
            tags=tags,
        )
        self.logger.info(f"Parsed front matter task from {path}")
        return [task]

    @classmethod
    def _build_links(cls, raw_links):
        """Convert front matter link mappings into Link entities."""
        links = []
        if not isinstance(raw_links, list):
            return links
        for item in raw_links:
            if not isinstance(item, dict):
                continue
            link_value = cls._text(item.get("link"))
            if not link_value:
                continue
            links.append(Link(
                description=cls._text(item.get("description")),
                link=link_value,
                type=cls._text(item.get("type")) or "generic",
            ))
        return links

    @staticmethod
    def _local_id(*, kind, key):
        """Build a deterministic local identifier for generated records."""
        digest = hashlib.sha256(f"{kind}|{key}".encode("utf-8")).hexdigest()[:32]
        return f"local-{digest}"

    @staticmethod
    def _text(value):
        """Return a trimmed string or None for scalar YAML values."""
        if value is None:
            return None
        if isinstance(value, (datetime.datetime, datetime.date)):
            return value.isoformat()
        text = str(value).strip()
        return text or None

    @staticmethod
    def _normalize_time(value):
        """Normalize a YAML timestamp value to an RFC 3339 string."""
        if value is None:
            return None
        if isinstance(value, datetime.datetime):
            if value.tzinfo is not None:
                value = value.astimezone(datetime.timezone.utc)
            return value.strftime("%Y-%m-%dT%H:%M:%SZ")
        if isinstance(value, datetime.date):
            return f"{value.isoformat()}T00:00:00Z"
        text = str(value).strip()
        if not text:
            return None
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return f"{text}T00:00:00Z"
        return text

    @staticmethod
    def _bool(value, *, default=False):
        """Convert YAML scalar booleans to Python booleans."""
        if value is None:
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes", "y", "on"}
        return bool(value)

#--------------------------------------------------
# BacklogRenderer: render tasks as markdown files
#--------------------------------------------------


class BacklogRenderer:
    """Render task entities as dated front-matter markdown files."""

    @classmethod
    def render_task(cls, *, task):
        """Render one task as a complete markdown document."""
        lines = ["---"]
        lines.extend(cls._render_front_matter(task=task))
        lines.append("---")
        lines.append("")
        date_value = task.date or (task.created or "")[:10] or "undated"
        list_title = task.task_list.title if task.task_list else ""
        list_slug = Slug.kebab(list_title) or "untitled"
        heading = f"{date_value}_{list_slug}"
        if list_title:
            heading += f" ({list_title})"
        lines.append(f"# {heading}")
        lines.append("")
        task_heading = task.title or "Untitled"
        if list_title:
            task_heading += f" ({list_title})"
        lines.append(f"## {task_heading}")
        lines.append("")
        if task.tags:
            lines.append(" ".join(f"#{tag}" for tag in task.tags))
            lines.append("")
        notes = (task.notes or "").strip()
        if notes:
            lines.append(notes)
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    @classmethod
    def _render_front_matter(cls, *, task):
        """Render the YAML front matter lines for a task."""
        task_list = task.task_list
        lines = [
            f"google_id: {cls._quote(task.google_id)}",
            f"title: {cls._quote(task.title)}",
            f"status: {task.status or 'needsAction'}",
            f"kind: {task.kind or 'tasks#task'}",
            f"etag: {cls._nullable_quote(task.etag)}",
            f"position: {cls._nullable_quote(task.position)}",
            f"due: {cls._nullable_quote(task.due)}",
            f"completed: {cls._nullable_quote(task.completed)}",
            f"deleted: {cls._bool(task.deleted)}",
            f"hidden: {cls._bool(task.hidden)}",
            f"created: {cls._nullable_quote(task.created)}",
            f"updated: {cls._nullable_quote(task.updated)}",
            f"self_link: {cls._nullable_quote(task.self_link)}",
            f"web_view_link: {cls._nullable_quote(task.web_view_link)}",
        ]
        if task_list is not None:
            lines.append("task_list:")
            lines.append(f"  google_id: {cls._quote(task_list.google_id)}")
            lines.append(f"  title: {cls._quote(task_list.title)}")
        else:
            lines.append("task_list: null")
        if task.links:
            lines.append("links:")
            for link in task.links:
                lines.append(f"  - description: {cls._nullable_quote(link.description)}")
                lines.append(f"    link: {cls._quote(link.link)}")
                lines.append(f"    type: {link.type or 'generic'}")
        else:
            lines.append("links: []")
        return lines

    @staticmethod
    def _quote(value):
        """Render a YAML scalar as a JSON-quoted string."""
        if value is None:
            return "null"
        return json.dumps(str(value), ensure_ascii=False)

    @classmethod
    def _nullable_quote(cls, value):
        """Render a nullable scalar as a quoted string or null."""
        if value is None:
            return "null"
        return cls._quote(value)

    @staticmethod
    def _bool(value):
        """Render a nullable boolean as YAML."""
        if value is None:
            return "null"
        return "true" if value else "false"

    @classmethod
    def filename(cls, *, task, used_names):
        """Return a unique dated markdown filename for a task."""
        date_value = task.date or (task.created or "")[:10] or "undated"
        list_title = task.task_list.title if task.task_list else "untitled"
        list_slug = Slug.kebab(list_title) or "untitled"
        task_slug = Slug.kebab(task.title) or "untitled"
        base = f"{date_value}_{list_slug}_{task_slug}"
        candidate = f"{base}.md"
        if candidate in used_names:
            counter = 1
            while f"{base}_{counter}.md" in used_names:
                counter += 1
            candidate = f"{base}_{counter}.md"
        used_names.add(candidate)
        return candidate

#--------------------------------------------------
# BacklogExporter: write database tasks to markdown
#--------------------------------------------------


class BacklogExporter:
    """Export every task from the database into markdown files."""

    def __init__(self, *, logger=None, database=None):
        self.logger = logger if logger is not None else NullLogger()
        self.database = database
        self.tasks_exported = 0

    def export(self, *, destination, dry_run=False):
        """Write one markdown file per task into the destination directory."""
        destination_path = Path(destination)
        if destination_path.exists() and not destination_path.is_dir():
            raise ValueError(f"output path is not a directory: {destination_path}")
        tasks = self.database.list_tasks()
        used_names = set()
        for task in tasks:
            filename = BacklogRenderer.filename(task=task, used_names=used_names)
            output_path = destination_path / filename
            content = BacklogRenderer.render_task(task=task)
            if dry_run:
                self.logger.info(f"[DRY RUN] Would create: {output_path}")
            else:
                destination_path.mkdir(parents=True, exist_ok=True)
                output_path.write_text(content, encoding="utf-8")
                self.logger.info(f"Exported: {output_path}")
            self.tasks_exported += 1
        return self.tasks_exported

#--------------------------------------------------
# BacklogListRenderer: render query results
#--------------------------------------------------


class BacklogListRenderer:
    """Render queried tasks as markdown or dictionaries."""

    @classmethod
    def render_markdown(cls, *, tasks):
        """Render tasks as a markdown listing."""
        if not tasks:
            return "# Backlog tasks\n\n_No tasks._\n"
        lines = ["# Backlog tasks", ""]
        for task in tasks:
            lines.append(f"## {task.title or 'Untitled'}")
            lines.append("")
            list_title = task.task_list.title if task.task_list else ""
            metadata = []
            if list_title:
                metadata.append(f"- **List:** {list_title}")
            if task.date:
                metadata.append(f"- **Date:** {task.date}")
            if task.status:
                metadata.append(f"- **Status:** {task.status}")
            if task.position:
                metadata.append(f"- **Position:** {task.position}")
            if task.due:
                metadata.append(f"- **Due:** {task.due}")
            if task.created:
                metadata.append(f"- **Created:** {task.created}")
            if task.updated:
                metadata.append(f"- **Updated:** {task.updated}")
            if task.tags:
                metadata.append(f"- **Tags:** {' '.join(f'#{tag}' for tag in task.tags)}")
            lines.extend(metadata)
            notes = (task.notes or "").strip()
            if notes:
                lines.append("")
                lines.append(notes)
            lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    @classmethod
    def render_json(cls, *, tasks):
        """Render tasks as a JSON array of dictionaries."""
        return json.dumps([task.to_dict() for task in tasks], ensure_ascii=False)

#--------------------------------------------------
# BacklogApi: Flask JSON HTTP API
#--------------------------------------------------


class BacklogApi:
    """Flask application exposing task queries and edits as JSON."""

    DEFAULT_HOST = "127.0.0.1"
    DEFAULT_PORT = 8000
    TASK_FIELDS = frozenset({
        "google_id",
        "title",
        "notes",
        "status",
        "kind",
        "etag",
        "position",
        "due",
        "completed",
        "deleted",
        "hidden",
        "created",
        "updated",
        "self_link",
        "web_view_link",
        "date",
        "task_list",
        "links",
        "tags",
    })

    @classmethod
    def create_app(cls, *, database_path, logger=None):
        """Validate the database and return a configured Flask application."""
        database_path = Path(database_path).expanduser()
        if not database_path.exists():
            raise FileNotFoundError(f"database not found: {database_path}")
        logger = logger if logger is not None else NullLogger()
        flask_module = FlaskLoader.ensure_available()
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        app = flask_module.Flask(__name__)
        app.json.ensure_ascii = False

        @app.after_request
        def log_request(response):
            """Route HTTP access logs through the application logger."""
            logger.info(
                f"{flask_module.request.method} "
                f"{flask_module.request.path} "
                f"{response.status_code}"
            )
            return response

        @app.route("/tasks", methods=["GET", "POST"], strict_slashes=False)
        @app.route("/api/tasks", methods=["GET", "POST"], strict_slashes=False)
        def tasks():
            """List tasks or create one from a JSON object."""
            if flask_module.request.method == "POST":
                try:
                    payload = cls._json_body(flask_module.request)
                    task = cls._create_task(
                        database_path=database_path,
                        payload=payload,
                    )
                except (ValueError, sqlite3.Error, OSError) as err:
                    return cls._error_response(err)
                return task.to_dict(), 201
            try:
                params = cls._task_query_params(query=flask_module.request.args)
                rows = cls._query_tasks(database_path=database_path, params=params)
            except (ValueError, sqlite3.Error, OSError) as err:
                return cls._error_response(err)
            return [task.to_dict() for task in rows]

        @app.route(
            "/tasks/<int:task_id>",
            methods=["GET", "PUT", "PATCH", "DELETE"],
            strict_slashes=False,
        )
        @app.route(
            "/api/tasks/<int:task_id>",
            methods=["GET", "PUT", "PATCH", "DELETE"],
            strict_slashes=False,
        )
        def task_detail(task_id):
            """Read, update, or delete one task."""
            method = flask_module.request.method
            try:
                if method == "GET":
                    task = cls._get_task(
                        database_path=database_path,
                        task_id=task_id,
                    )
                    if task is None:
                        return {"error": "task not found"}, 404
                    return task.to_dict()
                if method == "DELETE":
                    deleted = cls._delete_task(
                        database_path=database_path,
                        task_id=task_id,
                    )
                    if not deleted:
                        return {"error": "task not found"}, 404
                    return "", 204
                payload = cls._json_body(flask_module.request)
                task = cls._update_task(
                    database_path=database_path,
                    task_id=task_id,
                    payload=payload,
                )
                if task is None:
                    return {"error": "task not found"}, 404
                return task.to_dict()
            except (ValueError, sqlite3.Error, OSError) as err:
                return cls._error_response(err)

        @app.errorhandler(404)
        def not_found(_error):
            """Return a JSON 404 response."""
            return {"error": "not found"}, 404

        @app.errorhandler(405)
        def method_not_allowed(_error):
            """Return a JSON 405 response."""
            return {"error": "method not allowed"}, 405

        return app

    @staticmethod
    def _error_response(err):
        """Convert a handled exception into a JSON error response."""
        if isinstance(err, ValueError):
            status = 400
        elif isinstance(err, sqlite3.IntegrityError):
            status = 409
        elif isinstance(err, FileNotFoundError):
            status = 503
        else:
            status = 500
        return {"error": str(err)}, status

    @staticmethod
    def _json_body(request_obj):
        """Return a JSON object request body or raise ValueError."""
        payload = request_obj.get_json(silent=True)
        if not isinstance(payload, dict):
            raise ValueError("request body must be a JSON object")
        return payload

    @classmethod
    def _validate_payload(cls, *, payload):
        """Reject task fields not supported by the API."""
        unknown = sorted(set(payload) - cls.TASK_FIELDS)
        if unknown:
            raise ValueError(f"unknown task field(s): {', '.join(unknown)}")

    @staticmethod
    def _text(value, *, name="value"):
        """Return a trimmed scalar string or None."""
        if value is None:
            return None
        if isinstance(value, (dict, list, tuple, set)):
            raise ValueError(f"{name} must be a string")
        text = str(value).strip()
        return text or None

    @classmethod
    def _normalize_time(cls, value, *, name="timestamp"):
        """Normalize a date or timestamp value to an RFC 3339 string."""
        text = cls._text(value, name=name)
        if text is None:
            return None
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return f"{text}T00:00:00Z"
        try:
            datetime.datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError as err:
            raise ValueError(f"invalid {name}: {value}") from err
        return text

    @classmethod
    def _normalize_date(cls, value, *, name="date"):
        """Validate a date value and return its ``YYYY-MM-DD`` date part."""
        text = cls._text(value, name=name)
        if text is None:
            return None
        date_text = text[:10]
        try:
            datetime.datetime.strptime(date_text, "%Y-%m-%d")
        except ValueError as err:
            raise ValueError(f"invalid {name} date: {value}") from err
        return date_text

    @staticmethod
    def _normalize_bool(value):
        """Convert a JSON boolean-like value to a boolean."""
        if value is None:
            return False
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered in {"true", "1", "yes", "y", "on"}:
                return True
            if lowered in {"false", "0", "no", "n", "off", ""}:
                return False
            raise ValueError(f"invalid boolean: {value}")
        if isinstance(value, (int, float)):
            return bool(value)
        raise ValueError(f"invalid boolean: {value}")

    @staticmethod
    def _normalize_tags(value):
        """Normalize tag input into a deduplicated list without ``#``."""
        if value is None:
            return []
        if isinstance(value, str):
            raw_items = [value]
        elif isinstance(value, list):
            raw_items = list(value)
        else:
            raise ValueError("tags must be a list of strings or a string")
        tags = []
        for raw in raw_items:
            if raw is None:
                continue
            if isinstance(raw, (dict, list)):
                raise ValueError("tags must be strings")
            for part in re.split(r"[\s,]+", str(raw)):
                cleaned = part.strip().lstrip("#")
                if cleaned and cleaned not in tags:
                    tags.append(cleaned)
        return tags

    @classmethod
    def _normalize_links(cls, value):
        """Convert JSON link mappings into Link entities."""
        if value is None:
            return []
        if not isinstance(value, list):
            raise ValueError("links must be a list")
        links = []
        for item in value:
            if not isinstance(item, dict):
                raise ValueError("each link must be an object")
            link_value = cls._text(item.get("link"), name="link")
            if not link_value:
                raise ValueError("link URL is required")
            links.append(Link(
                description=cls._text(item.get("description"), name="description"),
                link=link_value,
                type=cls._text(item.get("type"), name="type") or "generic",
            ))
        return links

    @staticmethod
    def _local_id(*, kind, key):
        """Build a deterministic local identifier for generated records."""
        digest = hashlib.sha256(f"{kind}|{key}".encode("utf-8")).hexdigest()[:32]
        return f"local-{digest}"

    @staticmethod
    def _now():
        """Return the current UTC timestamp as an RFC 3339 string."""
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    @classmethod
    def _task_list_from_payload(cls, *, payload, database, timestamp):
        """Resolve a task-list string or mapping from the request payload."""
        raw = payload.get("task_list")
        if raw is None:
            title = "Inbox"
            google_id = None
        elif isinstance(raw, str):
            title = cls._text(raw, name="task_list")
            if not title:
                raise ValueError("task_list title is required")
            google_id = None
        elif isinstance(raw, dict):
            title = cls._text(raw.get("title"), name="task_list.title")
            google_id = cls._text(raw.get("google_id"), name="task_list.google_id")
            if not title and google_id:
                existing = database.find_task_list(google_id=google_id)
                if existing is not None:
                    title = existing.title
            if not title:
                raise ValueError("task_list title is required")
        else:
            raise ValueError("task_list must be a string or object")
        if not google_id:
            existing = database.find_task_list(title=title)
            if existing is not None:
                google_id = existing.google_id
            else:
                google_id = cls._local_id(kind="task_list", key=title)
        return TaskList(
            google_id=google_id,
            title=title,
            kind="tasks#taskList",
            updated=timestamp,
            self_link=f"https://backlog.local/tasklists/{google_id}",
        )

    @classmethod
    def _build_task(cls, *, payload, database):
        """Build a new Task entity from a JSON payload."""
        cls._validate_payload(payload=payload)
        title = cls._text(payload.get("title"), name="title")
        if not title:
            raise ValueError("title is required")
        now = cls._now()
        created = cls._normalize_time(payload.get("created"), name="created") or now
        updated = cls._normalize_time(payload.get("updated"), name="updated") or now
        date_value = cls._normalize_date(payload.get("date"), name="date")
        if not date_value:
            date_value = created[:10]
        google_id = cls._text(payload.get("google_id"), name="google_id") or f"local-{uuid.uuid4().hex}"
        self_link = cls._text(payload.get("self_link"), name="self_link") or f"https://backlog.local/tasks/{google_id}"
        return Task(
            google_id=google_id,
            title=title,
            notes=cls._text(payload.get("notes"), name="notes"),
            status=cls._text(payload.get("status"), name="status") or "needsAction",
            kind=cls._text(payload.get("kind"), name="kind") or "tasks#task",
            etag=cls._text(payload.get("etag"), name="etag"),
            position=cls._text(payload.get("position"), name="position"),
            due=cls._normalize_time(payload.get("due"), name="due"),
            completed=cls._normalize_time(payload.get("completed"), name="completed"),
            deleted=cls._normalize_bool(payload.get("deleted")),
            hidden=cls._normalize_bool(payload.get("hidden")),
            created=created,
            updated=updated,
            self_link=self_link,
            web_view_link=cls._text(payload.get("web_view_link"), name="web_view_link"),
            date=date_value,
            task_list=cls._task_list_from_payload(
                payload=payload,
                database=database,
                timestamp=updated,
            ),
            links=cls._normalize_links(payload.get("links")),
            tags=cls._normalize_tags(payload.get("tags")),
        )

    @classmethod
    def _apply_task_payload(cls, *, task, payload, database):
        """Apply a partial JSON payload to an existing Task entity."""
        cls._validate_payload(payload=payload)
        if not payload:
            raise ValueError("no task fields supplied")
        if "title" in payload:
            title = cls._text(payload.get("title"), name="title")
            if not title:
                raise ValueError("title cannot be empty")
            task.title = title
        if "google_id" in payload:
            google_id = cls._text(payload.get("google_id"), name="google_id")
            if not google_id:
                raise ValueError("google_id cannot be empty")
            task.google_id = google_id
        if "notes" in payload:
            task.notes = cls._text(payload.get("notes"), name="notes")
        if "status" in payload:
            status = cls._text(payload.get("status"), name="status")
            if not status:
                raise ValueError("status cannot be empty")
            task.status = status
        if "kind" in payload:
            task.kind = cls._text(payload.get("kind"), name="kind") or "tasks#task"
        if "etag" in payload:
            task.etag = cls._text(payload.get("etag"), name="etag")
        if "position" in payload:
            task.position = cls._text(payload.get("position"), name="position")
        if "due" in payload:
            task.due = cls._normalize_time(payload.get("due"), name="due")
        if "completed" in payload:
            task.completed = cls._normalize_time(payload.get("completed"), name="completed")
        if "deleted" in payload:
            task.deleted = cls._normalize_bool(payload.get("deleted"))
        if "hidden" in payload:
            task.hidden = cls._normalize_bool(payload.get("hidden"))
        if "created" in payload:
            created = cls._normalize_time(payload.get("created"), name="created")
            if not created:
                raise ValueError("created cannot be empty")
            task.created = created
        if "updated" in payload:
            updated = cls._normalize_time(payload.get("updated"), name="updated")
            if not updated:
                raise ValueError("updated cannot be empty")
            task.updated = updated
        else:
            task.updated = cls._now()
        if "self_link" in payload:
            task.self_link = (
                cls._text(payload.get("self_link"), name="self_link")
                or f"https://backlog.local/tasks/{task.google_id}"
            )
        if "web_view_link" in payload:
            task.web_view_link = cls._text(payload.get("web_view_link"), name="web_view_link")
        if "date" in payload:
            date_value = cls._normalize_date(payload.get("date"), name="date")
            if not date_value:
                raise ValueError("date cannot be empty")
            task.date = date_value
        if "task_list" in payload:
            task.task_list = cls._task_list_from_payload(
                payload=payload,
                database=database,
                timestamp=task.updated,
            )
        if "links" in payload:
            task.links = cls._normalize_links(payload.get("links"))
        if "tags" in payload:
            task.tags = cls._normalize_tags(payload.get("tags"))

    @staticmethod
    def _single(query, name):
        """Return the last non-empty value of a single query parameter."""
        values = query.getlist(name)
        if not values:
            return None
        value = str(values[-1]).strip()
        return value or None

    @classmethod
    def _task_query_params(cls, *, query):
        """Translate URL query parameters into list_tasks arguments."""
        task_list_id_raw = cls._single(query, "task_list_id")
        task_list_id = None
        if task_list_id_raw is not None:
            try:
                task_list_id = int(task_list_id_raw)
            except ValueError as err:
                raise ValueError("task_list_id must be an integer") from err
        tags = []
        for key in ("tags", "tag"):
            for raw in query.getlist(key):
                if str(raw).strip():
                    tags.append(str(raw))
        return {
            "task_list": cls._single(query, "task_list"),
            "task_list_id": task_list_id,
            "created": cls._single(query, "created"),
            "updated": cls._single(query, "updated"),
            "due": cls._single(query, "due"),
            "created_from": cls._single(query, "created_from"),
            "created_to": cls._single(query, "created_to"),
            "updated_from": cls._single(query, "updated_from"),
            "updated_to": cls._single(query, "updated_to"),
            "due_from": cls._single(query, "due_from"),
            "due_to": cls._single(query, "due_to"),
            "tags": tags or None,
            "title": cls._single(query, "title"),
            "status": cls._single(query, "status"),
            "order_by": cls._single(query, "order_by") or "date",
            "direction": cls._single(query, "direction") or "asc",
        }

    @staticmethod
    def _query_tasks(*, database_path, params):
        """Query the configured SQLite database for matching tasks."""
        database = BacklogDatabase(path=database_path).open(create=False)
        try:
            return database.list_tasks(
                task_list=params["task_list"],
                task_list_id=params["task_list_id"],
                created=params["created"],
                updated=params["updated"],
                due=params["due"],
                created_from=params["created_from"],
                created_to=params["created_to"],
                updated_from=params["updated_from"],
                updated_to=params["updated_to"],
                due_from=params["due_from"],
                due_to=params["due_to"],
                tags=params["tags"],
                title=params["title"],
                status=params["status"],
                order_by=params["order_by"],
                direction=params["direction"],
            )
        finally:
            database.close()

    @classmethod
    def _create_task(cls, *, database_path, payload):
        """Create a task from a JSON payload and return the stored task."""
        database = BacklogDatabase(path=database_path).open(create=False)
        try:
            task = cls._build_task(payload=payload, database=database)
            task_id = database.upsert_task(task=task)
            return database.get_task(task_id=task_id)
        finally:
            database.close()

    @staticmethod
    def _get_task(*, database_path, task_id):
        """Return one stored task by local id, or None."""
        database = BacklogDatabase(path=database_path).open(create=False)
        try:
            return database.get_task(task_id=task_id)
        finally:
            database.close()

    @classmethod
    def _update_task(cls, *, database_path, task_id, payload):
        """Apply a partial update to a stored task and return it."""
        database = BacklogDatabase(path=database_path).open(create=False)
        try:
            task = database.get_task(task_id=task_id)
            if task is None:
                return None
            cls._apply_task_payload(task=task, payload=payload, database=database)
            database.update_task(task=task)
            return database.get_task(task_id=task_id)
        finally:
            database.close()

    @staticmethod
    def _delete_task(*, database_path, task_id):
        """Delete a stored task by local id and return whether it existed."""
        database = BacklogDatabase(path=database_path).open(create=False)
        try:
            return database.delete_task(task_id=task_id)
        finally:
            database.close()

#--------------------------------------------------
# BacklogApp: command-line application
#--------------------------------------------------


class BacklogApp:
    """Command-line application for importing and exporting backlog tasks."""

    AUTHOR = "TangoMan75"
    TITLE = "TangoMan Backlog Manager"
    DESCRIPTION = "Import dated markdown backlog files into SQLite, list tasks, and export tasks to markdown."

    @staticmethod
    def default_database_path():
        """Return the default SQLite database location."""
        return Path.home() / ".local" / "share" / "backlog" / "backlog.db"

    def build_early_parser(self):
        """Build the parser for options accepted before or after a command."""
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--log", action="store_true")
        parser.add_argument("--verbose", "-v", action="count", default=0)
        parser.add_argument("--quiet", action="store_true")
        parser.add_argument("--completion", action="store_true")
        return parser

    def build_common_parser(self):
        """Build the parent parser carrying common options."""
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--log", action="store_true", default=argparse.SUPPRESS, help="Output log file to terminal")
        parser.add_argument("--verbose", "-v", action="count", default=argparse.SUPPRESS, help="Increase verbosity (stackable)")
        parser.add_argument(
            "--quiet",
            action="store_true",
            default=argparse.SUPPRESS,
            help="Suppress non-error output; runtime errors are still reported",
        )
        parser.add_argument(
            "--completion",
            action="store_true",
            default=argparse.SUPPRESS,
            help="Print bash completion script to stdout and exit",
        )
        return parser

    def build_parser(self):
        """Build and return the full argument parser."""
        common = self.build_common_parser()
        parser = argparse.ArgumentParser(description=self.DESCRIPTION, parents=[common])
        parser.set_defaults(verbose=0, quiet=False, log=False, completion=False)
        subparsers = parser.add_subparsers(dest="command", metavar="{import,export,list,serve}")

        import_parser = subparsers.add_parser(
            "import",
            parents=[common],
            help="Populate the SQLite database from backlog markdown files",
            description="Recursively import dated backlog markdown files into SQLite.",
        )
        import_parser.add_argument("input", help="Backlog markdown file or source folder")
        import_parser.add_argument(
            "--database",
            default=str(self.default_database_path()),
            help=f"SQLite database path (default: {self.default_database_path()})",
        )
        import_parser.add_argument(
            "--recursive",
            action="store_true",
            help="Recursively traverse the source folder (enabled)",
        )
        import_parser.add_argument("--include", help="Include filter (glob pattern)")
        import_parser.add_argument("--exclude", help="Exclude filter (glob pattern)")
        import_parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate actions without modifying anything",
        )

        export_parser = subparsers.add_parser(
            "export",
            parents=[common],
            help="Write each SQLite task to its own markdown file",
            description="Export every task from SQLite into dated markdown files.",
        )
        export_parser.add_argument(
            "destination",
            nargs="?",
            help="Destination folder for exported markdown files",
        )
        export_parser.add_argument(
            "--output",
            dest="output",
            help="Destination folder for exported markdown files",
        )
        export_parser.add_argument(
            "--database",
            default=str(self.default_database_path()),
            help=f"SQLite database path (default: {self.default_database_path()})",
        )
        export_parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate actions without modifying anything",
        )

        list_parser = subparsers.add_parser(
            "list",
            parents=[common],
            help="List and filter tasks from SQLite",
            description="List SQLite tasks with filters and ordering.",
        )
        list_parser.add_argument(
            "--database",
            default=str(self.default_database_path()),
            help=f"SQLite database path (default: {self.default_database_path()})",
        )
        list_parser.add_argument("--task-list", dest="task_list", help="Filter by task-list title or google_id")
        list_parser.add_argument("--created", help="Filter by creation date (YYYY-MM-DD)")
        list_parser.add_argument("--updated", help="Filter by update date (YYYY-MM-DD)")
        list_parser.add_argument("--due", help="Filter by due date (YYYY-MM-DD)")
        list_parser.add_argument("--created-from", help="Creation date lower bound (YYYY-MM-DD)")
        list_parser.add_argument("--created-to", help="Creation date upper bound (YYYY-MM-DD)")
        list_parser.add_argument("--updated-from", help="Update date lower bound (YYYY-MM-DD)")
        list_parser.add_argument("--updated-to", help="Update date upper bound (YYYY-MM-DD)")
        list_parser.add_argument("--due-from", help="Due date lower bound (YYYY-MM-DD)")
        list_parser.add_argument("--due-to", help="Due date upper bound (YYYY-MM-DD)")
        list_parser.add_argument(
            "--tag",
            "--tags",
            dest="tags",
            action="append",
            metavar="TAG",
            help="Filter by tag (repeatable, all tags must match)",
        )
        list_parser.add_argument("--title", help="Filter by partial title (case-insensitive)")
        list_parser.add_argument("--status", help="Filter by status (needsAction or completed)")
        list_parser.add_argument(
            "--order-by",
            choices=["position", "date", "alphabetical", "created", "updated", "due", "task_list", "id"],
            default="date",
            help="Sort field (default: date)",
        )
        list_parser.add_argument(
            "--direction",
            choices=["asc", "desc"],
            default="asc",
            help="Sort direction (default: asc)",
        )
        list_parser.add_argument("--md", action="store_true", help="Render results as markdown instead of JSON")

        serve_parser = subparsers.add_parser(
            "serve",
            parents=[common],
            help="Serve the task query API over HTTP as JSON",
            description="Expose GET /tasks as a JSON API with query filters and ordering.",
        )
        serve_parser.add_argument(
            "--database",
            default=str(self.default_database_path()),
            help=f"SQLite database path (default: {self.default_database_path()})",
        )
        serve_parser.add_argument(
            "--host",
            default=BacklogApi.DEFAULT_HOST,
            help=f"Bind host (default: {BacklogApi.DEFAULT_HOST})",
        )
        serve_parser.add_argument(
            "--port",
            type=int,
            default=BacklogApi.DEFAULT_PORT,
            help=f"Bind port (default: {BacklogApi.DEFAULT_PORT})",
        )
        return parser

    def generate_completion(self):
        """Return the bash completion script for this command."""
        return Completion.generate(
            parser=self.build_parser(),
            name=Path(__file__).resolve().stem,
        )

    def run(self, argv=None):
        """Run the command-line application and return the exit code."""
        if argv is None:
            argv = sys.argv[1:]
        argv = list(argv)
        early_args, _ = self.build_early_parser().parse_known_args(argv)
        Console.quiet = early_args.quiet
        logger = Logger(
            verbose=early_args.verbose,
            script_file=Path(__file__).resolve(),
            quiet=early_args.quiet,
        )
        if early_args.completion:
            print(self.generate_completion())
            return 0
        if early_args.log:
            logger.print()
            return 0 if logger.log_file.exists() else 1
        if not early_args.quiet and early_args.verbose >= 1:
            Console.alert_primary(self.TITLE)
        parser = self.build_parser()
        args = parser.parse_args(argv)
        args.verbose = early_args.verbose
        args.quiet = early_args.quiet
        args.log = early_args.log
        args.completion = early_args.completion
        if not args.command:
            parser.error("a command is required: import, export, list, or serve")
        try:
            if args.command == "import":
                return self._run_import(args=args, logger=logger)
            if args.command == "list":
                return self._run_list(args=args, logger=logger)
            if args.command == "serve":
                return self._run_serve(args=args, logger=logger)
            return self._run_export(args=args, logger=logger)
        except FileNotFoundError as err:
            logger.danger(str(err))
            return 1
        except (sqlite3.Error, ValueError, OSError) as err:
            logger.danger(str(err))
            return 1

    def _run_import(self, *, args, logger):
        """Execute the import command."""
        YamlLoader.ensure_available()
        source_path = Path(args.input)
        if not source_path.exists():
            raise FileNotFoundError(f"input path not found: {source_path}")
        database = None
        try:
            if not args.dry_run:
                database = BacklogDatabase(path=args.database).open()
            importer = BacklogImporter(logger=logger, database=database)
            for path in importer.walk_paths(
                source_path,
                recursive=True,
                include=args.include,
                exclude=args.exclude,
            ):
                logger.info(f"Processing {path}")
                importer.process_file(path, output=None, dry_run=args.dry_run)
            if importer.tasks_imported > 0:
                logger.success(
                    f"Imported {importer.tasks_imported} tasks from "
                    f"{importer.files_processed} files"
                )
            else:
                logger.warning("Imported 0 tasks")
            if importer.files_skipped > 0:
                logger.warning(f"Skipped {importer.files_skipped} files")
        finally:
            if database is not None:
                database.close()
        return 0

    def _run_export(self, *, args, logger):
        """Execute the export command."""
        destination = args.output or args.destination
        if not destination:
            raise ValueError("destination directory is required (use positional argument or --output)")
        database_path = Path(args.database).expanduser()
        if not database_path.exists():
            raise FileNotFoundError(f"database not found: {database_path}")
        database = BacklogDatabase(path=database_path).open(create=False)
        try:
            exporter = BacklogExporter(logger=logger, database=database)
            count = exporter.export(destination=destination, dry_run=args.dry_run)
            logger.success(f"Exported {count} tasks to {destination}")
        finally:
            database.close()
        return 0

    def _run_list(self, *, args, logger):
        """Execute the list command."""
        database_path = Path(args.database).expanduser()
        if not database_path.exists():
            raise FileNotFoundError(f"database not found: {database_path}")
        database = BacklogDatabase(path=database_path).open(create=False)
        try:
            tasks = database.list_tasks(
                task_list=args.task_list,
                created=args.created,
                updated=args.updated,
                due=args.due,
                created_from=args.created_from,
                created_to=args.created_to,
                updated_from=args.updated_from,
                updated_to=args.updated_to,
                due_from=args.due_from,
                due_to=args.due_to,
                tags=args.tags,
                title=args.title,
                status=args.status,
                order_by=args.order_by,
                direction=args.direction,
            )
        finally:
            database.close()
        if args.md:
            print(BacklogListRenderer.render_markdown(tasks=tasks), end="")
        else:
            print(BacklogListRenderer.render_json(tasks=tasks))
        return 0

    def _run_serve(self, *, args, logger):
        """Execute the serve command."""
        if args.port < 0 or args.port > 65535:
            raise ValueError(f"invalid port: {args.port}")
        app = BacklogApi.create_app(
            database_path=Path(args.database).expanduser(),
            logger=logger,
        )
        if not args.quiet:
            Console.success(f"Serving backlog API on http://{args.host}:{args.port}/tasks\n")
        try:
            app.run(
                host=args.host,
                port=args.port,
                threaded=True,
                debug=False,
                use_reloader=False,
            )
        except KeyboardInterrupt:
            pass
        return 0

#--------------------------------------------------
# Public API
#--------------------------------------------------


def open_database(*, path=None, create=False):
    """Open a backlog database, using the default location when path is omitted."""
    database_path = Path(path).expanduser() if path is not None else BacklogApp.default_database_path()
    return BacklogDatabase(path=database_path).open(create=create)


def list_tasks(
    *,
    path=None,
    task_list=None,
    task_list_id=None,
    created=None,
    updated=None,
    due=None,
    created_from=None,
    created_to=None,
    updated_from=None,
    updated_to=None,
    due_from=None,
    due_to=None,
    tags=None,
    title=None,
    status=None,
    order_by="date",
    direction="asc",
):
    """List tasks from the default or given database using query filters."""
    database = open_database(path=path, create=False)
    try:
        return database.list_tasks(
            task_list=task_list,
            task_list_id=task_list_id,
            created=created,
            updated=updated,
            due=due,
            created_from=created_from,
            created_to=created_to,
            updated_from=updated_from,
            updated_to=updated_to,
            due_from=due_from,
            due_to=due_to,
            tags=tags,
            title=title,
            status=status,
            order_by=order_by,
            direction=direction,
        )
    finally:
        database.close()


if __name__ == "__main__":
    raise SystemExit(BacklogApp().run())
