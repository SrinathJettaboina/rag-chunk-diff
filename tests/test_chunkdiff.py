import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from chunkdiff import compare, merged, measure

ROOT = Path(__file__).resolve().parents[1]
FILES = [json.loads((ROOT/"examples"/f"{name}.json").read_text()) for name in
         ("sources", "gold", "baseline", "candidate")]


class Tests(unittest.TestCase):
    def test_overlap_counted_once(self):
        self.assertEqual(merged([(0, 3), (2, 6), (6, 7)]), [(0, 7)])
        r = measure([("a", 0, 10)], [("a", 0, 7), ("a", 4, 8)], 2)
        self.assertEqual(r["coverage"], .8)
        self.assertEqual(r["retrieved_chars"], 11)
        self.assertEqual(r["unique_retrieved_chars"], 8)

    def test_rank_cutoff(self):
        self.assertEqual(measure([("a", 0, 10)], [("b", 0, 10), ("a", 0, 10)], 1)["coverage"], 0)

    def test_split_still_covers(self):
        r = compare(*FILES, 2, 0)
        self.assertEqual(r["queries"][0]["candidate"]["coverage"], 1)
        self.assertTrue(r["queries"][1]["regression"])
        self.assertFalse(r["passed"])
        self.assertTrue(r["queries"][1]["lost_evidence"])

    def test_threshold(self):
        self.assertTrue(compare(*FILES, 2, 1)["passed"])

    def test_wrong_source_hash(self):
        data = copy.deepcopy(FILES)
        data[3]["cache"][0]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "source revision mismatch"):
            compare(*data, 2, 0)

    def test_missing_query(self):
        data = copy.deepcopy(FILES)
        data[3].pop("queue")
        with self.assertRaisesRegex(ValueError, "query ID sets differ"):
            compare(*data, 2, 0)

    def test_out_of_bounds(self):
        data = copy.deepcopy(FILES)
        data[3]["cache"][0]["end"] = 1000
        with self.assertRaisesRegex(ValueError, "invalid half-open span"):
            compare(*data, 2, 0)

    def test_cli_writes_failure_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"report.json"
            cmd = [sys.executable, str(ROOT/"chunkdiff.py")]
            for name in ("sources", "gold", "baseline", "candidate"):
                cmd += ["--"+name, str(ROOT/"examples"/f"{name}.json")]
            result = subprocess.run(cmd+["-k", "2", "--out", str(out)], capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertFalse(json.loads(out.read_text())["passed"])


if __name__ == "__main__":
    unittest.main()
