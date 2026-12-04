Feature: Optimize SVG files
  As an SVG Author
  I want to shrink SVG files automatically
  So that assets load faster and repositories stay small.

  Background:
    Given the tool "optimize_svg" is available

  Scenario: Remove comments, declarations, and editor metadata
    Given an SVG file containing comments, an XML declaration, a doctype, and Inkscape metadata
    When I run the "optimize-svg.py" script
    Then the output should not contain comments, the XML declaration, the doctype, or editor namespaces
    And the output should still contain the SVG root element

  Scenario: Remove title and description elements by default
    Given an SVG file containing title and desc elements
    When I run the "optimize-svg.py" script
    Then the title and desc elements should be removed

  Scenario: Keep title and description elements when requested
    Given an SVG file containing title and desc elements
    When I run the "optimize-svg.py" script with --keep-titles
    Then the title and desc elements should be preserved

  Scenario: Remove unused ids and classes
    Given an SVG file containing elements with unused ids and classes
    When I run the "optimize-svg.py" script
    Then unused id attributes should be removed
    And unused class attributes should be removed

  Scenario: Keep referenced ids and classes
    Given an SVG file where a gradient id is referenced by url()
    And a class is targeted by an embedded stylesheet rule
    When I run the "optimize-svg.py" script
    Then the referenced id should be kept
    And the targeted class should be kept

  Scenario: Remove unreferenced definitions
    Given an SVG file with an unused gradient inside defs
    When I run the "optimize-svg.py" script
    Then the unused gradient should be removed

  Scenario: Minify path data and numbers
    Given an SVG file containing a path with spaces, commas, and trailing zeros
    When I run the "optimize-svg.py" script
    Then path data separators and redundant zeros should be removed
    And numbers should be rounded to the configured precision

  Scenario: Minify colors and inline styles
    Given an SVG file using "#FFFFFF", "rgb(255,0,0)", and spaced style declarations
    When I run the "optimize-svg.py" script
    Then colors should use their shortest notation
    And style declarations should be compact

  Scenario: Remove trailing newlines
    Given an SVG file ending with one or more newlines
    When I run the "optimize-svg.py" script
    Then the output should not end with a newline

  Scenario: Preserve scripts and dynamic identifiers
    Given an SVG file containing a script element that queries an id
    When I run the "optimize-svg.py" script
    Then the queried id should be kept
    And CSS pruning should be skipped

  Scenario: Mirror a directory into an output directory
    Given a directory containing SVG files in nested folders
    When I run the script with --recursive and --output
    Then optimized files should keep their relative paths in the output directory

  Scenario: Dry run leaves files untouched
    Given an SVG file
    When I run the script with --dry-run
    Then the file should remain unchanged
    And the byte savings should be reported

  Scenario: Reject malformed SVG files
    Given a file with unclosed tags
    When I run the "optimize-svg.py" script
    Then the file should be reported as an error
    And the script should exit with code 1

  Scenario: Keep identifiers when requested
    Given an SVG file with unreferenced ids and classes
    When I run the script with --keep-ids and --keep-classes
    Then the ids and classes should be preserved
