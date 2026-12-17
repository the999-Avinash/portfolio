import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from nexus.core import Store
from nexus.example_repair import example_repair
from nexus.generate_tests import generate


class GenerationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = "def subtract(a,b): return a-b\ndef add(a,b): return a-b\n"
        store = Store(self.root / "demo.db")
        snap = store.index("demo", [{"path": "calc.py", "content": self.source}])
        cases = [{"args": [a, b], "expected": a+b} for a,b in [(2,3),(4,1),(-1,1)]]
        self.pending = example_repair(store, snap["snapshot_id"], "calc.py", "add", cases)
        store.decide(self.pending["run_id"], True)
        self.report = store.get(self.pending["run_id"])

    def test_real_export_before_and_after(self):
        tests = self.root / "tests"
        tests.mkdir()
        script = tests / "test_calc.py"
        script.write_text(generate(self.report))
        for source, code in [(self.source, 1), (self.report["changes"][0]["candidate"], 0)]:
            (self.root / "calc.py").write_text(source)
            result = subprocess.run([sys.executable, "-B", str(script)],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, code, result.stderr)
            self.assertIn(b"FAIL: " if code else b"OK", result.stderr)

    def test_requires_approval(self):
        with self.assertRaises(ValueError):
            generate(self.pending)

    def test_invalid_metadata(self):
        for query in ["wrong", self.report["query"] + "()"]:
            with self.assertRaises(ValueError):
                generate(dict(self.report, query=query))
        self.report["changes"][0]["candidate"] += "pass"
        with self.assertRaises(ValueError):
            generate(self.report)

    def test_invalid_cases(self):
        for value in [True, "1", None, 1000001]:
            self.report["example_checks"][0]["args"][0] = value
            with self.assertRaises(ValueError):
                generate(self.report)
