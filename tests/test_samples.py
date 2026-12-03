import unittest

from epcisval import rules
from epcisval.parse import load
from tests.util import NOW, SAMPLES

# Expected findings in samples/bad.json with --profile dscsa: (event index, rule, severity).
PLANTED = [
    (4, "AGG001", "ERROR"), (5, "AGG002", "ERROR"), (6, "AGG003", "ERROR"), (7, "ORD002", "ERROR"),
    (8, "ORD001", "ERROR"), (9, "DSC001", "ERROR"), (11, "ORD003", "ERROR"), (12, "AGG006", "WARN"),
    (13, "ORD004", "ERROR"), (14, "SCH002", "ERROR"), (15, "SCH003", "ERROR"), (16, "SCH004", "ERROR"),
    (17, "ID001", "ERROR"), (18, "ID002", "ERROR"), (19, "ID003", "ERROR"), (20, "ID004", "ERROR"),
    (21, "DSC002", "ERROR"), (22, "DSC003", "ERROR"),
]


class SampleTests(unittest.TestCase):
    def test_samples_give_exact_findings(self):
        good = rules.check(*load([SAMPLES / "good-2.0.json", SAMPLES / "good-receive-1.2.xml"]), "dscsa", NOW)
        self.assertEqual(good, [])
        bad = rules.check(*load([SAMPLES / "bad.json"]), "dscsa", NOW)
        self.assertEqual([(f.index, f.rule, f.severity) for f in bad], PLANTED)


if __name__ == "__main__":
    unittest.main()
