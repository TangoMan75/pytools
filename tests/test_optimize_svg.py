#!/usr/bin/env python3
"""Tests for optimize_svg module."""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

_SPEC = importlib.util.spec_from_file_location(
    "optimize_svg", Path(__file__).parents[1] / "optimize-svg.py"
)
optimize_svg = importlib.util.module_from_spec(_SPEC)
sys.modules["optimize_svg"] = optimize_svg
_SPEC.loader.exec_module(optimize_svg)


def optimize(markup, **options):
    """Return optimized markup for a small SVG document."""
    return optimize_svg.SvgOptimizer(**options).optimize(markup)


SVG_OPEN = '<svg xmlns="http://www.w3.org/2000/svg">'
SVG_CLOSE = "</svg>"


class MockLogger:
    """Capture log messages for assertions."""

    def __init__(self):
        self.messages = []

    def _record(self, level, message):
        self.messages.append((level, message))

    def success(self, message):
        """Record a success message."""
        self._record("success", message)

    def info(self, message):
        """Record an info message."""
        self._record("info", message)

    def warning(self, message):
        """Record a warning message."""
        self._record("warning", message)

    def danger(self, message):
        """Record an error message."""
        self._record("danger", message)


class TestSvgOptimizer(unittest.TestCase):
    """Tests for the SVG optimizer pipeline."""

    def test_removes_xml_declaration_and_doctype(self):
        """Drop the XML declaration and the SVG doctype."""
        markup = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
            '"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
            f"{SVG_OPEN}<rect/>{SVG_CLOSE}"
        )
        self.assertEqual(optimize(markup), f"{SVG_OPEN}<rect/>{SVG_CLOSE}")

    def test_keeps_doctype_with_internal_entities(self):
        """Keep a doctype that declares entities still used by the document."""
        markup = (
            '<!DOCTYPE svg [<!ENTITY ns "http://www.w3.org/2000/svg">]>\n'
            '<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>'
        )
        self.assertIn("<!ENTITY", optimize(markup))

    def test_keeps_non_xml_processing_instructions(self):
        """Preserve stylesheet processing instructions."""
        markup = (
            '<?xml-stylesheet href="style.css" type="text/css"?>'
            f"{SVG_OPEN}<rect/>{SVG_CLOSE}"
        )
        self.assertIn("<?xml-stylesheet", optimize(markup))

    def test_removes_comments(self):
        """Remove XML comments."""
        markup = f"{SVG_OPEN}<!-- hello --><rect/><!-- bye -->{SVG_CLOSE}"
        self.assertEqual(optimize(markup), f"{SVG_OPEN}<rect/>{SVG_CLOSE}")

    def test_removes_editor_metadata_and_namespaces(self):
        """Strip Inkscape and Sodipodi data plus the metadata block."""
        markup = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            'xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" '
            'inkscape:version="1.0">'
            '<sodipodi:namedview id="namedview"/>'
            '<metadata><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"/></metadata>'
            '<rect inkscape:label="layer" fill="red"/>'
            "</svg>"
        )
        self.assertEqual(
            optimize(markup),
            f'{SVG_OPEN}<rect fill="red"/>{SVG_CLOSE}',
        )

    def test_keeps_metadata_when_requested(self):
        """Keep the metadata element with --keep-metadata."""
        markup = f"{SVG_OPEN}<metadata>x</metadata><rect/>{SVG_CLOSE}"
        result = optimize(markup, keep_metadata=True)
        self.assertIn("<metadata>x</metadata>", result)

    def test_removes_title_and_desc_by_default(self):
        """Remove accessibility elements by default."""
        markup = f"{SVG_OPEN}<title>Icon</title><desc>An icon</desc><rect/>{SVG_CLOSE}"
        result = optimize(markup)
        self.assertNotIn("<title>", result)
        self.assertNotIn("<desc>", result)

    def test_keeps_title_and_desc_when_requested(self):
        """Keep accessibility elements with --keep-titles."""
        markup = f"{SVG_OPEN}<title>Icon</title><desc>An icon</desc><rect/>{SVG_CLOSE}"
        result = optimize(markup, keep_titles=True)
        self.assertIn("<title>Icon</title>", result)
        self.assertIn("<desc>An icon</desc>", result)

    def test_removes_unused_ids(self):
        """Drop ids that nothing references."""
        markup = f'{SVG_OPEN}<rect id="unused"/><use href="#used"/><path id="used"/>{SVG_CLOSE}'
        result = optimize(markup)
        self.assertNotIn('id="unused"', result)
        self.assertIn('id="used"', result)

    def test_keeps_ids_referenced_by_url(self):
        """Keep ids referenced by url() paint servers."""
        markup = (
            f"{SVG_OPEN}<defs><linearGradient id=\"grad\"><stop/></linearGradient></defs>"
            '<rect fill="url(#grad)"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn('id="grad"', result)
        self.assertIn('fill="url(#grad)"', result)

    def test_keeps_ids_referenced_by_aria(self):
        """Keep ids referenced by ARIA attributes."""
        markup = f'{SVG_OPEN}<text id="label">Hi</text><rect aria-labelledby="label"/>{SVG_CLOSE}'
        result = optimize(markup)
        self.assertIn('id="label"', result)

    def test_keeps_ids_referenced_by_smil(self):
        """Keep ids referenced by SMIL begin attributes."""
        markup = f'{SVG_OPEN}<rect id="box"/><animate begin="box.click" attributeName="x"/>{SVG_CLOSE}'
        result = optimize(markup)
        self.assertIn('id="box"', result)

    def test_removes_unused_classes(self):
        """Drop classes with no matching style rule."""
        markup = f'{SVG_OPEN}<rect class="one two"/>{SVG_CLOSE}'
        self.assertEqual(optimize(markup), f"{SVG_OPEN}<rect/>{SVG_CLOSE}")

    def test_keeps_classes_used_by_stylesheet(self):
        """Keep classes that a stylesheet targets."""
        markup = (
            f"{SVG_OPEN}<style>.one{{fill:red}}</style>"
            '<rect class="one extra"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn('<rect class="one"/>', result)
        self.assertIn(".one{fill:red}", result)
        self.assertNotIn("extra", result)

    def test_removes_dead_css_selectors(self):
        """Drop rules for classes and ids absent from the document."""
        markup = (
            f"{SVG_OPEN}<style>"
            ".present{fill:red}.missing{fill:blue}#gone{fill:green}"
            "</style>"
            '<rect class="present"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn(".present{fill:red}", result)
        self.assertNotIn(".missing", result)
        self.assertNotIn("#gone", result)

    def test_prunes_css_inside_media_queries(self):
        """Prune dead selectors nested inside at-rules."""
        markup = (
            f"{SVG_OPEN}<style>@media (min-width:600px){{"
            ".present{display:block}.missing{display:none}"
            "}}</style>"
            '<rect class="present"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn(".present{display:block}", result)
        self.assertNotIn(".missing", result)

    def test_removes_unused_definitions(self):
        """Drop paint servers that are never referenced."""
        markup = (
            f"{SVG_OPEN}<defs>"
            '<linearGradient id="used"><stop/></linearGradient>'
            '<linearGradient id="unused"><stop/></linearGradient>'
            "</defs>"
            '<rect fill="url(#used)"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn('id="used"', result)
        self.assertNotIn('id="unused"', result)

    def test_keeps_unused_definitions_when_requested(self):
        """Keep definitions with --keep-defs."""
        markup = (
            f"{SVG_OPEN}<defs><linearGradient id=\"unused\"><stop/></linearGradient></defs>"
            f"{SVG_CLOSE}"
        )
        result = optimize(markup, keep_defs=True)
        self.assertIn('id="unused"', result)

    def test_removes_empty_containers(self):
        """Drop empty groups, defs, and styles."""
        markup = f"{SVG_OPEN}<g><g></g></g><defs></defs><style></style><rect/>{SVG_CLOSE}"
        self.assertEqual(optimize(markup), f"{SVG_OPEN}<rect/>{SVG_CLOSE}")

    def test_removes_containers_with_only_comments(self):
        """Drop containers whose only content was a comment."""
        markup = f"{SVG_OPEN}<g><!-- note --></g><defs><!-- note --></defs><rect/>{SVG_CLOSE}"
        self.assertEqual(optimize(markup), f"{SVG_OPEN}<rect/>{SVG_CLOSE}")

    def test_minifies_path_data(self):
        """Remove redundant path separators and zeros."""
        markup = f'{SVG_OPEN}<path d="M 10.0 20.0 L 30.5 -40.0 Z"/>{SVG_CLOSE}'
        result = optimize(markup)
        self.assertIn('d="M10 20L30.5-40Z"', result)

    def test_rounds_coordinates_with_precision(self):
        """Round coordinates with the configured precision."""
        markup = f'{SVG_OPEN}<path d="M 1.23456 2.34567"/>{SVG_CLOSE}'
        self.assertIn('d="M1.235 2.346"', optimize(markup))
        self.assertIn('d="M1 2"', optimize(markup, precision=0))

    def test_keeps_full_precision_when_disabled(self):
        """Keep original decimals with --precision -1 equivalent."""
        markup = f'{SVG_OPEN}<path d="M 1.23456 2.34567"/>{SVG_CLOSE}'
        self.assertIn('d="M1.23456 2.34567"', optimize(markup, precision=None))

    def test_normalizes_numbers_in_attributes(self):
        """Normalize numbers in dimensions and viewBox."""
        markup = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="100.000" height="50.0" '
            'viewBox="0.0 0.0 100.00 50.0"><rect x="1.500" width="10"/></svg>'
        )
        result = optimize(markup)
        self.assertIn('width="100"', result)
        self.assertIn('viewBox="0 0 100 50"', result)
        self.assertIn('x="1.5"', result)

    def test_minifies_transforms(self):
        """Compact transform lists."""
        markup = f'{SVG_OPEN}<g transform="translate( 10.0 , 20.500 ) rotate( 45.0 )"><rect/></g>{SVG_CLOSE}'
        self.assertIn('transform="translate(10,20.5)rotate(45)"', optimize(markup))

    def test_shortens_colors(self):
        """Shorten hex colors and convert rgb() and named colors."""
        markup = (
            f"{SVG_OPEN}"
            '<rect fill="#FFFFFF" stroke="#AABBCC" color="rgb(255,0,0)"/>'
            '<circle fill="white"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn('fill="#fff"', result)
        self.assertIn('stroke="#abc"', result)
        self.assertIn('color="#f00"', result)

    def test_minifies_style_attribute(self):
        """Compact inline styles."""
        markup = f'{SVG_OPEN}<rect style="fill: #FF0000 ; stroke: none ;"/>{SVG_CLOSE}'
        self.assertIn('style="fill:#f00;stroke:none"', optimize(markup))

    def test_drops_style_declarations_duplicated_by_attributes(self):
        """Remove inline properties already set as attributes."""
        markup = f'{SVG_OPEN}<rect fill="red" style="fill:red;stroke:none"/>{SVG_CLOSE}'
        self.assertIn('style="stroke:none"', optimize(markup))

    def test_keeps_style_attributes_when_a_stylesheet_exists(self):
        """Do not hoist or drop inline styles when CSS rules can override them."""
        markup = (
            f"{SVG_OPEN}<style>.x{{fill:blue}}</style>"
            '<rect class="x" fill="red" style="fill:red"/>'
            f"{SVG_CLOSE}"
        )
        self.assertIn('style="fill:red"', optimize(markup))

    def test_removes_empty_attributes(self):
        """Drop attributes left without a value."""
        markup = f'{SVG_OPEN}<rect id="" class="" fill=""/>{SVG_CLOSE}'
        self.assertEqual(optimize(markup), f"{SVG_OPEN}<rect/>{SVG_CLOSE}")

    def test_collapses_formatting_whitespace(self):
        """Remove indentation between elements."""
        markup = f"{SVG_OPEN}\n  <g>\n    <rect/>\n  </g>\n{SVG_CLOSE}"
        self.assertEqual(optimize(markup), f"{SVG_OPEN}<g><rect/></g>{SVG_CLOSE}")

    def test_preserves_spaces_inside_text(self):
        """Keep meaningful whitespace between text spans."""
        markup = f"{SVG_OPEN}<text><tspan>a</tspan> <tspan>b</tspan></text>{SVG_CLOSE}"
        self.assertIn("<tspan>a</tspan> <tspan>b</tspan>", optimize(markup))

    def test_removes_unused_xlink_namespace(self):
        """Drop xmlns:xlink when no xlink attribute is used."""
        markup = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink"><rect/></svg>'
        )
        self.assertNotIn("xmlns:xlink", optimize(markup))

    def test_keeps_used_xlink_namespace(self):
        """Keep xmlns:xlink when an xlink attribute is used."""
        markup = (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink">'
            '<use xlink:href="#icon"/><path id="icon"/></svg>'
        )
        result = optimize(markup)
        self.assertIn("xmlns:xlink", result)
        self.assertIn('xlink:href="#icon"', result)

    def test_minifies_css_in_cdata(self):
        """Minify CSS wrapped in a CDATA section."""
        markup = (
            f"{SVG_OPEN}<style><![CDATA[.a {{ fill: #FFFFFF; }}]]></style>"
            '<rect class="a"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn(".a{fill:#fff}", result)

    def test_external_stylesheets_disable_identifier_removal(self):
        """Keep ids and classes that an imported stylesheet may target."""
        markup = (
            f"{SVG_OPEN}<style>@import url(\"external.css\");</style>"
            '<rect id="from-css" class="external"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn('id="from-css"', result)
        self.assertIn('class="external"', result)

    def test_stylesheet_processing_instruction_disables_identifier_removal(self):
        """Keep identifiers when an external stylesheet is linked."""
        markup = (
            '<?xml-stylesheet href="external.css" type="text/css"?>'
            f'{SVG_OPEN}<rect id="from-css" class="external"/>{SVG_CLOSE}'
        )
        result = optimize(markup)
        self.assertIn('id="from-css"', result)
        self.assertIn('class="external"', result)

    def test_scripts_disable_identifier_removal(self):
        """Keep ids and classes when a script may use them."""
        markup = (
            f'{SVG_OPEN}<script>document.querySelector("#icon").classList.add("on");</script>'
            '<rect id="icon" class="off"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn('id="icon"', result)
        self.assertIn('class="off"', result)

    def test_scripts_disable_css_pruning(self):
        """Keep CSS rules when a script may add classes dynamically."""
        markup = (
            f"{SVG_OPEN}<style>.added{{fill:red}}</style>"
            '<script>el.classList.add("added");</script><rect/>'
            f"{SVG_CLOSE}"
        )
        self.assertIn(".added{fill:red}", optimize(markup))

    def test_keeps_keyframes(self):
        """Keep keyframe rules even though their selectors are not tags."""
        markup = (
            f"{SVG_OPEN}<style>@keyframes spin{{from{{opacity:0}}to{{opacity:1}}}}</style>"
            '<rect style="animation:spin 1s"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn("@keyframes spin", result)
        self.assertIn("from{opacity:0}to{opacity:1}", result)

    def test_ignores_non_css_stylesheets(self):
        """Leave preprocessor stylesheets untouched."""
        markup = f"{SVG_OPEN}<style type=\"text/less\">.a {{ color: red; }}</style>{SVG_CLOSE}"
        result = optimize(markup)
        self.assertIn(".a { color: red; }", result)

    def test_removes_unused_ids_when_not_kept(self):
        """The default removes ids; --keep-ids preserves them."""
        markup = f'{SVG_OPEN}<rect id="unused"/>{SVG_CLOSE}'
        self.assertNotIn("unused", optimize(markup))
        self.assertIn('id="unused"', optimize(markup, keep_ids=True))

    def test_removes_unused_classes_when_not_kept(self):
        """The default removes classes; --keep-classes preserves them."""
        markup = f'{SVG_OPEN}<rect class="unused"/>{SVG_CLOSE}'
        self.assertNotIn("unused", optimize(markup))
        self.assertIn('class="unused"', optimize(markup, keep_classes=True))

    def test_minifies_points_and_viewbox_lists(self):
        """Collapse comma-separated coordinate lists."""
        markup = (
            f"{SVG_OPEN}<polygon points=\"0,0 10.0,10.50 20,0\"/>"
            '<svg viewBox="0,0,100.00,50.0"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn('points="0 0 10 10.5 20 0"', result)
        self.assertIn('viewBox="0 0 100 50"', result)

    def test_preserves_entities(self):
        """Do not double-escape XML entities."""
        markup = f"{SVG_OPEN}<text>a &amp; b &lt; c</text>{SVG_CLOSE}"
        result = optimize(markup)
        self.assertIn("a &amp; b &lt; c", result)
        self.assertNotIn("&amp;amp;", result)

    def test_does_not_treat_named_color_values_as_colors_everywhere(self):
        """Only color properties get named colors rewritten."""
        markup = (
            f"{SVG_OPEN}<style>.a{{font-family:black;fill:white}}</style>"
            '<rect class="a"/>'
            f"{SVG_CLOSE}"
        )
        result = optimize(markup)
        self.assertIn("font-family:black", result)
        self.assertIn("fill:#fff", result)

    def test_removes_xml_declaration(self):
        """Drop the XML declaration from the output."""
        markup = f'<?xml version="1.0" encoding="UTF-8"?>{SVG_OPEN}<rect/>{SVG_CLOSE}'
        self.assertFalse(optimize(markup).startswith("<?xml"))

    def test_rejects_non_svg_documents(self):
        """Reject XML documents whose root is not svg."""
        with self.assertRaises(ValueError):
            optimize("<html><body/></html>")

    def test_rejects_malformed_documents(self):
        """Reject unclosed tags."""
        with self.assertRaises(ValueError):
            optimize(f"{SVG_OPEN}<rect>")

    def test_output_never_ends_with_newline(self):
        """Ensure the optimized file does not end with a newline."""
        result = optimize(f"{SVG_OPEN}<rect/>{SVG_CLOSE}")
        self.assertFalse(result.endswith("\n"))

    def test_removes_trailing_newlines(self):
        """Ensure trailing newlines from the source are removed."""
        result = optimize(f"{SVG_OPEN}<rect/>{SVG_CLOSE}\n\n")
        self.assertFalse(result.endswith("\n"))


class TestSvgOptimizerHandler(unittest.TestCase):
    """Tests for file handling and CLI-facing behavior."""

    def setUp(self):
        self.logger = MockLogger()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.addCleanup(self.temp_dir.cleanup)

    def handler(self, **options):
        """Return a handler wired to the mock logger."""
        return optimize_svg.SvgOptimizerHandler(logger=self.logger, **options)

    def write_svg(self, name="icon.svg"):
        """Create a small SVG file and return its path."""
        path = self.root / name
        path.write_text(
            f'{SVG_OPEN}<!-- comment --><rect id="unused"/>{SVG_CLOSE}',
            encoding="utf-8",
        )
        return path

    def test_process_file_overwrites_in_place(self):
        """Optimize a file in place by default."""
        path = self.write_svg()
        handler = self.handler()
        handler.process_file(path)
        self.assertNotIn("comment", path.read_text(encoding="utf-8"))
        self.assertEqual(handler.files_processed, 1)
        self.assertEqual(handler.errors, 0)

    def test_process_file_writes_no_trailing_newline(self):
        """Write the optimized file without a trailing newline."""
        path = self.write_svg()
        self.handler().process_file(path)
        self.assertFalse(path.read_text(encoding="utf-8").endswith("\n"))

    def test_process_file_writes_to_output_file(self):
        """Write to an explicit output file."""
        path = self.write_svg()
        target = self.root / "out.svg"
        self.handler().process_file(path, output=str(target))
        self.assertTrue(target.exists())
        self.assertIn("<svg", target.read_text(encoding="utf-8"))

    def test_process_file_writes_to_output_directory(self):
        """Place the result in an output directory."""
        path = self.write_svg()
        target_dir = self.root / "dist"
        target_dir.mkdir()
        self.handler().process_file(path, output=str(target_dir))
        self.assertTrue((target_dir / "icon.svg").exists())

    def test_directory_output_preserves_relative_paths(self):
        """Mirror subdirectories when optimizing a tree."""
        source = self.root / "src"
        nested = source / "icons"
        nested.mkdir(parents=True)
        path = nested / "icon.svg"
        path.write_text(f"{SVG_OPEN}<rect/>{SVG_CLOSE}", encoding="utf-8")
        target = self.root / "dist"
        handler = self.handler()
        handler.output_directory = True
        handler.input_root = source
        handler.process_file(path, output=str(target))
        self.assertTrue((target / "icons" / "icon.svg").exists())

    def test_dry_run_does_not_write(self):
        """Leave files untouched during a dry run."""
        path = self.write_svg()
        original = path.read_text(encoding="utf-8")
        handler = self.handler()
        handler.process_file(path, dry_run=True)
        self.assertEqual(path.read_text(encoding="utf-8"), original)
        self.assertEqual(handler.files_processed, 1)

    def test_skips_non_svg_files(self):
        """Skip files that are not SVG images."""
        path = self.root / "notes.txt"
        path.write_text("hello", encoding="utf-8")
        handler = self.handler()
        handler.process_file(path)
        self.assertEqual(handler.files_skipped, 1)
        self.assertEqual(handler.files_processed, 0)

    def test_records_parse_errors(self):
        """Count malformed files as errors without raising."""
        path = self.root / "broken.svg"
        path.write_text("<svg><rect></svg>", encoding="utf-8")
        handler = self.handler()
        handler.process_file(path)
        self.assertEqual(handler.errors, 1)
        self.assertEqual(handler.files_processed, 0)
        self.assertEqual(self.logger.messages[-1][0], "danger")

    def test_records_write_errors(self):
        """Report unwritable destinations without raising."""
        path = self.write_svg()
        blocker = self.root / "blocker"
        blocker.write_text("not a directory", encoding="utf-8")
        handler = self.handler()
        handler.process_file(path, output=str(blocker / "icon.svg"))
        self.assertEqual(handler.errors, 1)
        self.assertEqual(handler.files_processed, 0)

    def test_reads_files_with_a_bom(self):
        """Accept UTF-8 files that start with a byte-order mark."""
        path = self.root / "bom.svg"
        path.write_text(f"{SVG_OPEN}<rect/>{SVG_CLOSE}", encoding="utf-8-sig")
        handler = self.handler()
        handler.process_file(path)
        self.assertTrue(path.read_text(encoding="utf-8").startswith("<svg"))

    def test_summary_reports_saved_bytes(self):
        """Report the total byte savings."""
        path = self.write_svg()
        handler = self.handler()
        handler.process_file(path)
        self.assertIn("Total:", handler.summary())

    def test_quiet_does_not_change_processing(self):
        """Process files normally when the logger is quiet."""
        path = self.write_svg()
        handler = self.handler()
        handler.logger.quiet = True
        handler.process_file(path)
        self.assertEqual(handler.files_processed, 1)


class TestCompletion(unittest.TestCase):
    """Tests for the generated bash completion script."""

    def test_completion_contains_new_options(self):
        """Expose optimizer options in the completion script."""
        kernel = optimize_svg.Kernel(author="TangoMan75", title="SVG", description="SVG")
        completion = kernel.generate_completion()
        self.assertIn("--precision", completion)
        self.assertIn("--keep-classes", completion)
        self.assertIn("--keep-defs", completion)


if __name__ == "__main__":
    unittest.main()
