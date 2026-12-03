import unittest

from epcisval.ids import IdError, canonical, check_digit


class IdTests(unittest.TestCase):
    def rule(self, uri):
        with self.assertRaises(IdError) as cm:
            canonical(uri)
        return cm.exception.rule

    def test_check_digit(self):
        # Worked by hand: 0952000012345 -> weighted sum 59 -> check digit 1.
        self.assertEqual(check_digit("0952000012345"), "1")
        self.assertEqual(check_digit("09520000000000001"), "1")

    def test_sgtin_good(self):
        self.assertEqual(canonical("urn:epc:id:sgtin:9520000.012345.DEMO0001"), "sgtin:09520000123451:DEMO0001")

    def test_sgtin_bad_digit_count(self):
        self.assertEqual(self.rule("urn:epc:id:sgtin:9520000.01234.DEMO0001"), "ID001")
        self.assertEqual(self.rule("urn:epc:id:sgtin:95200.0123456.DEMO0001"), "ID001")  # cp < 6

    def test_sscc_good_and_bad(self):
        self.assertEqual(canonical("urn:epc:id:sscc:9520000.0000000001"), "sscc:095200000000000011")
        self.assertEqual(self.rule("urn:epc:id:sscc:9520000.000000001"), "ID001")

    def test_sgln_pgln_lgtin(self):
        self.assertEqual(canonical("urn:epc:id:sgln:9520000.00001.0"), "sgln:9520000000011:0")
        self.assertEqual(canonical("urn:epc:id:pgln:9520000.00001"), "pgln:9520000000011")
        self.assertEqual(canonical("urn:epc:class:lgtin:9520000.012345.DEMOLOT1"), "lgtin:09520000123451:DEMOLOT1")
        self.assertEqual(self.rule("urn:epc:id:pgln:9520000.0001"), "ID001")
        self.assertEqual(self.rule("urn:epc:id:giai:9520000.1"), "ID001")

    def test_digital_link_forms(self):
        self.assertEqual(canonical("https://id.gs1.org/00/095200000000000011"), "sscc:095200000000000011")
        self.assertEqual(canonical("https://id.gs1.org/414/9520000000011"), "sgln:9520000000011:0")
        self.assertEqual(canonical("https://id.gs1.org/01/09520000123451/10/DEMOLOT1"), "lgtin:09520000123451:DEMOLOT1")
        self.assertEqual(self.rule("https://id.gs1.org/01/0952000012345/21/X"), "ID001")

    def test_digital_link_check_digit(self):
        with self.assertRaises(IdError) as cm:
            canonical("https://id.gs1.org/01/09520000123452/21/DEMO0001")
        self.assertEqual(cm.exception.rule, "ID002")
        self.assertIn("expected 1", str(cm.exception))

    def test_percent_decoding(self):
        self.assertEqual(canonical("urn:epc:id:sgtin:9520000.012345.DEMO%2F1"), "sgtin:09520000123451:DEMO/1")
        self.assertEqual(canonical("https://id.gs1.org/01/09520000123451/21/DEMO%2F1"), "sgtin:09520000123451:DEMO/1")

    def test_serial_set82_and_length(self):
        self.assertEqual(self.rule("urn:epc:id:sgtin:9520000.012345.DEMO~1"), "ID003")
        self.assertEqual(self.rule("urn:epc:id:sgtin:9520000.012345." + "D" * 21), "ID003")
        self.assertEqual(self.rule("https://id.gs1.org/01/09520000123451/10/" + "L" * 21), "ID003")

    def test_both_forms_same_key(self):
        self.assertEqual(canonical("urn:epc:id:sgtin:9520000.012345.DEMO0001"),
                         canonical("https://id.gs1.org/01/09520000123451/21/DEMO0001"))
        self.assertEqual(canonical("urn:epc:id:sscc:9520000.0000000001"),
                         canonical("https://id.gs1.org/00/095200000000000011"))


if __name__ == "__main__":
    unittest.main()
