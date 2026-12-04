Feature: Convert legacy text encodings to UTF-8
  As a user with legacy text files
  I want to convert them to UTF-8 automatically
  So that I can read them without mojibake in modern tools.

  Background:
    Given the tool "conv_utf8" is available

  Scenario: Convert a Windows-1252 file in place
    Given a Windows-1252 file containing "Café €"
    When I run the "conv-utf8.py" script
    Then the file should contain valid UTF-8 text "Café €"

  Scenario: Leave a UTF-8 file unchanged
    Given a UTF-8 file containing "Déjà UTF-8"
    When I run the "conv-utf8.py" script
    Then the file should not be modified
    And the file should be reported as skipped

  Scenario: Leave an ASCII file unchanged
    Given a plain ASCII file
    When I run the "conv-utf8.py" script
    Then the file should not be modified

  Scenario: Convert a UTF-16 file with a byte-order mark
    Given a UTF-16 little-endian file with a byte-order mark
    When I run the "conv-utf8.py" script
    Then the file should be UTF-8 without a byte-order mark

  Scenario: Strip a UTF-8 byte-order mark by default
    Given a UTF-8 file with a byte-order mark
    When I run the "conv-utf8.py" script
    Then the file should be UTF-8 without a byte-order mark

  Scenario: Add a UTF-8 byte-order mark on request
    Given a UTF-8 file without a byte-order mark
    When I run the "conv-utf8.py" script with --bom
    Then the file should start with a UTF-8 byte-order mark

  Scenario: Preserve CRLF line endings
    Given a Windows-1252 file with CRLF line endings
    When I run the "conv-utf8.py" script
    Then the converted file should keep CRLF line endings

  Scenario: Convert a directory recursively
    Given a directory tree with legacy files
    When I run the "conv-utf8.py" script with --recursive
    Then every legacy text file in the tree should be converted to UTF-8

  Scenario: Preview changes with --dry-run
    Given a Windows-1252 file
    When I run the "conv-utf8.py" script with --dry-run
    Then the file should not be modified
    And the conversion should be reported

  Scenario: Keep a backup
    Given a Windows-1252 file
    When I run the "conv-utf8.py" script with --backup
    Then a .bak file should contain the original bytes

  Scenario: Write to another directory
    Given a directory tree with legacy files
    When I run the "conv-utf8.py" script with --recursive and --output
    Then converted files should mirror the source structure in the output directory

  Scenario: Skip binary files
    Given a binary file with a NUL byte
    When I run the "conv-utf8.py" script
    Then the binary file should not be modified

  Scenario: Repair mojibake on request
    Given a UTF-8 file containing "CafÃ©"
    When I run the "conv-utf8.py" script with --fix-mojibake
    Then the file should contain "Café"

  Scenario: Force a source encoding
    Given a file whose encoding cannot be detected reliably
    When I run the "conv-utf8.py" script with --from-encoding cp1251
    Then the file should be decoded as Windows-1251

  Scenario: Refuse an ambiguous detection
    Given a file whose encoding is ambiguous
    When I run the "conv-utf8.py" script without --from-encoding
    Then the file should not be modified
    And an ambiguity error should be reported

  Scenario: Quiet mode suppresses success messages
    Given a Windows-1252 file
    When I run the "conv-utf8.py" script with --quiet
    Then the file should be converted to UTF-8
    And conversion messages should be suppressed

  Scenario: Invalid encoding is a usage error
    Given a text file
    When I run the "conv-utf8.py" script with an unknown --from-encoding value
    Then the command should exit with code 2
