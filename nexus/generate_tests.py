"""Generate unittest source from approved example repairs without loading project code."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from nexus.core import clean_path
from nexus.example_repair import checked_int


def generate(report):
    if (not isinstance(report, dict) or report.get("state") != "approved"
            or report.get("kind") != "fix_proposal"
            or report.get("mode") != "local_example_repair"):
        raise ValueError("Export an approved arithmetic example repair")
    changes = report.get("changes")
    rows = report.get("example_checks")
    if (not isinstance(changes, list) or len(changes) != 1
            or not isinstance(changes[0], dict)
            or not isinstance(rows, list) or not 3 <= len(rows) <= 8):
        raise ValueError("Expected one file and 3 to 8 examples")
    change = changes[0]
    path = change.get("path")
    candidate = change.get("candidate")
    if (not isinstance(path, str) or not clean_path(path).endswith(".py")
            or not re.fullmatch(r"[A-Za-z0-9_./-]+", path)
            or not isinstance(candidate, str)
            or hashlib.sha256(candidate.encode()).hexdigest() != change.get("candidate_sha256")):
        raise ValueError("Invalid Python file or candidate checksum")
    # v0.8.1 exports record the function in a fixed-format query.
    query = report.get("query")
    prefix = "Repair arithmetic examples in " + path + " "
    if not isinstance(query, str) or not query.startswith(prefix):
        raise ValueError("Unexpected repair query")
    name = query[len(prefix):]
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,79}", name):
        raise ValueError("Invalid function name")
    cases = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("args"), list):
            raise ValueError("Invalid example")
        args = tuple(checked_int(v) for v in row["args"])
        expected = checked_int(row.get("expected"))
        if (not 1 <= len(args) <= 4 or args in cases
                or (cases and len(args) != len(next(iter(cases))))
                or checked_int(row.get("candidate_result")) != expected):
            raise ValueError("Inconsistent examples")
        cases[args] = expected
    # Only validated literals enter the template. No source or diff is copied.
    return f'''"""Review before running. This test loads a trusted, standalone Python file."""
import importlib.util
import unittest
from pathlib import Path


class NexusRegression(unittest.TestCase):
    def test_examples(self):
        root = Path(__file__).resolve().parents[1]
        target = (root / {path!r}).resolve(strict=True)
        if not target.is_relative_to(root):
            raise ValueError("Source outside repository")
        spec = importlib.util.spec_from_file_location("_nexus_target", target)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        function = getattr(module, {name!r})
        for args, expected in {list(cases.items())!r}:
            with self.subTest(args=args):
                self.assertEqual(function(*args), expected)


if __name__ == "__main__":
    unittest.main()
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.report.stat().st_size > 4_000_000 or args.output.suffix != ".py":
            raise ValueError("Use a report up to 4 MB and a new .py output")
        source = generate(json.loads(args.report.read_text(encoding="utf-8")))
        with args.output.open("x", encoding="utf-8") as out:
            out.write(source)
    except (ValueError, OSError, RecursionError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
