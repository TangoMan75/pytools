#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Convert legacy text encodings (Windows-1252, ISO-8859-*, UTF-16, ...) to UTF-8.

The converter detects the source encoding, decodes the file, and writes it back
as UTF-8. It never writes raw legacy bytes to a UTF-8 file, and it can optionally
repair classic "double-encoded UTF-8" mojibake (for example ``Ã©`` -> ``é``).
"""

import argparse
import codecs
import datetime
import os
import re
import shlex
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path

#--------------------------------------------------
# Console: semantic console output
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
        with open(self.log_file, "a", encoding="utf-8") as handle:
            handle.write(line + "\n")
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

        for item in sorted(iterator):
            if not item.is_file():
                continue
            if include and not item.match(include):
                continue
            if exclude and item.match(exclude):
                continue
            yield item

    @staticmethod
    def get_unique_filename(path, *, base_filename):
        """Generate a unique filename if one already exists."""
        directory = path if path.is_dir() else path.parent
        base_path = Path(base_filename)
        filepath = directory / base_path.name
        counter = 1
        while filepath.exists():
            filepath = directory / f"{base_path.stem}_{counter}{base_path.suffix}"
            counter += 1
        return filepath

    def process_file(self, path, *, output=None, dry_run=False):
        """Process a single file."""
        self.files_skipped += 1

    def process_directory(self, path, *, output=None, recursive=False, include=None, exclude=None, dry_run=False):
        """Process a directory."""
        for file_path in self.walk_paths(path, recursive=recursive, include=include, exclude=exclude):
            self.process_file(file_path, output=output, dry_run=dry_run)

#--------------------------------------------------
# Encoding detection
#--------------------------------------------------


class EncodingDetector:
    """Detect the most plausible text encoding for a byte string."""

    BOM_ENCODINGS = (
        (codecs.BOM_UTF32_LE, "utf-32-le"),
        (codecs.BOM_UTF32_BE, "utf-32-be"),
        (codecs.BOM_UTF8, "utf-8-sig"),
        (codecs.BOM_UTF16_LE, "utf-16-le"),
        (codecs.BOM_UTF16_BE, "utf-16-be"),
    )
    SINGLE_BYTE_CANDIDATES = (
        "cp1252",
        "cp1250",
        "cp1254",
        "cp1257",
        "iso8859-15",
        "iso8859-1",
        "mac_roman",
        "cp437",
        "cp850",
        "cp1251",
        "koi8-r",
        "cp1253",
        "cp1255",
        "cp1256",
        "cp1258",
    )
    MULTIBYTE_CANDIDATES = (
        "shift_jis",
        "cp932",
        "euc-jp",
        "gb18030",
        "big5",
        "euc-kr",
    )
    CJK_SCRIPTS = {"CJK", "HIRAGANA", "KATAKANA", "HANGUL"}
    KANA_SCRIPTS = {"HIRAGANA", "KATAKANA"}
    CASED_SCRIPTS = {"LATIN", "CYRILLIC", "GREEK"}
    SAFE_ENCODINGS = {"cp1252", "iso8859-1", "iso8859-15"}
    UNDEFINED_CP1252_BYTES = frozenset({0x81, 0x8D, 0x8F, 0x90, 0x9D})
    WESTERN_ENCODINGS = {
        "cp1252",
        "cp1250",
        "cp1254",
        "cp1257",
        "iso8859-15",
        "iso8859-1",
        "mac_roman",
        "cp437",
        "cp850",
        "cp1258",
    }
    AMBIGUITY_MARGIN = 3
    ENCODING_PRIORS = {
        "cp1252": 8,
        "cp1250": 16,
        "cp1254": 12,
        "cp1257": 4,
        "iso8859-15": 6,
        "iso8859-1": 4,
        "mac_roman": 0,
        "cp437": -15,
        "cp850": -8,
        "cp1251": 8,
        "koi8-r": 0,
        "cp1253": 12,
        "cp1255": 5,
        "cp1256": 5,
        "cp1258": 3,
        "shift_jis": 5,
        "cp932": 4,
        "euc-jp": 4,
        "gb18030": 4,
        "big5": 4,
        "euc-kr": 4,
    }
    LATIN_PROFILES = {
        "en": "etaoinshrdlucmfwypvbgkjqxz",
        "fr": "esaittnrulodcmpévqfbghjàxèyêzçôùâîûëïüœ",
        "de": "enisratdhulcgmobwfkzpvßjyäöüqx",
        "es": "eaosrnidlctumpbgvyqhfzxjáéíóúñü",
        "it": "eaionlrtscdupmvghfbqzòàùìèé",
        "pt": "aeosrinmdutclpvgqbfhãçéíêôúàõó",
        "nl": "enairtodslgvhmkpuwbjzfcxéyq",
        "pl": "aioenrzwsctkydpmułjgbęhążśóćńźfvx",
        "cs": "eonatlsvrídmupkzyčhájběšřýžéúůťďň",
        "tr": "aeinrlıdksomutkyçşzgübpğöcfjhv",
        "ro": "eairntulocsdpmăîâțșgbfvzhej",
        "hu": "eaotlnkisrmgyzáéöüűóíjfcdpvxhqwb",
    }
    SCRIPT_PROFILES = {
        "CYRILLIC": {"ru": "оеаинтсрвлкмдпуяыьгзбчйхжшюцщэфъё"},
        "GREEK": {"el": "αεοτινρσκλημςπυγδχφθβωξζηψι"},
        "HEBREW": {"he": "יוהלרבתמאשנכידעקחפגצסזטףךםןץ"},
        "ARABIC": {"ar": "اليمنوتربهعدكفسحجقشصطضزثذغخظءؤئةى"},
    }
    FINAL_FORMS = {"ך": "כ", "ם": "מ", "ן": "נ", "ף": "פ", "ץ": "צ", "ς": "σ"}
    MOJIBAKE_MARKERS = (
        "Ã©", "Ã¨", "Ãª", "Ã«", "Ã ", "Ã¢", "Ã®", "Ã¯", "Ã´", "Ã¹", "Ã»",
        "Ã§", "Ã±", "Ã¼", "Ã¶", "Ã¤", "ÃŸ", "Ã‰", "Ã€",
        "â€™", "â€˜", "â€œ", "â€\x9d", "â€“", "â€”", "â€¦", "â‚¬", "â„¢",
        "Â°", "Â£", "Â©", "Â®", "Â«", "Â»",
        "Å“", "Å¡", "Å¾", "Å¸",
    )
    _PROFILE_CACHE = None

    @classmethod
    def _profiles(cls):
        """Return the cached script-to-profile-map structure."""
        if cls._PROFILE_CACHE is None:
            cache = {"LATIN": [cls._build_profile(letters) for letters in cls.LATIN_PROFILES.values()]}
            for script, profiles in cls.SCRIPT_PROFILES.items():
                cache[script] = [cls._build_profile(letters) for letters in profiles.values()]
            cls._PROFILE_CACHE = cache
        return cls._PROFILE_CACHE

    @staticmethod
    def _build_profile(letters):
        """Turn a most-common-first letter string into a weight map."""
        total = len(letters)
        return {letter: total - index for index, letter in enumerate(letters)}

    @classmethod
    def has_bom(cls, data):
        """Return True when data starts with a known Unicode BOM."""
        return any(data.startswith(bom) for bom, _encoding in cls.BOM_ENCODINGS)

    @staticmethod
    def looks_utf16(data):
        """Return True when the byte layout looks like BOM-less UTF-16."""
        sample = data[:4096]
        if len(sample) < 4:
            return False
        even_nuls = sample[0::2].count(0)
        odd_nuls = sample[1::2].count(0)
        half = len(sample) // 2
        return even_nuls > half * 0.7 or odd_nuls > half * 0.7

    @staticmethod
    def _raw_script(char):
        """Return the uppercased Unicode script name for an alphabetic char."""
        if not char.isalpha():
            return None
        try:
            name = unicodedata.name(char)
        except ValueError:
            return None
        return name.split(" ", 1)[0]

    @classmethod
    def _script_counts(cls, text):
        """Return grouped counts of alphabetic characters per script."""
        counts = {}
        for char in text:
            script = cls._raw_script(char)
            if script is None:
                continue
            if script in cls.CJK_SCRIPTS:
                script = "CJK"
            counts[script] = counts.get(script, 0) + 1
        return counts

    @classmethod
    def _kana_count(cls, text):
        """Return the number of hiragana and katakana characters."""
        return sum(1 for char in text if cls._raw_script(char) in cls.KANA_SCRIPTS)

    @classmethod
    def _frequency_adjustment(cls, text, script):
        """Score how well the letters match the usual frequency of their script."""
        letters = [cls.FINAL_FORMS.get(char.lower(), char.lower()) for char in text if char.isalpha()]
        if not letters or script is None:
            return 0
        profiles = cls._profiles().get(script)
        if not profiles:
            return 0
        best = None
        for profile in profiles:
            known = sum(1 for letter in letters if letter in profile)
            if known < len(letters) * 0.7:
                continue
            average = sum(profile.get(letter, -6) for letter in letters) / len(letters)
            if best is None or average > best:
                best = average
        if best is None:
            return -10
        return 3 * (best - 12)

    @classmethod
    def _case_penalty(cls, text):
        """Penalise implausible casing caused by a wrong decoding."""
        penalty = 0
        previous = " "
        run = 0
        for char in text:
            if char.isupper():
                run += 1
                if previous.islower():
                    penalty += 6
            else:
                if run >= 3:
                    penalty += 4 * (run - 2)
                run = 0
            previous = char
        if run >= 3:
            penalty += 4 * (run - 2)
        return penalty

    @classmethod
    def score(cls, text):
        """Return a plausibility score; higher is more likely to be real text."""
        if not text:
            return 0
        printable = 0
        replacements = 0
        controls = 0
        letters = 0
        uppercase = 0
        for char in text:
            if char == "\ufffd":
                replacements += 1
                continue
            if char in "\t\n\r\f":
                printable += 1
                continue
            category = unicodedata.category(char)
            codepoint = ord(char)
            if category in ("Cc", "Cs", "Cn", "Co") or codepoint == 0x7F or 0x80 <= codepoint <= 0x9F:
                controls += 1
                continue
            printable += 1
            if char.isalpha():
                letters += 1
                if char.isupper():
                    uppercase += 1

        result = 2 * letters + printable - 100 * replacements - 40 * controls
        result -= cls._case_penalty(text)
        for marker in cls.MOJIBAKE_MARKERS:
            result -= 12 * text.count(marker)

        counts = cls._script_counts(text)
        if not counts:
            return result
        dominant = max(counts, key=counts.get)
        if dominant == "CJK":
            if counts[dominant] >= 8:
                result += 3 * counts[dominant]
            result += 6 * cls._kana_count(text)
        else:
            foreign = sum(count for script, count in counts.items() if script != dominant)
            result -= 3 * foreign
        if dominant in cls.CASED_SCRIPTS and letters > 20 and uppercase == 0:
            result -= 15
        result += cls._frequency_adjustment(text, dominant)
        return result

    @classmethod
    def detect(cls, data, *, forced=None):
        """Return ``(encoding, text)`` for the given bytes."""
        if not data:
            return "utf-8", ""
        if forced:
            return forced, data.decode(forced, errors="strict")

        for bom, encoding in cls.BOM_ENCODINGS:
            if data.startswith(bom):
                text = data.decode(encoding)
                if encoding != "utf-8-sig" and text.startswith("\ufeff"):
                    text = text[1:]
                return encoding, text

        if cls.looks_utf16(data):
            odd_nuls = data[1::2].count(0)
            even_nuls = data[0::2].count(0)
            encoding = "utf-16-le" if odd_nuls >= even_nuls else "utf-16-be"
            try:
                text = data.decode(encoding)
                if text.startswith("\ufeff"):
                    text = text[1:]
                return encoding, text
            except UnicodeDecodeError:
                pass

        if not any(byte >= 0x80 for byte in data):
            return "ascii", data.decode("ascii")

        try:
            return "utf-8", data.decode("utf-8")
        except UnicodeDecodeError:
            pass

        ranked = []
        high_ratio = sum(1 for byte in data if byte >= 0x80) / len(data)
        candidates = cls.SINGLE_BYTE_CANDIDATES + cls.MULTIBYTE_CANDIDATES
        if high_ratio <= 0.25:
            if any(byte in cls.UNDEFINED_CP1252_BYTES for byte in data):
                raise ValueError("file contains a byte undefined in Windows-1252; use --from-encoding")
            candidates = tuple(
                encoding for encoding in cls.SINGLE_BYTE_CANDIDATES
                if encoding in cls.WESTERN_ENCODINGS
            )
        for encoding in candidates:
            try:
                text = data.decode(encoding)
            except UnicodeDecodeError:
                if encoding in cls.MULTIBYTE_CANDIDATES:
                    continue
                text = data.decode(encoding, errors="replace")
            ranked.append((cls.score(text) + cls.ENCODING_PRIORS.get(encoding, 0), encoding, text))
        ranked.sort(key=lambda item: item[0], reverse=True)

        best = ranked[0]
        same_text = [item for item in ranked if item[2] == best[2]]
        if len(same_text) > 1:
            candidate_order = {
                encoding: index
                for index, encoding in enumerate(cls.SINGLE_BYTE_CANDIDATES + cls.MULTIBYTE_CANDIDATES)
            }
            best = min(same_text, key=lambda item: candidate_order[item[1]])

        if len(ranked) > 1:
            margin = best[0] - ranked[1][0]
            same_decoding = ranked[1][2] == best[2]
            minimum_margin = cls.AMBIGUITY_MARGIN if len(best[2]) >= 30 else 10
            if margin < minimum_margin and not same_decoding and best[1] not in cls.SAFE_ENCODINGS:
                raise ValueError(
                    f"ambiguous encoding ({best[1]} or {ranked[1][1]}); use --from-encoding"
                )
        if "\ufffd" in best[2]:
            raise ValueError(f"cannot decode cleanly as {best[1]}; use --from-encoding")
        if any(0x80 <= ord(char) <= 0x9F for char in best[2]):
            raise ValueError(
                f"{best[1]} leaves control characters in the text; use --from-encoding"
            )
        return best[1], best[2]


class MojibakeRepair:
    """Repair UTF-8 text that was decoded as Windows-1252 or Latin-1."""

    @classmethod
    def count_markers(cls, text):
        """Return how many classic mojibake markers the text contains."""
        return sum(text.count(marker) for marker in EncodingDetector.MOJIBAKE_MARKERS)

    @classmethod
    def repair(cls, text, *, max_passes=3):
        """Return text with double-encoded UTF-8 repaired as far as possible."""
        current = text
        for _pass in range(max_passes):
            if not cls.count_markers(current):
                break
            fixed = cls._repair_once(current)
            if fixed is None or fixed == current:
                break
            if "\ufffd" in fixed:
                break
            before = cls.count_markers(current)
            after = cls.count_markers(fixed)
            if after > before:
                break
            if after == before and len(fixed) >= len(current):
                break
            current = fixed
        return current

    @classmethod
    def _repair_once(cls, text):
        """Return one repaired pass, or None when the text cannot be repaired."""
        data = cls._mojibake_bytes(text)
        if data is None:
            return None
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None

    @staticmethod
    def _mojibake_bytes(text):
        """Return the legacy bytes that produced the mojibake text."""
        data = bytearray()
        for char in text:
            codepoint = ord(char)
            if codepoint <= 0xFF:
                data.append(codepoint)
                continue
            try:
                data.extend(char.encode("cp1252"))
            except UnicodeEncodeError:
                return None
        return bytes(data)

#--------------------------------------------------
# Converter
#--------------------------------------------------


class Utf8Converter(FileHandler):
    """Convert text files from a detected legacy encoding to UTF-8."""

    BINARY_SUFFIXES = frozenset({
        ".7z", ".avi", ".bmp", ".bin", ".bz2", ".class", ".db", ".dll", ".doc",
        ".docx", ".dylib", ".eot", ".exe", ".flac", ".gif", ".gz", ".ico", ".jar",
        ".jpeg", ".jpg", ".mkv", ".mov", ".mp3", ".mp4", ".odp", ".ods", ".odt",
        ".ogg", ".otf", ".pdf", ".png", ".ppt", ".pptx", ".pyc", ".rar", ".so",
        ".sqlite", ".tar", ".tif", ".tiff", ".ttf", ".wav", ".webp", ".woff",
        ".woff2", ".xls", ".xlsx", ".xz", ".zip",
    })
    SAMPLE_SIZE = 8192

    def __init__(self, *, logger=None):
        super().__init__(logger=logger)
        self.from_encoding = None
        self.to_encoding = "utf-8"
        self.bom = False
        self.backup = False
        self.fix_mojibake = False
        self.force_binary = False
        self.input_path = None
        self.errors = 0

    def process_file(self, path, *, output=None, dry_run=False):
        """Convert one file, reporting failures without aborting the run."""
        try:
            self._process_file(path, output=output, dry_run=dry_run)
        except (LookupError, OSError, UnicodeError, ValueError) as err:
            self.errors += 1
            self.files_skipped += 1
            self.logger.danger(f"{path}: {err}")

    def _process_file(self, path, *, output=None, dry_run=False):
        """Convert a single file."""
        data = path.read_bytes()

        if not self.force_binary and self.is_binary(path, data):
            self.logger.info(f"Skipping binary file: {path}")
            self.files_skipped += 1
            return

        encoding, text = EncodingDetector.detect(data, forced=self.from_encoding)
        repaired = False
        if self.fix_mojibake:
            fixed = MojibakeRepair.repair(text)
            if fixed != text:
                text = fixed
                repaired = True

        encoded = self.encode(text)
        target_encoding = codecs.lookup(self.to_encoding).name
        source_encoding = codecs.lookup(encoding).name
        needs_conversion = self.needs_conversion(
            data,
            source_encoding=source_encoding,
            target_encoding=target_encoding,
            repaired=repaired,
        )

        if output is None and not needs_conversion:
            self.logger.info(f"Already {self.to_encoding}: {path}")
            self.files_skipped += 1
            return

        target = self.target_path(path, output=output)
        self.files_processed += 1
        if dry_run:
            self.logger.success(f"[DRY RUN] Would convert: {path} ({encoding} -> {self.to_encoding})")
            return

        if output is None and self.backup:
            backup_path = path.with_name(path.name + ".bak")
            shutil.copy2(path, backup_path)
            self.logger.info(f"Backup: {backup_path}")

        target.parent.mkdir(parents=True, exist_ok=True)
        self.atomic_write(target, encoded)
        self.logger.success(f"Converted: {path} ({encoding} -> {self.to_encoding})")

    def needs_conversion(self, data, *, source_encoding, target_encoding, repaired):
        """Return True when the file bytes must be replaced."""
        if repaired:
            return True
        if source_encoding == "ascii":
            source_encoding = "utf-8"
        if source_encoding != target_encoding:
            return True
        if self.bom and target_encoding == "utf-8" and not data.startswith(codecs.BOM_UTF8):
            return True
        return False

    def encode(self, text):
        """Return the target bytes for the decoded text."""
        target_encoding = codecs.lookup(self.to_encoding).name
        if target_encoding == "utf-8" and self.bom:
            return codecs.BOM_UTF8 + text.encode("utf-8")
        return text.encode(self.to_encoding)

    def target_path(self, path, *, output=None):
        """Return the destination path for a source file."""
        if output is None:
            return path
        output_path = Path(output)
        if self.input_path is not None and Path(self.input_path).is_dir():
            try:
                relative = path.relative_to(self.input_path)
            except ValueError:
                relative = Path(path.name)
            return output_path / relative
        if output_path.exists() and output_path.is_dir():
            return output_path / path.name
        return output_path

    @classmethod
    def is_binary(cls, path, data):
        """Return True when the file is likely binary and should be skipped."""
        if path.suffix.lower() in cls.BINARY_SUFFIXES:
            return True
        sample = data[:cls.SAMPLE_SIZE]
        if b"\x00" not in sample:
            return False
        return not (EncodingDetector.has_bom(data) or EncodingDetector.looks_utf16(data))

    @staticmethod
    def atomic_write(path, data):
        """Write bytes to path atomically, preserving the original mode."""
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=path.name + ".",
            suffix=".tmp",
            dir=str(path.parent),
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
            if path.exists():
                shutil.copymode(path, temporary_path)
            os.replace(temporary_path, path)
        except BaseException:
            temporary_path.unlink(missing_ok=True)
            raise

#--------------------------------------------------
# Kernel
#--------------------------------------------------


class Kernel:
    """CLI application with metadata and execution."""

    def __init__(self, *, author, title, description):
        self.author = author
        self.title = title
        self.description = description
        self.script_file = Path(sys.argv[0]).resolve()
        self.name = self.script_file.stem
        self.install_dir = Path.home() / f".local/share/{self.author}" / self.name
        self.destination_file = self.install_dir / self.script_file.name
        self.completion_file = self.install_dir / f"{self.name}-completion.sh"
        self.bin_dir = Path.home() / '.local/bin'
        self.symlink_path = self.bin_dir / self.name
        self.quiet = False
        self.logger = None
        self.args = None

    @staticmethod
    def encoding_name(value):
        """Validate an encoding name for argparse."""
        try:
            codecs.lookup(value)
        except LookupError as err:
            raise argparse.ArgumentTypeError(f"unknown encoding: {value}") from err
        return value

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
        parser.add_argument('--from-encoding', type=self.encoding_name, default=None,
                            help='Force the source encoding instead of auto-detection (e.g. cp1252)')
        parser.add_argument('--to-encoding', type=self.encoding_name, default='utf-8',
                            help='Target encoding (default: utf-8)')
        parser.add_argument('--bom', action='store_true', help='Write a UTF-8 byte-order mark')
        parser.add_argument('--backup', action='store_true', help='Keep a .bak copy before in-place conversion')
        parser.add_argument('--fix-mojibake', action='store_true',
                            help='Repair double-encoded UTF-8 text such as "Ã©" to "é"')
        parser.add_argument('--binary', action='store_true', help='Process files that look binary')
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
        handler.input_path = Path(self.args.input)
        handler.from_encoding = self.args.from_encoding
        handler.to_encoding = self.args.to_encoding
        handler.bom = self.args.bom
        handler.backup = self.args.backup
        handler.fix_mojibake = self.args.fix_mojibake
        handler.force_binary = self.args.binary

    def run(self, handler_class=None):
        """Run the application with the given handler class."""
        if self._handle_early_arguments():
            return

        self.args = self.build_parser().parse_args()

        input_path = Path(self.args.input)
        if input_path.is_dir() and self.args.output:
            output_path = Path(self.args.output)
            if output_path.exists() and not output_path.is_dir():
                Console.error(f"output must be a directory when input is a directory: {output_path}")
                sys.exit(1)

        if handler_class is None:
            handler_class = FileHandler
        handler = handler_class(logger=self.logger)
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
        else:
            self.logger.warning("Processed 0 files")
        if handler.files_skipped > 0:
            self.logger.warning(f"Skipped {handler.files_skipped} files")
        if getattr(handler, "errors", 0) > 0:
            sys.exit(1)


if __name__ == '__main__':
    app = Kernel(
        author='TangoMan75',
        title='Text Encoding Converter',
        description='Convert Western Windows-1252 and other legacy text encodings to UTF-8.',
    )
    app.run(Utf8Converter)
