# optimize-svg.py

Reduce SVG file size by removing editor metadata, comments, unused identifiers, and redundant markup, then minifying numbers, paths, and styles.

## Requirements

- Python 3.10+
- No third-party dependency

## Usage

```bash
python3 optimize-svg.py <file-or-directory> [--output <path>] [--recursive]
```

Overwrite files in place:

```bash
python3 optimize-svg.py ./icons --recursive
```

Write optimized copies into another directory:

```bash
python3 optimize-svg.py ./icons --recursive --output ./dist
```

Preview changes without touching files:

```bash
python3 optimize-svg.py ./icons --recursive --dry-run -v
```

## CLI Arguments

|          Flag         |                          Description                          |
|-----------------------|---------------------------------------------------------------|
| `input`               | File or directory to process (required)                       |
| `--output`            | Output file or directory                                      |
| `--recursive`         | Enable recursive directory traversal                          |
| `--include`           | Include filter (glob pattern)                                 |
| `--exclude`           | Exclude filter (glob pattern)                                 |
| `--dry-run`           | Simulate actions without modifying anything                   |
| `--precision`         | Decimal digits kept in coordinates (default: `3`)             |
| `--keep-titles`       | Keep `<title>` and `<desc>` elements (removed by default)      |
| `--keep-metadata`     | Keep `<metadata>` elements                                    |
| `--keep-ids`          | Keep unreferenced `id` attributes                             |
| `--keep-classes`      | Keep unreferenced `class` attributes                          |
| `--keep-defs`         | Keep unreferenced gradients, filters, and patterns            |
| `--verbose`, `-v`     | Increase verbosity (stackable: `-v`, `-vv`, `-vvv`)           |
| `--quiet`             | Suppress non-error output; runtime errors are still reported  |
| `--log`               | Print the current log and stop                                |
| `--completion`        | Print a bash completion script and exit                       |

Exit codes: `0` success, `1` runtime error (malformed SVG, I/O error), `2` invalid command-line usage.

When `--output` is a directory and the input is a directory, the source tree is mirrored inside it. Files that are not `.svg` are skipped.

## What Gets Optimized

### Removed

- XML comments
- XML declaration (`<?xml ...?>`) and SVG doctype, unless it declares entities
- Editor data from Inkscape, Sodipodi, Illustrator, Sketch, Figma, Adobe, Dublin Core, and RDF namespaces
- `<metadata>` elements (unless `--keep-metadata`)
- `<title>` and `<desc>` elements (unless `--keep-titles`)
- Unreferenced `id` attributes
- Unreferenced `class` tokens
- CSS rules whose selectors cannot match the document
- Unreferenced gradients, patterns, filters, clip paths, masks, and markers inside `<defs>` (unless `--keep-defs`)
- Empty `<g>`, `<defs>`, and `<style>` elements
- Empty attributes such as `id=""`, `class=""`, and `fill=""`
- Redundant namespace declarations (`xmlns:xlink`, `xmlns:svg`, editor namespaces)
- Formatting whitespace between elements
- Trailing newlines at the end of the file (the output never ends with a newline)

### Minified

- Path data (`d`): redundant spaces, commas, and zeros
- Coordinate attributes, `points`, `viewBox`, `stroke-dasharray`: redundant zeros and separators
- Transforms: whitespace and separators between functions
- Numbers: `10.000` becomes `10`, `0.500` becomes `.5`, and coordinates are rounded with `--precision`
- Colors: `#FFFFFF` becomes `#fff`, `rgb(255, 0, 0)` becomes `#f00`, and `white` becomes `#fff`
- Inline `style` attributes: whitespace, duplicate properties, trailing semicolons, and declarations already set as attributes (when no stylesheet can override them)
- Embedded CSS: comments, whitespace, duplicate declarations, and trailing semicolons
- Class attributes: duplicate tokens and extra whitespace

## Identifiers and References

An `id` is kept when it is referenced anywhere in the document, including:

- `url(#id)` paint servers, clips, masks, filters, and markers
- `href="#id"` and `xlink:href="#id"`
- ARIA attributes such as `aria-labelledby`
- SMIL timing such as `begin="box.click"`
- CSS selectors such as `#icon` and `url(#gradient)`

A class is kept when an embedded stylesheet targets it. Scripts and `on*` event
handlers disable identifier, class, CSS, and definition pruning, because they
may add or query those names at runtime. External stylesheets (`@import`,
`<link rel="stylesheet">`, or `<?xml-stylesheet?>`) disable identifier, class,
and definition pruning, because they may target names declared elsewhere.

## Examples

| Input | Output |
|-------|--------|
| `<rect id="unused"/>` | `<rect/>` |
| `<rect fill="#FFFFFF"/>` | `<rect fill="#fff"/>` |
| `<path d="M 10.0 20.0 L 30.5 -40.0 Z"/>` | `<path d="M10 20L30.5-40Z"/>` |
| `<g transform="translate( 10.0 , 20.5 )"><rect/></g>` | `<g transform="translate(10,20.5)"><rect/></g>` |
| `<style>.a { fill: #FFF; }</style><rect class="a b"/>` | `<style>.a{fill:#fff}</style><rect class="a"/>` |
| `<linearGradient id="unused"><stop/></linearGradient>` | removed from `<defs>` |

## Safety Notes

- Output is UTF-8, without the XML declaration.
- Output never ends with a newline; trailing newlines from the source are removed.
- The SVG root element is validated; other XML documents are rejected.
- Malformed input is reported and skipped, and the process exits with code `1`.
- Removing unreferenced identifiers is safe for standalone files. If an external stylesheet or script references them, use `--keep-ids` and `--keep-classes`.
- `<title>` and `<desc>` are removed by default; use `--keep-titles` when accessibility metadata must stay.
- `--precision 0` keeps integer coordinates; lower values can slightly change rendering.
