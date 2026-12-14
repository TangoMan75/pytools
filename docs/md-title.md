# md-title

Prepend a Markdown title derived from each file name.

## Overview

This tool adds a level-one Markdown heading to markdown files based on the
filename. By default the filename stem is prepended as-is without the extension.
With `--title-case`, hyphens and underscores become spaces, repeated whitespace
is collapsed, the first letter of each word is capitalised, and a leading
`YYYY-MM-DD` date prefix is removed. Files that already start with an H1 heading
are skipped unless `--force` is used, in which case the existing heading title
is replaced.

## Usage

```bash
python3 md-title.py <input> [options]
```

## Arguments

| Argument |             Description              |
|----------|--------------------------------------|
| `input`  | Path to a markdown file or directory |

## Options

|         Option          |                         Description                          |
|-------------------------|--------------------------------------------------------------|
| `--output`              | Write results to an output file or directory                 |
| `--recursive`           | Enable recursive directory traversal                         |
| `--include`             | Include filter (glob pattern)                                |
| `--exclude`             | Exclude filter (glob pattern)                                |
| `--dry-run`             | Simulate actions without modifying anything                  |
| `--title-case`          | Convert filename to Title Case and strip leading date prefix |
| `--force`               | Replace the existing H1 heading title (or prepend if none)   |
| `--log`                 | Print the current log file and stop                          |
| `--verbose`, `-v`       | Increase verbosity (stackable)                               |
| `--quiet`               | Suppress non-error output; runtime errors are still reported |
| `--completion`          | Print a bash completion script and exit                      |

## Title Generation

The `.md` extension is always removed. Without `--title-case`, the remaining
filename stem is used as-is.

With `--title-case`, the title is derived by:

1. Removing a leading `YYYY-MM-DD_` or `YYYY-MM-DD-` date prefix if present
2. Replacing hyphens and underscores with spaces
3. Collapsing repeated whitespace
4. Upper-casing the first letter of each word

|           Filename            |           Default            |    With `--title-case`    |
|-------------------------------|------------------------------|---------------------------|
| `my-document.md`              | my-document                  | My Document               |
| `my_document.md`              | my_document                  | My Document               |
| `my_interesting-document.md`  | my_interesting-document      | My Interesting Document   |
| `001_the_tangoman_method.md`  | 001_the_tangoman_method      | 001 The Tangoman Method   |
| `2024-01-15_my_notes.md`      | 2024-01-15_my_notes          | My Notes                  |

## Existing Headings

A file is considered to already have a title when its first non-blank line
starts with `# ` (H1). A leading UTF-8 BOM is ignored during detection. Use
`--force` to replace the existing heading line with the generated title while
preserving the rest of the document (including line endings and BOM). If the
file has no H1 heading, `--force` prepends the generated title as usual.

## Examples

Add a title to a single file in place:

```bash
python3 md-title.py notes/my-note.md
```

Result:

```markdown
# my-note

...existing content...
```

Convert the filename to Title Case:

```bash
python3 md-title.py notes/2024-01-15_my-note.md --title-case
```

Result:

```markdown
# My Note

...existing content...
```

Process a directory recursively:

```bash
python3 md-title.py ./notes --recursive --title-case
```

Replace an existing title:

```bash
python3 md-title.py notes/my-note.md --force --title-case
```

Given `# Old Title`, the result is:

```markdown
# My Note

...existing content...
```

Preview changes without writing files:

```bash
python3 md-title.py ./notes --recursive --dry-run -v
```

Write results into a separate directory, mirroring the source layout:

```bash
python3 md-title.py ./notes --recursive --output ./dist
```

## Exit Codes

| Code |                  Description                  |
|------|-----------------------------------------------|
|    0 | Success                                       |
|    1 | Runtime error (for example missing input path) |
|    2 | Invalid command-line usage                    |
