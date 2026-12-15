import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import loc_counter as lc  # noqa: E402


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if mode == "wb":
        with open(path, "wb") as fh:
            fh.write(text)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)


class CountLinesTests(unittest.TestCase):
    def count(self, text, lang_name):
        return lc.count_lines(text.splitlines(), lc.LANGUAGES[lang_name])

    def test_python_basic(self):
        src = "# comment\n\nx = 1  # trailing\n\n\ndef f():\n    return x\n"
        c = self.count(src, "Python")
        self.assertEqual((c.code, c.comment, c.blank), (3, 1, 3))

    def test_python_docstring_block(self):
        src = 'def f():\n    """Docstring\n    multi-line\n    """\n    return 1\n'
        c = self.count(src, "Python")
        self.assertEqual((c.code, c.comment, c.blank), (2, 3, 0))

    def test_single_line_docstring(self):
        c = self.count('"""one line"""\nx = 1\n', "Python")
        self.assertEqual((c.code, c.comment), (1, 1))

    def test_c_style_block_comments(self):
        src = "/* header\n * more\n */\nint a = 1; /* inline */\nint b; // tail\n/* a */ int c;\n"
        c = self.count(src, "C")
        self.assertEqual((c.code, c.comment, c.blank), (3, 3, 0))

    def test_code_after_block_close(self):
        c = self.count("/* start\nend */ int x;\n", "C")
        self.assertEqual((c.code, c.comment), (1, 1))

    def test_html_comments(self):
        c = self.count("<!-- hi -->\n<p>x</p>\n<!--\nmulti\n-->\n", "HTML")
        self.assertEqual((c.code, c.comment), (1, 4))

    def test_language_without_comments(self):
        c = self.count('{\n  "a": 1\n}\n\n', "JSON")
        self.assertEqual((c.code, c.comment, c.blank), (3, 0, 1))

    def test_totals(self):
        c = self.count("a = 1\n\n# x\n", "Python")
        self.assertEqual(c.total, 3)
        self.assertEqual(c.files, 1)


class DetectLanguageTests(unittest.TestCase):
    def test_by_extension(self):
        self.assertEqual(lc.detect_language("x/main.PY").name, "Python")
        self.assertEqual(lc.detect_language("a.tsx").name, "TypeScript")

    def test_by_filename(self):
        self.assertEqual(lc.detect_language("proj/Dockerfile").name, "Dockerfile")
        self.assertEqual(lc.detect_language("Makefile").name, "Makefile")

    def test_unknown(self):
        self.assertIsNone(lc.detect_language("photo.jpg"))
        self.assertIsNone(lc.detect_language("noext"))


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(os.path.join(self.root, "app.py"), "import os\n\n# c\nprint(os)\n")
        write(os.path.join(self.root, "src", "util.js"), "// c\nconst a = 1;\n")
        write(os.path.join(self.root, "node_modules", "lib.js"), "var x;\n" * 50)
        write(os.path.join(self.root, ".git", "hook.py"), "x = 1\n")
        write(os.path.join(self.root, "notes.txt"), "not code\n")
        write(os.path.join(self.root, "bin.py"), b"\x00\x01binary", mode="wb")

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_excludes_and_binary(self):
        report = lc.analyze([self.root])
        self.assertEqual(set(report.languages), {"Python", "JavaScript"})
        py = report.languages["Python"]
        self.assertEqual((py.files, py.code, py.comment, py.blank), (1, 2, 1, 1))
        self.assertEqual(report.languages["JavaScript"].files, 1)
        self.assertEqual(len(report.skipped), 1)
        self.assertEqual(report.skipped[0][1], "binario")

    def test_no_default_excludes(self):
        report = lc.analyze([self.root], excluded_dirs=())
        self.assertEqual(report.languages["JavaScript"].files, 2)
        self.assertEqual(report.languages["Python"].files, 2)

    def test_exclude_pattern_and_only(self):
        report = lc.analyze([self.root], exclude_patterns=["src"])
        self.assertNotIn("JavaScript", report.languages)
        report = lc.analyze([self.root], only=["javascript"])
        self.assertEqual(set(report.languages), {"JavaScript"})

    def test_single_file_path(self):
        report = lc.analyze([os.path.join(self.root, "app.py")])
        self.assertEqual(report.totals().files, 1)

    def test_formats(self):
        report = lc.analyze([self.root])
        table = lc.format_table(report)
        self.assertIn("TOTAL", table)
        self.assertIn("Python", table)
        data = json.loads(lc.format_json(report))
        self.assertEqual(data["total"]["files"], 2)
        csv_out = lc.format_csv(report).splitlines()
        self.assertEqual(csv_out[0], "language,files,code,comment,blank,total")
        self.assertTrue(csv_out[-1].startswith("TOTAL,2,"))

    def test_sort_by_name(self):
        report = lc.analyze([self.root])
        names = [n for n, _ in lc.sorted_languages(report, "name")]
        self.assertEqual(names, ["JavaScript", "Python"])


class CliTests(unittest.TestCase):
    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = lc.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_json_output_and_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "proj", "a.go"), "package main\n// c\n")
            code, out, _ = self.run_cli(os.path.join(tmp, "proj"), "-f", "json")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["languages"]["Go"]["code"], 1)

            dest = os.path.join(tmp, "out.csv")
            code, out, _ = self.run_cli(os.path.join(tmp, "proj"), "-f", "csv", "-o", dest)
            self.assertEqual(code, 0)
            with open(dest, encoding="utf-8") as fh:
                self.assertIn("Go,1,1,1,0,2", fh.read())

    def test_missing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.run_cli(os.path.join(tmp, "nope"))
        self.assertEqual(code, 2)
        self.assertIn("no existe", err)

    def test_unknown_language(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _, err = self.run_cli(tmp, "--lang", "Klingon")
        self.assertEqual(code, 2)
        self.assertIn("no soportado", err)

    def test_no_code_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(os.path.join(tmp, "readme.txt"), "hola\n")
            code, _, _ = self.run_cli(tmp)
        self.assertEqual(code, 1)

    def test_list_languages(self):
        code, out, _ = self.run_cli("--list-languages")
        self.assertEqual(code, 0)
        self.assertIn("Python: .py", out)


if __name__ == "__main__":
    unittest.main()
