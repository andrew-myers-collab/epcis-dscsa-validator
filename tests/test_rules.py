"""Each rule fires on a small case and is silent on the good sample."""
import unittest

from epcisval import rules
from tests.util import LOC2, NOW, agg, com, ev, fired, good_events, item, sscc

GOOD = None


def setUpModule():
    global GOOD
    GOOD = {f.rule for f in rules.check(good_events(), (), "dscsa", NOW)}


class RuleTests(unittest.TestCase):
    def fires(self, rule, events, **kw):
        self.assertIn(rule, fired(events, **kw))
        self.assertNotIn(rule, GOOD)

    def test_sch001(self):
        self.fires("SCH001", [com(1, 1), ev(2, type="FooEvent")])

    def test_sch002(self):
        self.fires("SCH002", [com(1, 1), ev(2, eventTime=None)])

    def test_sch003(self):
        self.fires("SCH003", [com(1, 1), ev(2, eventTimeZoneOffset="0500")])

    def test_sch004(self):
        self.fires("SCH004", [com(1, 1), ev(2, action="ADDED")])

    def test_sch005(self):
        self.fires("SCH005", [com(1, 1), ev(2, bizStep="urn:epcglobal:cbv:bizstep:flying")])

    def test_sch006(self):
        self.fires("SCH006", [com(1, 1), ev(2, eventTimeZoneOffset="+01:00")])

    def test_id001(self):
        self.fires("ID001", [com(1, 1), ev(2, epcList=["urn:epc:id:sscc:9520000.000000001"])])

    def test_id002(self):
        self.fires("ID002", [com(1, 1), ev(2, epcList=["https://id.gs1.org/01/09520000123450/21/DEMO0001"])])

    def test_id003(self):
        self.fires("ID003", [com(1, 1), ev(2, epcList=["urn:epc:id:sgtin:9520000.012345." + "D" * 21])])

    def test_id004(self):
        self.fires("ID004", [com(1, 1), ev(2, epcList=[item(1), "https://id.gs1.org/01/09520000123451/21/DEMO0001"])])

    def test_ord001(self):
        self.fires("ORD001", [ev(1)])

    def test_ord002(self):
        self.fires("ORD002", [com(1, 1), com(2, 1)])

    def test_ord003(self):
        self.fires("ORD003", [com(1, 1), ev(2, bizStep="decommissioning"), ev(3)])

    def test_ord004(self):
        self.fires("ORD004", [com(1, 1), ev(2, recordTime="2026-03-02T09:00:00-05:00")])

    def test_ord005(self):
        self.fires("ORD005", [com(1, 1), ev(2, eventTime="2027-01-01T00:00:00-05:00")])

    def test_ord006(self):
        self.fires("ORD006", [com(1, 1), ev(2, bizStep="receiving", disposition="in_progress")])

    def test_agg001(self):
        self.fires("AGG001", [com(1, 1), agg(2, "ADD", sscc(1), [item(1)]), agg(3, "ADD", sscc(2), [item(1)])])

    def test_agg002(self):
        self.fires("AGG002", [com(1, 1), agg(2, "ADD", sscc(1), [item(1)]), agg(3, "DELETE", sscc(2), [item(1)])])

    def test_agg003(self):
        self.fires("AGG003", [agg(1, "ADD", sscc(1), [sscc(1)])])
        # A loop: case 1 in pallet 2, then pallet 2 into case 1.
        self.fires("AGG003", [agg(1, "ADD", sscc(2), [sscc(1)]), agg(2, "ADD", sscc(1), [sscc(2)])])

    def test_agg004(self):
        self.fires("AGG004", [com(1, 1), agg(2, "ADD", sscc(1), [item(1)]), ev(3, bizLocation={"id": LOC2})])

    def test_agg005(self):
        self.fires("AGG005", [agg(1, "ADD", sscc(1), [item(1)])])

    def test_agg006(self):
        self.fires("AGG006", [com(1, 1), agg(2, "ADD", sscc(1), [item(1)]),
                              ev(3, bizStep="destroying", epcList=[sscc(1)])])

    def test_dsc001(self):
        self.fires("DSC001", [com(1, 1, ilmd={"cbvmda:lotNumber": "DEMOLOT1"})])
        self.assertNotIn("DSC001", fired([com(1, 1, ilmd={})], profile="basic"))

    def test_dsc002(self):
        self.fires("DSC002", [com(1, 1), ev(2, bizStep="shipping", disposition="in_transit")])

    def test_dsc003(self):
        self.fires("DSC003", [com(1, 1), ev(2, bizStep="shipping", disposition="in_transit",
                                             bizTransactionList=[{"type": "po", "bizTransaction": "urn:x:1"}])])

    def test_dsc004(self):
        self.fires("DSC004", [com(1, 1), ev(2, bizStep="shipping", disposition="active")])

    def test_dsc005(self):
        old = {"cbvmda:lotNumber": "DEMOLOT1", "cbvmda:itemExpirationDate": "2026-01-31"}
        self.fires("DSC005", [com(1, 1, ilmd=old), ev(2, bizStep="shipping", disposition="in_transit")])


if __name__ == "__main__":
    unittest.main()
