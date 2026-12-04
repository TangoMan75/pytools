#!/usr/bin/env python3
"""Tests for conv-utf8 module."""

import codecs
import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("conv_utf8", ROOT / "conv-utf8.py")
conv_utf8 = importlib.util.module_from_spec(SPEC)
sys.modules["conv_utf8"] = conv_utf8
SPEC.loader.exec_module(conv_utf8)

FIXTURES = Path(__file__).parent / "fixtures"


class CapturingLogger(conv_utf8.NullLogger):
    """Null logger that records error messages."""

    def __init__(self):
        super().__init__()
        self.errors = []

    def danger(self, message):
        self.errors.append(message)


class TemporaryDirectoryTest(unittest.TestCase):
    """Base class that provides an isolated working directory."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp_dir)

    def write(self, name, data):
        path = self.temp_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class TestEncodingDetector(TemporaryDirectoryTest):
    """Tests for EncodingDetector."""

    def test_detects_cp1252(self):
        text = "Café crème — “quoted” €\nNaïve façade à l'œuvre.\n"
        encoding, decoded = conv_utf8.EncodingDetector.detect(text.encode("cp1252"))
        self.assertEqual(encoding, "cp1252")
        self.assertEqual(decoded, text)

    def test_detects_cp1252_fixture(self):
        data = (FIXTURES / "cp1252_sample.txt").read_bytes()
        encoding, decoded = conv_utf8.EncodingDetector.detect(data)
        self.assertEqual(encoding, "cp1252")
        self.assertEqual(decoded, "Café crème — “quoted” €\nNaïve façade à l'œuvre.\n")

    def test_detects_latin1_text(self):
        data = (FIXTURES / "latin1_sample.txt").read_bytes()
        encoding, decoded = conv_utf8.EncodingDetector.detect(data)
        self.assertIn(encoding, {"cp1252", "iso8859-1"})
        self.assertEqual(decoded, "Résumé élève.\n")

    def test_detects_utf8(self):
        data = (FIXTURES / "utf8_sample.txt").read_bytes()
        encoding, decoded = conv_utf8.EncodingDetector.detect(data)
        self.assertEqual(encoding, "utf-8")
        self.assertEqual(decoded, "Déjà UTF-8 → fine.\n")

    def test_detects_ascii(self):
        encoding, decoded = conv_utf8.EncodingDetector.detect(b"Plain ASCII\n")
        self.assertEqual(encoding, "ascii")
        self.assertEqual(decoded, "Plain ASCII\n")

    def test_detects_utf8_bom(self):
        data = (FIXTURES / "utf8_bom_sample.txt").read_bytes()
        encoding, decoded = conv_utf8.EncodingDetector.detect(data)
        self.assertEqual(encoding, "utf-8-sig")
        self.assertEqual(decoded, "BOM préfixé.\n")

    def test_detects_utf16_little_endian_bom(self):
        data = (FIXTURES / "utf16le_bom_sample.txt").read_bytes()
        encoding, decoded = conv_utf8.EncodingDetector.detect(data)
        self.assertEqual(encoding, "utf-16-le")
        self.assertEqual(decoded, "UTF-16 elle.\n")

    def test_detects_utf16_big_endian_bom(self):
        data = (FIXTURES / "utf16be_bom_sample.txt").read_bytes()
        encoding, decoded = conv_utf8.EncodingDetector.detect(data)
        self.assertEqual(encoding, "utf-16-be")
        self.assertEqual(decoded, "UTF-16 beh.\n")

    def test_detects_utf16_without_bom(self):
        data = (FIXTURES / "no_bom_utf16_sample.txt").read_bytes()
        encoding, decoded = conv_utf8.EncodingDetector.detect(data)
        self.assertEqual(encoding, "utf-16-le")
        self.assertEqual(decoded, "Sans BOM.\n")

    def test_detects_cyrillic_cp1251(self):
        text = "Привет, мир! Это тестовый текст на русском языке.\n"
        encoding, decoded = conv_utf8.EncodingDetector.detect(text.encode("cp1251"))
        self.assertEqual(encoding, "cp1251")
        self.assertEqual(decoded, text)

    def test_detects_greek_cp1253(self):
        text = "Γειά σου κόσμε. Αυτό είναι ένα ελληνικό κείμενο.\n"
        encoding, decoded = conv_utf8.EncodingDetector.detect(text.encode("cp1253"))
        self.assertEqual(encoding, "cp1253")
        self.assertEqual(decoded, text)

    def test_detects_polish_cp1250(self):
        text = "Zażółć gęślą jaźń. To jest polski tekst.\n"
        encoding, decoded = conv_utf8.EncodingDetector.detect(text.encode("cp1250"))
        self.assertEqual(encoding, "cp1250")
        self.assertEqual(decoded, text)

    def test_detects_hebrew_cp1255(self):
        text = "שלום עולם זה טקסט בעברית. היום יום יפה.\n"
        encoding, decoded = conv_utf8.EncodingDetector.detect(text.encode("cp1255"))
        self.assertEqual(encoding, "cp1255")
        self.assertEqual(decoded, text)

    def test_detects_arabic_cp1256(self):
        text = "مرحبا بالعالم هذا نص عربي. اليوم يوم جميل.\n"
        encoding, decoded = conv_utf8.EncodingDetector.detect(text.encode("cp1256"))
        self.assertEqual(encoding, "cp1256")
        self.assertEqual(decoded, text)

    def test_detects_shift_jis(self):
        text = "こんにちは世界。これは日本語のテキストです。\n"
        encoding, decoded = conv_utf8.EncodingDetector.detect(text.encode("shift_jis"))
        self.assertEqual(encoding, "shift_jis")
        self.assertEqual(decoded, text)

    def test_forced_encoding_wins(self):
        data = "Café\n".encode("cp1252")
        encoding, decoded = conv_utf8.EncodingDetector.detect(data, forced="cp1252")
        self.assertEqual(encoding, "cp1252")
        self.assertEqual(decoded, "Café\n")

    def test_ambiguous_encoding_is_rejected(self):
        data = "你好世界。这是一个中文文本。这是一个测试。\n".encode("gb18030")
        with self.assertRaises(ValueError):
            conv_utf8.EncodingDetector.detect(data)

    def test_undefined_cp1252_byte_is_rejected(self):
        with self.assertRaises(ValueError):
            conv_utf8.EncodingDetector.detect(b"Caf\x81\n")


class TestMojibakeRepair(unittest.TestCase):
    """Tests for MojibakeRepair."""

    def test_repairs_accented_letters(self):
        self.assertEqual(conv_utf8.MojibakeRepair.repair("CafÃ©"), "Café")

    def test_repairs_smart_quotes(self):
        self.assertEqual(
            conv_utf8.MojibakeRepair.repair("â€œquotedâ€\x9d"),
            "“quoted”",
        )

    def test_repairs_fixture(self):
        text = (FIXTURES / "mojibake_sample.txt").read_text(encoding="utf-8")
        self.assertEqual(conv_utf8.MojibakeRepair.repair(text), "Café “quoted”\n")

    def test_repairs_double_encoded_accents(self):
        self.assertEqual(conv_utf8.MojibakeRepair.repair("ÃƒÂ©"), "é")

    def test_leaves_clean_text_unchanged(self):
        text = "Café — déjà vu.\n"
        self.assertEqual(conv_utf8.MojibakeRepair.repair(text), text)

    def test_leaves_ascii_unchanged(self):
        self.assertEqual(conv_utf8.MojibakeRepair.repair("plain text"), "plain text")


class TestUtf8Converter(TemporaryDirectoryTest):
    """Tests for the Utf8Converter handler."""

    def converter(self):
        return conv_utf8.Utf8Converter()

    def test_converts_cp1252_in_place(self):
        source = self.write("sample.txt", "Café €\n".encode("cp1252"))
        converter = self.converter()
        converter.process_file(source)
        self.assertEqual(source.read_bytes(), "Café €\n".encode("utf-8"))
        self.assertEqual(converter.files_processed, 1)
        self.assertEqual(converter.errors, 0)

    def test_preserves_crlf_newlines(self):
        source = self.write("sample.txt", "Café\r\nnext\r\n".encode("cp1252"))
        self.converter().process_file(source)
        self.assertEqual(source.read_bytes(), "Café\r\nnext\r\n".encode("utf-8"))

    def test_converts_utf16_with_bom(self):
        source = self.write(
            "sample.txt",
            codecs.BOM_UTF16_LE + "Hello é\n".encode("utf-16-le"),
        )
        self.converter().process_file(source)
        self.assertEqual(source.read_bytes(), "Hello é\n".encode("utf-8"))

    def test_strips_utf8_bom_by_default(self):
        source = self.write("sample.txt", codecs.BOM_UTF8 + b"BOM\n")
        self.converter().process_file(source)
        self.assertEqual(source.read_bytes(), b"BOM\n")

    def test_adds_utf8_bom_when_requested(self):
        source = self.write("sample.txt", b"plain\n")
        converter = self.converter()
        converter.bom = True
        converter.process_file(source)
        self.assertEqual(source.read_bytes(), codecs.BOM_UTF8 + b"plain\n")

    def test_skips_already_utf8(self):
        source = self.write("sample.txt", "Déjà UTF-8.\n".encode("utf-8"))
        converter = self.converter()
        converter.process_file(source)
        self.assertEqual(converter.files_processed, 0)
        self.assertEqual(converter.files_skipped, 1)
        self.assertEqual(source.read_bytes(), "Déjà UTF-8.\n".encode("utf-8"))

    def test_skips_ascii(self):
        source = self.write("sample.txt", b"Plain ASCII\n")
        converter = self.converter()
        converter.process_file(source)
        self.assertEqual(converter.files_processed, 0)
        self.assertEqual(converter.files_skipped, 1)

    def test_skips_binary_file(self):
        source = self.temp_dir / "sample.bin"
        shutil.copy(FIXTURES / "binary_sample.bin", source)
        converter = self.converter()
        converter.process_file(source)
        self.assertEqual(converter.files_processed, 0)
        self.assertEqual(converter.files_skipped, 1)
        self.assertEqual(source.read_bytes(), (FIXTURES / "binary_sample.bin").read_bytes())

    def test_dry_run_does_not_modify_file(self):
        original = "Café €\n".encode("cp1252")
        source = self.write("sample.txt", original)
        converter = self.converter()
        converter.process_file(source, dry_run=True)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(converter.files_processed, 1)

    def test_writes_to_output_file(self):
        source = self.write("sample.txt", "Café €\n".encode("cp1252"))
        target = self.temp_dir / "converted.txt"
        self.converter().process_file(source, output=str(target))
        self.assertEqual(target.read_bytes(), "Café €\n".encode("utf-8"))
        self.assertEqual(source.read_bytes(), "Café €\n".encode("cp1252"))

    def test_mirrors_directory_output(self):
        source_dir = self.temp_dir / "src"
        nested = source_dir / "nested"
        nested.mkdir(parents=True)
        (nested / "sample.txt").write_bytes("Café €\n".encode("cp1252"))
        output_dir = self.temp_dir / "out"

        converter = self.converter()
        converter.input_path = source_dir
        converter.process_file(
            nested / "sample.txt",
            output=str(output_dir),
        )

        self.assertEqual(
            (output_dir / "nested" / "sample.txt").read_bytes(),
            "Café €\n".encode("utf-8"),
        )

    def test_creates_backup_before_conversion(self):
        original = "Café €\n".encode("cp1252")
        source = self.write("sample.txt", original)
        converter = self.converter()
        converter.backup = True
        converter.process_file(source)
        self.assertEqual((self.temp_dir / "sample.txt.bak").read_bytes(), original)
        self.assertEqual(source.read_bytes(), "Café €\n".encode("utf-8"))

    def test_repairs_mojibake_when_requested(self):
        source = self.write("sample.txt", "CafÃ© â€œquotedâ€\x9d\n".encode("utf-8"))
        converter = self.converter()
        converter.fix_mojibake = True
        converter.process_file(source)
        self.assertEqual(source.read_bytes(), "Café “quoted”\n".encode("utf-8"))

    def test_records_detection_errors(self):
        source = self.write(
            "sample.txt",
            "你好世界。这是一个中文文本。这是一个测试。\n".encode("gb18030"),
        )
        logger = CapturingLogger()
        converter = conv_utf8.Utf8Converter(logger=logger)
        converter.process_file(source)
        self.assertEqual(converter.errors, 1)
        self.assertEqual(converter.files_skipped, 1)
        self.assertIn("ambiguous encoding", logger.errors[0])


class TestCli(unittest.TestCase):
    """Integration tests that exercise the command-line interface."""

    def run_script(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, str(ROOT / "conv-utf8.py"), *args],
            capture_output=True,
            text=True,
            cwd=cwd,
            check=False,
        )

    def test_help_advertises_common_options(self):
        result = self.run_script("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("--verbose", result.stdout)
        self.assertIn("--quiet", result.stdout)
        self.assertIn("--from-encoding", result.stdout)
        self.assertIn("--fix-mojibake", result.stdout)

    def test_completion_script_lists_options(self):
        result = self.run_script("--completion")
        self.assertEqual(result.returncode, 0)
        self.assertIn("complete -f", result.stdout)
        self.assertIn("--fix-mojibake", result.stdout)

    def test_cli_converts_directory_recursively(self):
        temp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp_dir)
        nested = temp_dir / "nested"
        nested.mkdir()
        source = nested / "sample.txt"
        source.write_bytes("Café €\n".encode("cp1252"))

        result = self.run_script(str(temp_dir), "--recursive", "--quiet")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(source.read_bytes(), "Café €\n".encode("utf-8"))

    def test_missing_input_exits_one_even_when_quiet(self):
        result = self.run_script("/no/such/path", "--quiet")
        self.assertEqual(result.returncode, 1)
        self.assertNotEqual(result.stderr, "")

    def test_unknown_encoding_is_a_usage_error(self):
        temp_dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, temp_dir)
        source = temp_dir / "sample.txt"
        source.write_bytes(b"plain\n")

        result = self.run_script(str(source), "--from-encoding", "not-an-encoding")
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
