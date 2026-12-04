#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Optimize SVG files: remove comments, editor metadata, unused ids and classes,
redundant attributes, and minify numbers, paths, and style declarations.
"""

import argparse
import datetime
import re
import shlex
import sys
from decimal import Decimal
from decimal import InvalidOperation
from decimal import ROUND_HALF_UP
from pathlib import Path

#--------------------------------------------------
# Constants
#--------------------------------------------------

SVG_SUFFIX = ".svg"

NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
NUMBER_RE = re.compile(NUMBER)
NUMBER_LIST_RE = re.compile(rf"^[\s,]*{NUMBER}(?:[\s,]+{NUMBER})*[\s,]*$")
NUMBER_UNIT_RE = re.compile(rf"^\s*({NUMBER})\s*(px|pt|pc|mm|cm|in|em|ex|%)?\s*$")

HEX_COLOR_RE = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})")
RGB_COLOR_RE = re.compile(
    r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})"
    r"\s*(?:,\s*([01](?:\.\d+)?|\.\d+)\s*)?\)",
    re.IGNORECASE,
)

NAMED_COLORS = {
    "black": "#000",
    "white": "#fff",
    "fuchsia": "#f0f",
    "magenta": "#f0f",
    "yellow": "#ff0",
}

ID_REFERENCE_RE = re.compile(r"#([A-Za-z_][\w.:-]*)")
URL_REFERENCE_RE = re.compile(r"url\(\s*['\"]?#([^'\")\s]+)")
HREF_REFERENCE_RE = re.compile(r"(?:xlink:)?href\s*=\s*['\"]#([^'\"]+)['\"]")
CSS_CLASS_RE = re.compile(r"\.([A-Za-z_-][\w-]*)")
CSS_ID_RE = re.compile(r"#([A-Za-z_][\w-]*)")

EDITOR_PREFIXES = (
    "cc",
    "dc",
    "figma",
    "i",
    "illustrator",
    "inkscape",
    "rdf",
    "sketch",
    "sodipodi",
    "x",
)

EDITOR_ATTRIBUTES = ("baseProfile", "enable-background", "version")

TEXT_CONTEXT_ELEMENTS = (
    "a",
    "desc",
    "foreignobject",
    "script",
    "style",
    "text",
    "textpath",
    "title",
    "tspan",
)

COLOR_ATTRIBUTES = {
    "color",
    "fill",
    "flood-color",
    "lighting-color",
    "stop-color",
    "stroke",
}

NUMERIC_ATTRIBUTES = {
    "cx",
    "cy",
    "dx",
    "dy",
    "fill-opacity",
    "font-size",
    "height",
    "kerning",
    "letter-spacing",
    "markerheight",
    "markerwidth",
    "offset",
    "opacity",
    "pathlength",
    "r",
    "refx",
    "refy",
    "rx",
    "ry",
    "startoffset",
    "stop-opacity",
    "stroke-dashoffset",
    "stroke-miterlimit",
    "stroke-opacity",
    "stroke-width",
    "textlength",
    "width",
    "word-spacing",
    "x",
    "x1",
    "x2",
    "y",
    "y1",
    "y2",
}

LIST_ATTRIBUTES = {"points", "stroke-dasharray", "viewbox"}

TRANSFORM_ATTRIBUTES = {"gradienttransform", "patterntransform", "transform"}

DEFINITION_ELEMENTS = {
    "clippath",
    "filter",
    "lineargradient",
    "marker",
    "mask",
    "meshgradient",
    "pattern",
    "radialgradient",
}

ID_LIST_ATTRIBUTES = {
    "aria-activedescendant",
    "aria-controls",
    "aria-describedby",
    "aria-flowto",
    "aria-labelledby",
    "aria-owns",
    "for",
    "headers",
}

#--------------------------------------------------
# Console: Semantic console output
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

    def __getattr__(self, name):
        return lambda *a, **k: None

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
            "verbose": "            COMPREPLY=( $(compgen -W \"-v -vv -vvv\" -- \"${cur}\") )\n",
            "file": "            COMPREPLY=( $(compgen -f -- \"${cur}\") )\n",
            "glob": "            COMPREPLY=( $(compgen -G \"${cur}*\") )\n",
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
# FileHandler: base class for business logic
#--------------------------------------------------


class FileHandler:
    """Base class to extend with your own processing logic."""

    def __init__(self, *, logger=None):
        self.logger = logger if logger is not None else NullLogger()
        self.files_processed = 0
        self.files_skipped = 0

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

        for p in sorted(iterator):
            if not p.is_file():
                continue
            if include and not p.match(include):
                continue
            if exclude and p.match(exclude):
                continue
            yield p

#--------------------------------------------------
# Node: lightweight XML tree
#--------------------------------------------------


class Node:
    """Minimal XML tree node used to rewrite an SVG document."""

    DOCUMENT = "document"
    ELEMENT = "element"
    TEXT = "text"
    CDATA = "cdata"
    COMMENT = "comment"
    DOCTYPE = "doctype"
    PROCESSING = "processing"

    def __init__(self, kind, *, name=None, text=None, parent=None):
        self.kind = kind
        self.name = name
        self.text = text
        self.parent = parent
        self.children = []
        self.attributes = []

    def append(self, child):
        """Append a child node and set its parent."""
        child.parent = self
        self.children.append(child)

    def attribute(self, name, default=None):
        """Return the value of an attribute, or a default."""
        for attr_name, attr_value in self.attributes:
            if attr_name == name:
                return attr_value
        return default

    def set_attribute(self, name, value):
        """Set an attribute, replacing it when it already exists."""
        for pair in self.attributes:
            if pair[0] == name:
                pair[1] = value
                return
        self.attributes.append([name, value])

    def remove_attribute(self, name):
        """Remove an attribute when present."""
        self.attributes = [pair for pair in self.attributes if pair[0] != name]

    def remove(self):
        """Detach this node from its parent."""
        if self.parent is not None:
            self.parent.children = [child for child in self.parent.children if child is not self]
            self.parent = None

    def walk(self):
        """Yield this node and all its descendants."""
        yield self
        for child in self.children:
            yield from child.walk()

    def element_name(self):
        """Return the local element name without its namespace prefix."""
        return self.name.split(":")[-1] if self.name else ""

#--------------------------------------------------
# SvgParser: quote-aware tokenizer and tree builder
#--------------------------------------------------


class SvgParser:
    """Parse SVG text into a lightweight tree without external dependencies."""

    RAWTEXT_ELEMENTS = ("script", "style")
    ATTRIBUTE_RE = re.compile(
        r"\s*([^\s=/>]+)(?:\s*=\s*(\"([^\"]*)\"|'([^']*)'|([^\s\"'>]+)))?"
    )

    def parse(self, text):
        """Return a document node for the given SVG text."""
        document = Node(Node.DOCUMENT)
        stack = [document]
        index = 0
        length = len(text)

        while index < length:
            start = text.find("<", index)
            if start == -1:
                self._append_text(stack[-1], text[index:])
                break
            if start > index:
                self._append_text(stack[-1], text[index:start])

            if text.startswith("<!--", start):
                end = text.find("-->", start + 4)
                if end == -1:
                    raise ValueError("unterminated comment")
                stack[-1].append(Node(Node.COMMENT, text=text[start:end + 3]))
                index = end + 3
            elif text.startswith("<![CDATA[", start):
                end = text.find("]]>", start + 9)
                if end == -1:
                    raise ValueError("unterminated CDATA section")
                stack[-1].append(Node(Node.CDATA, text=text[start + 9:end]))
                index = end + 3
            elif text.startswith("<?", start):
                end = text.find("?>", start + 2)
                if end == -1:
                    raise ValueError("unterminated processing instruction")
                stack[-1].append(Node(Node.PROCESSING, text=text[start:end + 2]))
                index = end + 2
            elif text.startswith("<!", start):
                end = self._find_declaration_end(text, start + 2)
                stack[-1].append(Node(Node.DOCTYPE, text=text[start:end + 1]))
                index = end + 1
            elif text.startswith("</", start):
                end = self._find_tag_end(text, start + 2)
                name = text[start + 2:end].strip()
                if not name:
                    raise ValueError("empty closing tag")
                if len(stack) == 1:
                    raise ValueError(f"unexpected closing tag </{name}>")
                node = stack.pop()
                if node.name != name:
                    raise ValueError(f"unexpected closing tag </{name}> for <{node.name}>")
                index = end + 1
            else:
                end = self._find_tag_end(text, start + 1)
                name, attributes, self_closing = self._parse_start_tag(text[start + 1:end])
                element = Node(Node.ELEMENT, name=name)
                element.attributes = attributes
                stack[-1].append(element)
                index = end + 1
                if not self_closing:
                    stack.append(element)
                    if name.split(":")[-1].lower() in self.RAWTEXT_ELEMENTS:
                        closing = text.lower().find(f"</{name.lower()}", index)
                        if closing == -1:
                            raise ValueError(f"unterminated <{name}> element")
                        if closing > index:
                            content = text[index:closing]
                            cdata = re.fullmatch(r"\s*<!\[CDATA\[(.*?)\]\]>\s*", content, re.DOTALL)
                            if cdata is not None:
                                element.append(Node(Node.CDATA, text=cdata.group(1)))
                            else:
                                element.append(Node(Node.TEXT, text=content))
                        index = closing

        if len(stack) != 1:
            raise ValueError(f"unclosed <{stack[-1].name}> element")
        return document

    @staticmethod
    def _append_text(parent, text):
        """Append a non-empty text node."""
        if text:
            parent.append(Node(Node.TEXT, text=text))

    @staticmethod
    def _find_tag_end(text, start):
        """Return the index of the closing ``>`` of a tag, ignoring quoted ones."""
        quote = ""
        index = start
        while index < len(text):
            char = text[index]
            if quote:
                if char == quote:
                    quote = ""
            elif char in "\"'":
                quote = char
            elif char == ">":
                return index
            index += 1
        raise ValueError("unterminated tag")

    @staticmethod
    def _find_declaration_end(text, start):
        """Return the index of the closing ``>`` of a declaration."""
        quote = ""
        depth = 0
        index = start
        while index < len(text):
            char = text[index]
            if quote:
                if char == quote:
                    quote = ""
            elif char in "\"'":
                quote = char
            elif char == "[":
                depth += 1
            elif char == "]":
                depth = max(0, depth - 1)
            elif char == ">" and depth == 0:
                return index
            index += 1
        raise ValueError("unterminated declaration")

    def _parse_start_tag(self, raw):
        """Return ``(name, attributes, self_closing)`` for a start tag body."""
        raw = raw.strip()
        self_closing = raw.endswith("/")
        if self_closing:
            raw = raw[:-1].rstrip()
        match = re.match(r"\s*([^\s/>]+)", raw)
        if match is None:
            raise ValueError("malformed start tag")
        name = match.group(1)
        attributes = []
        position = match.end()
        while position < len(raw):
            attribute = self.ATTRIBUTE_RE.match(raw, position)
            if attribute is None:
                break
            attribute_name = attribute.group(1)
            if attribute.group(3) is not None:
                value = attribute.group(3)
            elif attribute.group(4) is not None:
                value = attribute.group(4)
            elif attribute.group(5) is not None:
                value = attribute.group(5)
            else:
                value = ""
            attributes.append([attribute_name, value])
            position = attribute.end()
        return name, attributes, self_closing

#--------------------------------------------------
# SvgSerializer: compact XML output
#--------------------------------------------------


class SvgSerializer:
    """Serialize a parsed SVG tree into compact markup."""

    def serialize(self, document):
        """Return the serialized document without an XML declaration."""
        return "".join(self._serialize_node(child) for child in document.children)

    def _serialize_node(self, node):
        """Return the markup for a single node."""
        if node.kind == Node.ELEMENT:
            return self._serialize_element(node)
        if node.kind == Node.TEXT:
            return node.text or ""
        if node.kind == Node.CDATA:
            return f"<![CDATA[{node.text or ''}]]>"
        if node.kind == Node.PROCESSING:
            text = node.text or ""
            if re.match(r"^<\?xml\s+version=", text, re.IGNORECASE):
                return ""
            return text
        if node.kind == Node.DOCTYPE:
            text = node.text or ""
            if "entity" not in text.lower():
                return ""
            return text
        return ""

    def _serialize_element(self, node):
        """Return the markup for an element and its children."""
        opening = "<" + node.name
        for attribute_name, attribute_value in node.attributes:
            opening += f" {attribute_name}={self._quote(attribute_value)}"
        if not node.children:
            return opening + "/>"
        body = "".join(self._serialize_node(child) for child in node.children)
        return f"{opening}>{body}</{node.name}>"

    @staticmethod
    def _quote(value):
        """Quote an attribute value using the least expensive quote style."""
        if '"' not in value:
            return f'"{value}"'
        if "'" not in value:
            return f"'{value}'"
        return '"' + value.replace('"', "&quot;") + '"'

#--------------------------------------------------
# CssOptimizer: minify and prune embedded stylesheets
#--------------------------------------------------


CSS_RULE_CONTAINERS = (
    "@container",
    "@document",
    "@layer",
    "@media",
    "@scope",
    "@supports",
)


def is_color_property(prop):
    """Return whether a CSS property accepts a color value."""
    return prop == "color" or prop.endswith("-color") or prop in {"background", "fill", "stroke"}


class CssOptimizer:
    """Minify CSS rules and drop selectors that can never match."""

    def __init__(self, *, value_optimizer):
        self.value_optimizer = value_optimizer

    def optimize(self, css, *, tags, classes, ids):
        """Return minified CSS with dead rules removed."""
        rules = self.parse(css)
        rules = self.prune(rules, tags=tags, classes=classes, ids=ids)
        return self.serialize(rules)

    def parse(self, css):
        """Return ``(prelude, body)`` rules for a stylesheet."""
        rules = []
        index = 0
        length = len(css)

        while index < length:
            while index < length and css[index].isspace():
                index += 1
            if index >= length:
                break
            if css.startswith("/*", index):
                end = css.find("*/", index + 2)
                index = length if end == -1 else end + 2
                continue

            start = index
            while index < length:
                char = css[index]
                if char in "\"'":
                    index = self._skip_string(css, index)
                    continue
                if char in "{;":
                    break
                index += 1

            prelude = css[start:index].strip()
            if not prelude:
                index += 1
                continue
            if index >= length:
                rules.append((prelude, None))
                break
            if css[index] == ";":
                rules.append((prelude, None))
                index += 1
                continue

            body, index = self._read_block(css, index + 1)
            rules.append((prelude, body))
        return rules

    def prune(self, rules, *, tags, classes, ids):
        """Drop rules whose selectors cannot match the document."""
        pruned = []
        for prelude, body in rules:
            if prelude.startswith("@"):
                name = prelude.split()[0].lower()
                if body is not None and "{" in body and name in CSS_RULE_CONTAINERS:
                    inner = self.prune(self.parse(body), tags=tags, classes=classes, ids=ids)
                    if not inner:
                        continue
                    body = self.serialize(inner)
                pruned.append((prelude, body))
                continue
            selectors = [
                selector
                for selector in self._split_top_level(prelude, ",")
                if not self._selector_is_dead(selector, tags=tags, classes=classes, ids=ids)
            ]
            if not selectors:
                continue
            pruned.append((", ".join(selectors), body))
        return pruned

    def serialize(self, rules):
        """Return compact CSS text for the given rules."""
        chunks = []
        for prelude, body in rules:
            if body is None:
                chunks.append(prelude + ";")
                continue
            selector = self._minify_selector(prelude)
            if "{" in body:
                inner = self.serialize(self.parse(body))
                if not inner:
                    continue
                chunks.append(f"{selector}{{{inner}}}")
                continue
            declarations = self.value_optimizer.minify_declarations(body)
            if not declarations:
                continue
            chunks.append(f"{selector}{{{declarations}}}")
        return "".join(chunks)

    def _selector_is_dead(self, selector, *, tags, classes, ids):
        """Return whether a selector is guaranteed not to match the document."""
        selector = selector.strip()
        if not selector or "[" in selector:
            return False
        sanitized = re.sub(r"::?[A-Za-z-]+(?:\([^()]*\))?", " ", selector)
        sanitized = sanitized.replace("*", " ").replace("|", " ")
        selector_ids = set(CSS_ID_RE.findall(sanitized))
        selector_classes = set(CSS_CLASS_RE.findall(sanitized))
        selector_tags = {
            tag.lower()
            for tag in re.findall(r"(?<![\w.#:-])([A-Za-z][\w-]*)", sanitized)
        }
        if selector_ids and not selector_ids <= ids:
            return True
        if selector_classes and not selector_classes <= classes:
            return True
        if selector_tags and not selector_tags <= tags:
            return True
        return False

    @staticmethod
    def _minify_selector(selector):
        """Collapse whitespace and remove spaces around combinators."""
        selector = re.sub(r"\s+", " ", selector.strip())
        selector = re.sub(r"\s*([>+~,])\s*", r"\1", selector)
        selector = re.sub(r"\(\s+", "(", selector)
        selector = re.sub(r"\s+\)", ")", selector)
        return selector

    @staticmethod
    def _skip_string(text, index):
        """Return the index after a CSS string starting at ``index``."""
        quote = text[index]
        index += 1
        while index < len(text):
            if text[index] == "\\":
                index += 2
                continue
            if text[index] == quote:
                return index + 1
            index += 1
        return index

    def _read_block(self, text, index):
        """Return ``(body, next_index)`` for a block starting after ``{``."""
        start = index
        depth = 1
        while index < len(text):
            if text.startswith("/*", index):
                end = text.find("*/", index + 2)
                index = len(text) if end == -1 else end + 2
                continue
            char = text[index]
            if char in "\"'":
                index = self._skip_string(text, index)
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start:index], index + 1
            index += 1
        raise ValueError("unterminated CSS block")

    @staticmethod
    def _split_top_level(text, separator):
        """Split text on a separator, ignoring quotes and parentheses."""
        parts = []
        start = 0
        depth = 0
        index = 0
        while index < len(text):
            char = text[index]
            if char in "\"'":
                quote = char
                index += 1
                while index < len(text):
                    if text[index] == "\\":
                        index += 2
                        continue
                    if text[index] == quote:
                        break
                    index += 1
            elif char in "([":
                depth += 1
            elif char in ")]":
                depth = max(0, depth - 1)
            elif char == separator and depth == 0:
                parts.append(text[start:index])
                start = index + 1
            index += 1
        parts.append(text[start:])
        return parts

#--------------------------------------------------
# SvgOptimizer: rewrite a parsed SVG tree
#--------------------------------------------------


class SvgOptimizer:
    """Optimize SVG markup while preserving rendering."""

    def __init__(
        self,
        *,
        precision=3,
        keep_titles=False,
        keep_metadata=False,
        keep_ids=False,
        keep_classes=False,
        keep_defs=False,
    ):
        self.precision = precision
        self.keep_titles = keep_titles
        self.keep_metadata = keep_metadata
        self.keep_ids = keep_ids
        self.keep_classes = keep_classes
        self.keep_defs = keep_defs
        self.dynamic = False
        self.external = False
        self.css = CssOptimizer(value_optimizer=self)

    def optimize(self, text):
        """Return optimized SVG text for the given source."""
        document = SvgParser().parse(text)
        self._require_svg(document)
        self.dynamic = self._is_dynamic(document)
        self.external = self._has_external_styles(document)
        self._remove_comments(document)
        self._strip_editor_data(document)
        self._optimize_styles(document)
        self._optimize_attributes(document)
        self._remove_unused_definitions(document)
        self._optimize_styles(document)
        self._remove_unused_identifiers(document)
        self._normalize_whitespace(document)
        self._remove_empty_containers(document)
        self._clean_namespaces(document)
        optimized = SvgSerializer().serialize(document).strip()
        if not optimized:
            raise ValueError("empty SVG document")
        return optimized + "\n"

    @staticmethod
    def _require_svg(document):
        """Raise when the document root is not an SVG element."""
        elements = [child for child in document.children if child.kind == Node.ELEMENT]
        if not elements:
            raise ValueError("no root element found")
        if elements[0].element_name().lower() != "svg":
            raise ValueError("root element is not <svg>")

    @staticmethod
    def _is_dynamic(document):
        """Return whether scripts or event handlers may mutate the document."""
        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            if node.element_name().lower() == "script":
                return True
            for name, value in node.attributes:
                local = name.split(":")[-1].lower()
                if local.startswith("on") and len(local) > 2:
                    return True
                if local == "href" and value.strip().lower().startswith("javascript:"):
                    return True
        return False

    @staticmethod
    def _has_external_styles(document):
        """Return whether stylesheet information lives outside the file."""
        for node in document.walk():
            if node.kind == Node.PROCESSING:
                if "xml-stylesheet" in (node.text or "").lower():
                    return True
                continue
            if node.kind != Node.ELEMENT:
                continue
            local = node.element_name().lower()
            if local == "link" and "stylesheet" in (node.attribute("rel") or "").lower():
                return True
            if local == "style":
                css = "".join(
                    child.text or ""
                    for child in node.children
                    if child.kind in (Node.TEXT, Node.CDATA)
                )
                if "@import" in css.lower():
                    return True
        return False

    @staticmethod
    def _remove_comments(document):
        """Remove comment nodes from the tree."""
        for node in list(document.walk()):
            if node.kind == Node.COMMENT:
                node.remove()

    def _strip_editor_data(self, document):
        """Remove editor namespaces, metadata, and redundant root attributes."""
        for node in list(document.walk()):
            if node.kind != Node.ELEMENT or not self._is_attached(node, document):
                continue
            local = node.element_name().lower()
            prefix = node.name.split(":")[0] if ":" in node.name else ""
            if prefix in EDITOR_PREFIXES or local == "namedview":
                node.remove()
                continue
            if local == "metadata" and not self.keep_metadata:
                node.remove()
                continue
            if not self.keep_titles and local in {"desc", "title"}:
                node.remove()

        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            node.attributes = [
                pair for pair in node.attributes if not self._is_editor_attribute(pair[0])
            ]

    @staticmethod
    def _is_attached(node, document):
        """Return whether a node is still connected to the document."""
        current = node
        while current is not None:
            if current is document:
                return True
            current = current.parent
        return False

    @staticmethod
    def _is_editor_attribute(name):
        """Return whether an attribute is editor metadata."""
        if name in EDITOR_ATTRIBUTES:
            return True
        if ":" not in name:
            return False
        return name.split(":")[0] in EDITOR_PREFIXES

    def _optimize_styles(self, document):
        """Minify embedded stylesheets and drop dead selectors."""
        tags, classes, ids = self._document_identifiers(document)
        for node in list(document.walk()):
            if node.kind != Node.ELEMENT or node.element_name().lower() != "style":
                continue
            style_type = (node.attribute("type") or "").strip().lower()
            if style_type and style_type != "text/css":
                continue
            css = "".join(
                child.text or ""
                for child in node.children
                if child.kind in (Node.TEXT, Node.CDATA)
            )
            if self.dynamic:
                optimized = css
            else:
                optimized = self.css.optimize(css, tags=tags, classes=classes, ids=ids)
            if not optimized.strip():
                node.remove()
                continue
            node.children = []
            if "<" in optimized or "&" in optimized:
                node.append(Node(Node.CDATA, text=optimized))
            else:
                node.append(Node(Node.TEXT, text=optimized))
            if (node.attribute("type") or "").strip().lower() == "text/css":
                node.remove_attribute("type")
            if (node.attribute("media") or "").strip().lower() == "all":
                node.remove_attribute("media")

    def _optimize_attributes(self, document):
        """Minify every remaining attribute value."""
        has_stylesheet = self._has_stylesheet(document)
        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            attributes = []
            for name, value in node.attributes:
                optimized = self._optimize_attribute(name, value)
                if optimized is None:
                    continue
                attributes.append([name, optimized])
            node.attributes = attributes
            if not has_stylesheet:
                self._dedupe_style(node)

    def _optimize_attribute(self, name, value):
        """Return the optimized attribute value, or None to drop it."""
        if not value.strip():
            return None
        local = name.split(":")[-1].lower()
        if local == "style":
            return self.minify_declarations(value) or None
        if local == "id":
            return value.strip()
        if local == "class":
            return self._normalize_class(value)
        if local == "d" and name == "d":
            return self._minify_path_data(value)
        if local in LIST_ATTRIBUTES:
            return self._optimize_numbers(value) or value
        if local in TRANSFORM_ATTRIBUTES:
            return self._minify_transform(value)
        if local in COLOR_ATTRIBUTES:
            return self._optimize_color(value) or value
        if local in NUMERIC_ATTRIBUTES:
            return self._optimize_numbers(value) or value
        return value

    @staticmethod
    def _normalize_class(value):
        """Return class tokens without duplicates or extra whitespace."""
        tokens = []
        for token in value.split():
            if token not in tokens:
                tokens.append(token)
        return " ".join(tokens)

    def _dedupe_style(self, node):
        """Drop style declarations already set as attributes and hoist single ones."""
        style = node.attribute("style")
        if style is None:
            return
        declarations = self.parse_declarations(style)
        remaining = []
        for prop, value in declarations:
            attribute_value = node.attribute(prop)
            if attribute_value is not None and self._same_value(attribute_value, value):
                continue
            remaining.append((prop, value))
        if not remaining:
            node.remove_attribute("style")
            return
        node.set_attribute("style", ";".join(f"{prop}:{value}" for prop, value in remaining))

    @staticmethod
    def _same_value(first, second):
        """Compare two CSS values loosely."""
        return SvgOptimizer._normalize_comparison(first) == SvgOptimizer._normalize_comparison(second)

    @staticmethod
    def _normalize_comparison(value):
        """Normalize a CSS value for equality checks."""
        return re.sub(r"\s+", "", value).lower()

    def _remove_unused_definitions(self, document):
        """Remove unreferenced gradients, patterns, filters, and similar defs."""
        if self.keep_defs or self.dynamic or self.external:
            return
        serialized = SvgSerializer().serialize(document)
        referenced = set(URL_REFERENCE_RE.findall(serialized))
        referenced.update(HREF_REFERENCE_RE.findall(serialized))
        for node in list(document.walk()):
            if node.kind != Node.ELEMENT:
                continue
            if node.element_name().lower() not in DEFINITION_ELEMENTS:
                continue
            if not self._is_attached(node, document) or not self._in_defs(node):
                continue
            identifier = node.attribute("id")
            if identifier is None or identifier not in referenced:
                node.remove()

    @staticmethod
    def _in_defs(node):
        """Return whether a node is inside a defs element."""
        parent = node.parent
        while parent is not None:
            if parent.kind == Node.ELEMENT and parent.element_name().lower() == "defs":
                return True
            parent = parent.parent
        return False

    def _remove_unused_identifiers(self, document):
        """Remove unreferenced ids and classes, plus CSS rules that use them."""
        if self.dynamic or self.external:
            return
        if not self.keep_classes:
            css_classes = self._css_class_references(document)
            for node in document.walk():
                if node.kind != Node.ELEMENT:
                    continue
                class_value = node.attribute("class")
                if class_value is None:
                    continue
                tokens = [token for token in class_value.split() if token in css_classes]
                if tokens:
                    node.set_attribute("class", " ".join(tokens))
                else:
                    node.remove_attribute("class")

        if self.keep_ids:
            return
        serialized = SvgSerializer().serialize(document)
        referenced = set(ID_REFERENCE_RE.findall(serialized))
        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            for name, value in node.attributes:
                local = name.split(":")[-1].lower()
                if local in ID_LIST_ATTRIBUTES:
                    referenced.update(value.split())
                elif local in {"begin", "end"}:
                    referenced.update(self._smil_references(value))
        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            identifier = node.attribute("id")
            if self.keep_defs and self._in_defs(node):
                continue
            if identifier is not None and identifier not in referenced:
                node.remove_attribute("id")

    @staticmethod
    def _smil_references(value):
        """Return ids referenced by SMIL timing attributes."""
        references = set()
        for part in value.split(";"):
            candidate = re.split(r"[.+-]", part.strip(), maxsplit=1)[0]
            if re.fullmatch(r"[A-Za-z_][\w.:-]*", candidate):
                references.add(candidate)
        return references

    @staticmethod
    def _css_class_references(document):
        """Return classes referenced by embedded stylesheets."""
        classes = set()
        for node in document.walk():
            if node.kind != Node.ELEMENT or node.element_name().lower() != "style":
                continue
            css = "".join(
                child.text or ""
                for child in node.children
                if child.kind in (Node.TEXT, Node.CDATA)
            )
            classes.update(CSS_CLASS_RE.findall(css))
        return classes

    @staticmethod
    def _has_stylesheet(document):
        """Return whether the document still contains a style element."""
        return any(
            node.kind == Node.ELEMENT and node.element_name().lower() == "style"
            for node in document.walk()
        )

    @staticmethod
    def _document_identifiers(document):
        """Return the sets of element names, classes, and ids in the document."""
        tags = set()
        classes = set()
        ids = set()
        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            tags.add(node.element_name().lower())
            identifier = node.attribute("id")
            if identifier:
                ids.add(identifier)
            class_value = node.attribute("class")
            if class_value:
                classes.update(class_value.split())
        return tags, classes, ids

    def _normalize_whitespace(self, document):
        """Drop indentation and formatting whitespace from the tree."""
        for child in list(document.children):
            if child.kind == Node.TEXT and not child.text.strip():
                child.remove()
        for node in list(document.walk()):
            if node.kind != Node.ELEMENT:
                continue
            if self._in_text_context(node):
                continue
            for child in list(node.children):
                if child.kind == Node.TEXT and not child.text.strip():
                    child.remove()

    def _in_text_context(self, node):
        """Return whether a node lives inside an element where spaces matter."""
        current = node
        while current is not None:
            if (
                current.kind == Node.ELEMENT
                and current.element_name().lower() in TEXT_CONTEXT_ELEMENTS
            ):
                return True
            current = current.parent
        return False

    def _remove_empty_containers(self, document):
        """Remove empty groups, defs, and style elements."""
        for node in reversed(list(document.walk())):
            if node.kind != Node.ELEMENT or not self._is_attached(node, document):
                continue
            local = node.element_name().lower()
            if local == "style" and not self._element_text(node).strip():
                node.remove()
            elif local in {"defs", "g"} and not node.children and node.attribute("id") is None:
                node.remove()

    @staticmethod
    def _element_text(node):
        """Return the concatenated text content of an element."""
        return "".join(child.text or "" for child in node.children if child.kind in (Node.TEXT, Node.CDATA))

    @staticmethod
    def _clean_namespaces(document):
        """Remove namespace declarations that are no longer used."""
        used_prefixes = set()
        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            if ":" in node.name:
                used_prefixes.add(node.name.split(":")[0])
            for name, _ in node.attributes:
                if ":" in name and not name.startswith("xmlns:"):
                    used_prefixes.add(name.split(":")[0])
        for node in document.walk():
            if node.kind != Node.ELEMENT:
                continue
            for name, _ in list(node.attributes):
                if not name.startswith("xmlns:"):
                    continue
                prefix = name.split(":", 1)[1]
                if prefix in EDITOR_PREFIXES or prefix not in used_prefixes:
                    node.remove_attribute(name)

    def parse_declarations(self, text):
        """Return ``(property, value)`` pairs from a declaration list."""
        declarations = []
        for chunk in CssOptimizer._split_top_level(text, ";"):  # noqa: SLF001
            chunk = chunk.strip()
            if not chunk:
                continue
            prop, separator, value = chunk.partition(":")
            if not separator:
                continue
            prop = prop.strip()
            value = value.strip()
            if not prop or not value:
                continue
            if not prop.startswith("--"):
                prop = prop.lower()
            declarations.append((prop, value))
        return declarations

    def minify_declarations(self, text):
        """Return compact CSS declarations without duplicates."""
        ordered = {}
        for prop, value in self.parse_declarations(text):
            value = self._minify_css_value(value, prop=prop)
            if value:
                ordered[prop] = value
        return ";".join(f"{prop}:{value}" for prop, value in ordered.items())

    def _minify_css_value(self, value, *, prop=""):
        """Return a compact CSS value."""
        value = value.strip()
        important = ""
        if value.lower().endswith("!important"):
            value = value[:-len("!important")].rstrip()
            important = "!important"
        optimized = None
        if is_color_property(prop):
            optimized = self._optimize_color(value)
        if optimized is None:
            optimized = self._optimize_numbers(value)
        if optimized is None:
            optimized = self._collapse_whitespace(value)
            optimized = re.sub(r"\s*,\s*", ",", optimized)
            optimized = re.sub(r"\(\s*", "(", optimized)
            optimized = re.sub(r"\s*\)", ")", optimized)
        return optimized + important

    @staticmethod
    def _collapse_whitespace(value):
        """Collapse whitespace outside quoted strings."""
        parts = re.split(r"(\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*')", value)
        for index in range(0, len(parts), 2):
            parts[index] = re.sub(r"\s+", " ", parts[index])
        return "".join(parts).strip()

    def _minify_path_data(self, value):
        """Return path data with redundant separators removed."""
        tokens = re.findall(rf"[A-Za-z]|{NUMBER}", value)
        result = []
        previous = ""
        for token in tokens:
            if token.isalpha():
                result.append(token)
            else:
                number = self._normalize_number(token)
                if previous and not previous.isalpha() and not number.startswith("-"):
                    result.append(" ")
                result.append(number)
            previous = token
        return "".join(result)

    def _minify_transform(self, value):
        """Return a transform list with compact numbers and separators."""
        value = NUMBER_RE.sub(lambda match: self._normalize_number(match.group(0)), value)
        value = re.sub(r"\s+", " ", value)
        value = re.sub(r"\s*([(),])\s*", r"\1", value)
        return value.strip()

    def _optimize_numbers(self, value):
        """Return a compact number list or number with unit, or None."""
        if NUMBER_LIST_RE.fullmatch(value):
            return " ".join(
                self._normalize_number(number) for number in NUMBER_RE.findall(value)
            )
        match = NUMBER_UNIT_RE.fullmatch(value)
        if match:
            number = self._normalize_number(match.group(1))
            return number + (match.group(2) or "")
        return None

    def _normalize_number(self, token):
        """Return a number without redundant zeros, rounded when configured."""
        token = token.strip()
        if not token:
            return token
        digits = token.lstrip("+-")
        if digits.isdigit() and len(digits) > 1 and digits.startswith("0"):
            return token
        if self.precision is not None:
            try:
                value = Decimal(token)
            except InvalidOperation:
                return token
            quantum = Decimal(1).scaleb(-self.precision)
            value = value.quantize(quantum, rounding=ROUND_HALF_UP)
            return self._strip_zeros(format(value, "f"))
        return self._strip_zeros(token)

    @staticmethod
    def _strip_zeros(token):
        """Remove redundant zeros from a decimal number."""
        token = token.strip()
        if "e" in token.lower():
            return token
        sign = "-" if token.startswith("-") else ""
        token = token.lstrip("+-")
        if "." in token:
            integer, fraction = token.split(".", 1)
            fraction = fraction.rstrip("0")
        else:
            integer, fraction = token, ""
        if not fraction:
            integer = integer.lstrip("+")
            if integer in ("", "0"):
                return "0"
            return sign + integer
        integer = integer.lstrip("0") or "0"
        result = integer + "." + fraction
        if result.startswith("0."):
            result = result[1:]
        return sign + result

    def _optimize_color(self, value):
        """Return a shorter color notation, or None when not applicable."""
        stripped = value.strip()
        match = HEX_COLOR_RE.fullmatch(stripped)
        if match:
            return self._shorten_hex(match.group(1))
        match = RGB_COLOR_RE.fullmatch(stripped)
        if match:
            alpha = match.group(4)
            if alpha is not None and float(alpha) < 1:
                return None
            channels = [int(match.group(index)) for index in (1, 2, 3)]
            if any(channel > 255 for channel in channels):
                return None
            return self._shorten_hex("".join(f"{channel:02x}" for channel in channels))
        lowered = stripped.lower()
        replacement = NAMED_COLORS.get(lowered)
        if replacement is not None and len(replacement) < len(stripped):
            return replacement
        return None

    @staticmethod
    def _shorten_hex(digits):
        """Return a lower-case hex color, shortened when every pair repeats."""
        digits = digits.lower()
        if (
            len(digits) == 6
            and digits[0] == digits[1]
            and digits[2] == digits[3]
            and digits[4] == digits[5]
        ):
            digits = digits[0] + digits[2] + digits[4]
        return "#" + digits

#--------------------------------------------------
# SvgOptimizerHandler: file processing
#--------------------------------------------------


class SvgOptimizerHandler(FileHandler):
    """Optimize SVG files selected by the CLI."""

    def __init__(
        self,
        *,
        logger=None,
        precision=3,
        keep_titles=False,
        keep_metadata=False,
        keep_ids=False,
        keep_classes=False,
        keep_defs=False,
    ):
        super().__init__(logger=logger)
        self.optimizer = SvgOptimizer(
            precision=precision,
            keep_titles=keep_titles,
            keep_metadata=keep_metadata,
            keep_ids=keep_ids,
            keep_classes=keep_classes,
            keep_defs=keep_defs,
        )
        self.output_directory = False
        self.input_root = None
        self.original_bytes = 0
        self.optimized_bytes = 0
        self.errors = 0

    def process_file(self, path, *, output=None, dry_run=False):
        """Optimize a single SVG file."""
        if path.suffix.lower() != SVG_SUFFIX:
            self.logger.info(f"Skipping non-svg file: {path}")
            self.files_skipped += 1
            return
        try:
            original = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            self.logger.danger(f"Cannot read {path}: {error}")
            self.errors += 1
            return
        try:
            optimized = self.optimizer.optimize(original)
        except ValueError as error:
            self.logger.danger(f"Cannot parse {path}: {error}")
            self.errors += 1
            return

        original_size = path.stat().st_size
        optimized_size = len(optimized.encode("utf-8"))
        self.original_bytes += original_size
        self.optimized_bytes += optimized_size
        saved = self._saved_percentage(original_size, optimized_size)

        if dry_run:
            self.files_processed += 1
            self.logger.info(
                f"[DRY RUN] {path}: {original_size} -> {optimized_size} bytes ({saved}% saved)"
            )
            return

        target = self._resolve_target(path, output)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(optimized, encoding="utf-8")
        except OSError as error:
            self.logger.danger(f"Cannot write {target}: {error}")
            self.errors += 1
            return
        self.files_processed += 1
        self.logger.success(
            f"Optimized: {path} ({original_size} -> {optimized_size} bytes, {saved}% saved)"
        )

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

    @staticmethod
    def _saved_percentage(original_size, optimized_size):
        """Return the percentage of bytes saved as a short string."""
        if original_size == 0:
            return "0"
        percentage = (original_size - optimized_size) * 100 / original_size
        if percentage.is_integer():
            return str(int(percentage))
        return f"{percentage:.1f}"

    def summary(self):
        """Return a summary line with the total bytes saved."""
        saved = self._saved_percentage(self.original_bytes, self.optimized_bytes)
        return (
            f"Total: {self.original_bytes} -> {self.optimized_bytes} bytes "
            f"({saved}% saved)"
        )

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
        parser.add_argument('--log', action='store_true')
        parser.add_argument('--verbose', '-v', action='count', default=0)
        parser.add_argument('--quiet', action='store_true', help='Suppress non-error output; runtime errors are still reported')
        parser.add_argument('--completion', action='store_true', help='Print bash completion script to stdout and exit')
        return parser

    def build_parser(self):
        """Build and return argument parser."""
        parser = argparse.ArgumentParser(description=self.description)
        parser.add_argument('input', help='File or directory to process')
        parser.add_argument('--output', help='Output file or directory')
        parser.add_argument('--recursive', action='store_true', help='Enable recursive directory traversal')
        parser.add_argument('--include', help='Include filter (glob pattern)')
        parser.add_argument('--exclude', help='Exclude filter (glob pattern)')
        parser.add_argument('--dry-run', action='store_true', help='Simulate actions without modifying anything')
        parser.add_argument('--precision', type=int, default=3, help='Decimal digits kept in coordinates (default: 3)')
        parser.add_argument('--keep-titles', action='store_true', help='Keep <title> and <desc> elements (removed by default)')
        parser.add_argument('--keep-metadata', action='store_true', help='Keep <metadata> elements')
        parser.add_argument('--keep-ids', action='store_true', help='Keep unreferenced id attributes')
        parser.add_argument('--keep-classes', action='store_true', help='Keep unreferenced class attributes')
        parser.add_argument('--keep-defs', action='store_true', help='Keep unreferenced gradient, filter, and pattern definitions')
        parser.add_argument('--log', action='store_true', help='Output log file to terminal')
        parser.add_argument('--verbose', '-v', action='count', default=0, help='Increase verbosity (stackable)')
        parser.add_argument('--quiet', action='store_true', help='Suppress non-error output; runtime errors are still reported')
        parser.add_argument('--completion', action='store_true', help='Print bash completion script to stdout and exit')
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
        if self.args.precision < 0:
            self.build_parser().error("--precision must be zero or positive")

        if handler_class is None:
            handler_class = FileHandler
        handler = handler_class(
            logger=self.logger,
            precision=self.args.precision,
            keep_titles=self.args.keep_titles,
            keep_metadata=self.args.keep_metadata,
            keep_ids=self.args.keep_ids,
            keep_classes=self.args.keep_classes,
            keep_defs=self.args.keep_defs,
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
                self.logger.info(f"Processing {file_path}")
                handler.process_file(
                    file_path,
                    output=self.args.output,
                    dry_run=self.args.dry_run,
                )
        except FileNotFoundError as err:
            Console.error(str(err))
            sys.exit(1)

        if handler.files_processed > 0:
            self.logger.success(f"Processed {handler.files_processed} files")
            self.logger.info(handler.summary())
        else:
            self.logger.warning("Processed 0 files")
        if handler.files_skipped > 0:
            self.logger.warning(f"Skipped {handler.files_skipped} files")
        if handler.errors > 0:
            sys.exit(1)


def main():
    """Run the SVG optimizer CLI."""
    app = Kernel(
        author='TangoMan75',
        title='SVG Optimizer',
        description='Reduce SVG file size by removing comments, unused ids and classes, and redundant markup.',
    )
    app.run(SvgOptimizerHandler)


if __name__ == '__main__':
    main()
