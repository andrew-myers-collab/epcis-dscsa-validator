import json
import os
import tempfile
import unittest

from epcisval.parse import norm, parse_text
from tests.util import SAMPLES, run

XML_HEAD = '<epcis:EPCISDocument xmlns:epcis="urn:epcglobal:epcis:xsd:1" schemaVersion="1.2"><EPCISBody><EventList>'
XML_TAIL = "</EventList></EPCISBody></epcis:EPCISDocument>"

SAME_JSON = {"type": "EPCISDocument", "epcisBody": {"eventList": [{
    "type": "ObjectEvent", "eventTime": "2026-03-02T09:00:00-05:00", "eventTimeZoneOffset": "-05:00",
    "action": "ADD", "bizStep": "commissioning", "disposition": "active",
    "epcList": ["urn:epc:id:sgtin:9520000.012345.DEMO0001"],
    "quantityList": [{"epcClass": "urn:epc:class:lgtin:9520000.012345.DEMOLOT1", "quantity": 5}],
    "readPoint": {"id": "urn:epc:id:sgln:9520000.00001.0"}, "bizLocation": {"id": "urn:epc:id:sgln:9520000.00001.0"},
    "bizTransactionList": [{"type": "po", "bizTransaction": "urn:epcglobal:cbv:bt:DEMO:PO-1"}],
    "sourceList": [{"type": "owning_party", "source": "urn:epc:id:pgln:9520000.00001"}],
    "ilmd": {"cbvmda:lotNumber": "DEMOLOT1", "cbvmda:itemExpirationDate": "2028-03-31"}}]}}

SAME_XML = XML_HEAD + """<ObjectEvent xmlns:cbvmda="urn:epcglobal:cbv:mda">
 <eventTime>2026-03-02T09:00:00-05:00</eventTime><eventTimeZoneOffset>-05:00</eventTimeZoneOffset>
 <epcList><epc>urn:epc:id:sgtin:9520000.012345.DEMO0001</epc></epcList><action>ADD</action>
 <bizStep>urn:epcglobal:cbv:bizstep:commissioning</bizStep><disposition>urn:epcglobal:cbv:disp:active</disposition>
 <readPoint><id>urn:epc:id:sgln:9520000.00001.0</id></readPoint>
 <bizLocation><id>urn:epc:id:sgln:9520000.00001.0</id></bizLocation>
 <bizTransactionList><bizTransaction type="urn:epcglobal:cbv:btt:po">urn:epcglobal:cbv:bt:DEMO:PO-1</bizTransaction></bizTransactionList>
 <extension>
  <quantityList><quantityElement><epcClass>urn:epc:class:lgtin:9520000.012345.DEMOLOT1</epcClass><quantity>5</quantity></quantityElement></quantityList>
  <sourceList><source type="urn:epcglobal:cbv:sdt:owning_party">urn:epc:id:pgln:9520000.00001</source></sourceList>
  <ilmd><cbvmda:lotNumber>DEMOLOT1</cbvmda:lotNumber><cbvmda:itemExpirationDate>2028-03-31</cbvmda:itemExpirationDate></ilmd>
 </extension></ObjectEvent>""" + XML_TAIL


class ParseTests(unittest.TestCase):
    def test_json_20(self):
        evs, probs = parse_text((SAMPLES / "good-2.0.json").read_text(encoding="utf-8"), "g.json")
        self.assertEqual((len(evs), probs), (16, []))
        e = evs[0]
        self.assertEqual((e.type, e.action, e.biz_step, e.index), ("ObjectEvent", "ADD", "commissioning", 1))
        self.assertEqual(e.ilmd["lotNumber"], "DEMOLOT1")
        self.assertEqual(e.event_time.isoformat(), "2026-03-02T14:01:00+00:00")

    def test_xml_12_extension(self):
        evs, probs = parse_text((SAMPLES / "good-receive-1.2.xml").read_text(encoding="utf-8"), "r.xml")
        self.assertEqual((len(evs), probs), (3, []))
        self.assertEqual(evs[0].sources, [("owning_party", "urn:epc:id:pgln:9520000.00001")])
        self.assertEqual(evs[0].event_id, "urn:uuid:00000000-0000-4000-8000-000000000017")
        self.assertEqual(evs[1].parent, "urn:epc:id:sscc:9520000.0000000100")

    def test_namespaces_by_local_name(self):
        xml = ('<x:EPCISDocument xmlns:x="urn:other:ns" xmlns:y="urn:another"><y:EPCISBody><y:EventList>'
               '<y:ObjectEvent><y:action>OBSERVE</y:action></y:ObjectEvent></y:EventList></y:EPCISBody></x:EPCISDocument>')
        evs, probs = parse_text(xml, "n.xml")
        self.assertEqual((evs[0].type, evs[0].action, probs), ("ObjectEvent", "OBSERVE", []))

    def test_vocabulary_forms(self):
        for v in ("urn:epcglobal:cbv:bizstep:shipping", "https://ref.gs1.org/cbv/BizStep-shipping", "shipping"):
            self.assertEqual(norm(v, "bizstep"), "shipping")
        self.assertEqual(norm("https://ref.gs1.org/cbv/Disp-in_transit", "disp"), "in_transit")
        self.assertEqual(norm("urn:epcglobal:cbv:btt:po", "btt"), "po")
        self.assertEqual(norm("https://ref.gs1.org/cbv/SDT-owning_party", "sdt"), "owning_party")

    def test_json_and_xml_give_same_event(self):
        a = parse_text(json.dumps(SAME_JSON), "same")[0][0]
        b = parse_text(SAME_XML, "same")[0][0]
        self.assertEqual(a, b)

    def test_transformation_event_in_extension(self):
        xml = XML_HEAD + ("<extension><TransformationEvent><eventTime>2026-03-02T09:00:00Z</eventTime>"
                          "<inputEPCList><epc>urn:epc:id:sgtin:9520000.012345.DEMO0001</epc></inputEPCList>"
                          "<outputEPCList><epc>urn:epc:id:sgtin:9520000.012345.DEMO0002</epc></outputEPCList>"
                          "</TransformationEvent></extension>") + XML_TAIL
        e = parse_text(xml, "t.xml")[0][0]
        self.assertEqual((e.type, len(e.epcs), len(e.outputs)), ("TransformationEvent", 1, 1))

    def test_bad_json_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "broken.json")
            with open(path, "w") as f:
                f.write('{"type": "EPCISDocument", ')
            self.assertEqual(run("check", path)[0], 2)

    def test_bad_xml_exit_2(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "broken.xml")
            with open(path, "w") as f:
                f.write("<EPCISDocument><EPCISBody>")
            self.assertEqual(run("check", path)[0], 2)


if __name__ == "__main__":
    unittest.main()
