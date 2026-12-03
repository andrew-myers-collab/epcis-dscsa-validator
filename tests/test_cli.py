import json
import os
import tempfile
import unittest

from epcisval import samples
from tests.util import SAMPLES, ev, run

NOW = "2026-06-01T00:00:00Z"
GOOD = [str(SAMPLES / "good-2.0.json"), str(SAMPLES / "good-receive-1.2.xml")]


class CliTests(unittest.TestCase):
    def test_exit_0_on_good(self):
        code, out = run("check", *GOOD, "--profile", "dscsa", "--now", NOW)
        self.assertEqual(code, 0)
        self.assertIn("19 events, 0 ERROR, 0 WARN (profile dscsa)", out)

    def test_exit_1_on_bad_json_output(self):
        code, out = run("check", str(SAMPLES / "bad.json"), "--format", "json", "--now", NOW)
        self.assertEqual(code, 1)
        data = json.loads(out)
        self.assertEqual(data["events"], 22)
        self.assertEqual(set(data["findings"][0]), {"file", "index", "event_id", "rule", "severity", "message"})

    def test_exit_2(self):
        self.assertEqual(run("check", "no-such-file.json")[0], 2)
        self.assertEqual(run("check")[0], 2)
        self.assertEqual(run("check", GOOD[0], "--now", "yesterday")[0], 2)

    def test_partial_turns_ord001_into_warn(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "part.json")
            with open(path, "w") as f:
                json.dump(samples.document([ev(1)]), f)
            code, out = run("check", path, "--now", NOW)
            self.assertEqual(code, 1)
            self.assertIn("ORD001 ERROR", out)
            code, out = run("check", path, "--now", NOW, "--partial")
            self.assertEqual(code, 0)
            self.assertIn("ORD001 WARN", out)


if __name__ == "__main__":
    unittest.main()
