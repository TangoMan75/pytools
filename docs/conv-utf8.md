# conv-utf8.py

Convert legacy text encodings to UTF-8 without producing mojibake.

The converter inspects each file, guesses its source encoding, decodes the text,
and writes it back as UTF-8. Windows-1252 is the preferred detection for
Western European text, but UTF-16, ISO-8859-*, Mac Roman, Windows-1250/1251/
1253/1255/1256, KOI8-R, and the common Japanese/Chinese/Korean encodings are
also recognized.

## Requirements

- Python 3.10+
- Standard library only

## Usage

```bash
python3 conv-utf8.py <file-or-directory>
```

## CLI Arguments

| Flag | Description |
|------|-------------|
| `input` | File or directory to process (required) |
| `--output` | Output file, or output directory when input is a directory |
| `--recursive` | Traverse directories recursively |
| `--include` | Include filter (glob pattern) |
| `--exclude` | Exclude filter (glob pattern) |
| `--dry-run` | Report what would change without writing anything |
| `--from-encoding ENC` | Force the source encoding instead of auto-detection |
| `--to-encoding ENC` | Target encoding (default: `utf-8`) |
| `--bom` | Write a UTF-8 byte-order mark |
| `--backup` | Keep a `.bak` copy before an in-place conversion |
| `--fix-mojibake` | Repair double-encoded UTF-8 such as `Ã©` to `é` |
| `--binary` | Process files that look binary |
| `--log` | Print today's log file and exit |
| `-v`, `--verbose` | Increase verbosity (stackable: `-v`, `-vv`, `-vvv`) |
| `--quiet` | Suppress non-error output; runtime errors are still reported |
| `--completion` | Print a bash completion script and exit |

## Behavior

- Files that are already valid UTF-8 are left untouched.
- Pure ASCII files are left untouched because ASCII is already valid UTF-8.
- UTF-8, UTF-16, and UTF-32 byte-order marks are recognized. A UTF-8 BOM is
  removed by default; use `--bom` to add one.
- Line endings are preserved byte-for-byte (`\r\n` stays `\r\n`).
- In-place writes are atomic: content is written to a temporary file and then
  moved over the original.
- Files with known binary extensions, or with NUL bytes that do not look like
  UTF-16, are skipped.
- If detection is too close to call, the file is reported as ambiguous and left
  untouched. Use `--from-encoding` to resolve it explicitly.
- With `--fix-mojibake`, the classic UTF-8-decoded-as-Windows-1252 pattern is
  reversed. This is opt-in because it changes text that is already valid UTF-8.

## Supported Auto-Detection

Single-byte encodings:

- `cp1252` (Windows-1252, Western Europe)
- `cp1250`, `cp1254`, `cp1257` (Central Europe, Turkish, Baltic)
- `iso8859-15`, `iso8859-1`
- `mac_roman`, `cp437`, `cp850`
- `cp1251`, `koi8-r` (Cyrillic)
- `cp1253` (Greek)
- `cp1255` (Hebrew), `cp1256` (Arabic), `cp1258` (Vietnamese)

Multibyte encodings:

- `shift_jis`, `cp932`, `euc-jp` (Japanese)
- `gb18030`, `big5` (Chinese)
- `euc-kr` (Korean)

Chinese and other encodings can be indistinguishable from one another when only
a small amount of text is available. In that case the file is not modified.

## Examples

Convert a single Windows-1252 file in place:

```bash
python3 conv-utf8.py old-notes.txt
```

Convert an entire tree, keeping backups:

```bash
python3 conv-utf8.py ./archive --recursive --backup -v
```

Preview changes without writing:

```bash
python3 conv-utf8.py ./archive --recursive --dry-run -v
```

Write converted copies into another directory:

```bash
python3 conv-utf8.py ./archive --recursive --output ./archive-utf8
```

Convert a forced legacy encoding:

```bash
python3 conv-utf8.py cyrillic.txt --from-encoding cp1251
```

Repair existing mojibake:

```bash
python3 conv-utf8.py ./posts --recursive --fix-mojibake -v
```

## Exit Codes

| Code | Meaning |
|------|---------|
| `0` | All selected files processed successfully |
| `1` | Runtime error, such as a missing input or a file that could not be processed |
| `2` | Invalid command-line usage |

## Notes

- Auto-detection is a heuristic. `--from-encoding` is the reliable option when
  the source encoding is known.
- Known binary extensions are skipped even with `--include`; use `--binary` only
  when you really mean to process such a file.
