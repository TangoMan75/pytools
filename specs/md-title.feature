Feature: Markdown Titles

  As a markdown author
  I want to prepend a title derived from each file name
  So that documents start with a readable heading.

  Scenario: Prepend the filename as-is by default
    Given a markdown file "my-note.md" with content "Body text."
    When I run md-title on "my-note.md"
    Then the file should start with "# my-note" followed by a blank line

  Scenario: Prepend a Title Case heading with --title-case
    Given a markdown file "my_interesting-document.md"
    When I run md-title with --title-case on "my_interesting-document.md"
    Then the file should start with "# My Interesting Document"

  Scenario: Derive Title Case title from numeric prefix
    Given a markdown file "001_the_tangoman_method.md"
    When I run md-title with --title-case on "001_the_tangoman_method.md"
    Then the file should start with "# 001 The Tangoman Method"

  Scenario: Strip a leading date in Title Case mode
    Given a markdown file "2024-01-15_my_notes.md"
    When I run md-title with --title-case on "2024-01-15_my_notes.md"
    Then the file should start with "# My Notes"

  Scenario: Keep the leading date and separators by default
    Given a markdown file "2024-01-15_my_notes.md"
    When I run md-title on "2024-01-15_my_notes.md"
    Then the file should start with "# 2024-01-15_my_notes"

  Scenario: Skip a file that already has an H1 heading
    Given a markdown file "note.md" starting with "# Existing Title"
    When I run md-title on "note.md"
    Then the file should remain unchanged

  Scenario: Force replaces an existing H1 heading
    Given a markdown file "note.md" starting with "# Existing Title"
    When I run md-title with --force on "note.md"
    Then the heading should be replaced with "# note"
    And the rest of the content should be preserved

  Scenario: Force replaces an existing H1 heading in Title Case
    Given a markdown file "note.md" starting with "# Existing Title"
    When I run md-title with --force --title-case on "note.md"
    Then the heading should be replaced with "# Note"

  Scenario: Force preserves leading blank lines and BOM when replacing
    Given a markdown file "note.md" with a BOM and leading blank lines before "# Existing Title"
    When I run md-title with --force on "note.md"
    Then the existing heading should be replaced with "# note"
    And the BOM and leading blank lines should be preserved

  Scenario: Force prepends when no heading exists
    Given a markdown file "note.md" without an H1 heading
    When I run md-title with --force on "note.md"
    Then the file should start with "# note" followed by a blank line

  Scenario: Detect a heading after a UTF-8 BOM
    Given a markdown file "note.md" starting with a UTF-8 BOM and "# Existing Title"
    When I run md-title on "note.md"
    Then the file should remain unchanged

  Scenario: H2 heading does not count as an existing title
    Given a markdown file "note.md" starting with "## Section"
    When I run md-title on "note.md"
    Then the file should start with "# note"

  Scenario: Dry run leaves files unchanged
    Given a markdown file "note.md"
    When I run md-title with --dry-run on "note.md"
    Then the file should not be modified

  Scenario: Process a directory recursively
    Given a directory containing a nested markdown file
    When I run md-title with --recursive on the directory
    Then the nested markdown file should start with its derived title

  Scenario: Non-recursive directory processing skips nested files
    Given a directory containing a nested markdown file
    When I run md-title on the directory
    Then the nested markdown file should remain unchanged

  Scenario: Skip non-markdown files
    Given a plain text file "note.txt"
    When I run md-title on "note.txt"
    Then the file should remain unchanged

  Scenario: Write results to an output directory
    Given a directory containing nested markdown files
    When I run md-title with --recursive --output to a target directory
    Then the target directory should receive files with matching relative paths

  Scenario: Quiet mode suppresses non-error output
    Given a markdown file "note.md"
    When I run md-title with --quiet --verbose on "note.md"
    Then the file should be processed without standard output

  Scenario: Missing input exits with status 1
    Given a path that does not exist
    When I run md-title on the missing path
    Then the command should exit with status 1
