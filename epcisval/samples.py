"""Build the synthetic sample files. All identifiers use GS1 prefix 952 (for examples only)."""
import json

from .ids import check_digit

LOC1 = "urn:epc:id:sgln:9520000.00001.0"
LOC2 = "urn:epc:id:sgln:9520000.00002.0"
OWNER1 = "urn:epc:id:pgln:9520000.00001"
OWNER2 = "urn:epc:id:pgln:9520000.00002"
PO = "urn:epcglobal:cbv:bt:DEMO:PO-1001"
ASN = "urn:epcglobal:cbv:bt:DEMO:ASN-1001"
CONTEXT = ["https://ref.gs1.org/standards/epcis/epcis-context.jsonld"]


def item(n):
    return f"urn:epc:id:sgtin:9520000.012345.DEMO{n:04d}"


def sscc(n):
    return f"urn:epc:id:sscc:9520000.{n:010d}"


def event(typ, time, offset="-05:00", **fields):
    ev = {"type": typ, "eventTime": time, "eventTimeZoneOffset": offset}
    ev.update(fields)
    return ev


def document(events):
    return {"@context": CONTEXT, "type": "EPCISDocument", "schemaVersion": "2.0",
            "creationDate": "2026-03-02T10:00:00Z", "epcisBody": {"eventList": events}}


def ship_fields(sources=True, docs=True):
    f = {"bizStep": "https://ref.gs1.org/cbv/BizStep-shipping", "disposition": "in_transit",
         "bizLocation": {"id": LOC1}}
    if docs:
        f["bizTransactionList"] = [{"type": "po", "bizTransaction": PO},
                                   {"type": "desadv", "bizTransaction": ASN}]
    if sources:
        f["sourceList"] = [{"type": "owning_party", "source": OWNER1}, {"type": "location", "source": LOC1}]
    f["destinationList"] = [{"type": "owning_party", "destination": OWNER2},
                            {"type": "location", "destination": LOC2}]
    return f


def good_json():
    evs = []
    for n in range(1, 13):
        evs.append(event(
            "ObjectEvent", f"2026-03-02T09:{n:02d}:00-05:00", action="ADD", bizStep="commissioning",
            disposition="active", epcList=[item(n)], eventID=f"urn:uuid:00000000-0000-4000-8000-{n:012d}",
            readPoint={"id": LOC1}, bizLocation={"id": LOC1},
            ilmd={"cbvmda:lotNumber": "DEMOLOT1" if n <= 6 else "DEMOLOT2",
                  "cbvmda:itemExpirationDate": "2028-03-31"}))
    for case, first, minute in ((1, 1, 20), (2, 7, 21)):
        evs.append(event("AggregationEvent", f"2026-03-02T09:{minute}:00-05:00", action="ADD",
                         bizStep="packing", disposition="container_closed", parentID=sscc(case),
                         childEPCs=[item(n) for n in range(first, first + 6)], bizLocation={"id": LOC1}))
    evs.append(event("AggregationEvent", "2026-03-02T09:25:00-05:00", action="ADD", bizStep="packing",
                     disposition="container_closed", parentID=sscc(100), childEPCs=[sscc(1), sscc(2)],
                     bizLocation={"id": LOC1}))
    evs.append(event("ObjectEvent", "2026-03-02T10:00:00-05:00", recordTime="2026-03-02T15:20:00Z",
                     action="OBSERVE", epcList=[sscc(100)], **ship_fields()))
    return json.dumps(document(evs), indent=1)


GOOD_XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<epcis:EPCISDocument xmlns:epcis="urn:epcglobal:epcis:xsd:1" schemaVersion="1.2"
    creationDate="2026-03-04T09:00:00Z">
 <EPCISBody>
  <EventList>
   <ObjectEvent>
    <eventTime>2026-03-04T08:00:00-06:00</eventTime>
    <eventTimeZoneOffset>-06:00</eventTimeZoneOffset>
    <baseExtension><eventID>urn:uuid:00000000-0000-4000-8000-000000000017</eventID></baseExtension>
    <epcList><epc>{sscc(100)}</epc></epcList>
    <action>OBSERVE</action>
    <bizStep>urn:epcglobal:cbv:bizstep:receiving</bizStep>
    <disposition>urn:epcglobal:cbv:disp:in_progress</disposition>
    <readPoint><id>{LOC2}</id></readPoint>
    <bizLocation><id>{LOC2}</id></bizLocation>
    <bizTransactionList>
     <bizTransaction type="urn:epcglobal:cbv:btt:po">{PO}</bizTransaction>
    </bizTransactionList>
    <extension>
     <sourceList><source type="urn:epcglobal:cbv:sdt:owning_party">{OWNER1}</source></sourceList>
     <destinationList><destination type="urn:epcglobal:cbv:sdt:owning_party">{OWNER2}</destination></destinationList>
    </extension>
   </ObjectEvent>
   <AggregationEvent>
    <eventTime>2026-03-04T08:30:00-06:00</eventTime>
    <eventTimeZoneOffset>-06:00</eventTimeZoneOffset>
    <parentID>{sscc(100)}</parentID>
    <childEPCs/>
    <action>DELETE</action>
    <bizStep>urn:epcglobal:cbv:bizstep:unpacking</bizStep>
    <bizLocation><id>{LOC2}</id></bizLocation>
   </AggregationEvent>
   <ObjectEvent>
    <eventTime>2026-03-04T09:00:00-06:00</eventTime>
    <eventTimeZoneOffset>-06:00</eventTimeZoneOffset>
    <epcList><epc>{sscc(1)}</epc><epc>{sscc(2)}</epc></epcList>
    <action>OBSERVE</action>
    <bizStep>urn:epcglobal:cbv:bizstep:storing</bizStep>
    <disposition>urn:epcglobal:cbv:disp:sellable_not_accessible</disposition>
    <bizLocation><id>{LOC2}</id></bizLocation>
   </ObjectEvent>
  </EventList>
 </EPCISBody>
</epcis:EPCISDocument>
"""

def bad_json():
    """One planted problem per event; tests/test_samples.py holds the expected table."""
    gtin = "0952000012345"
    wrong = (int(check_digit(gtin)) + 1) % 10
    lot = {"cbvmda:lotNumber": "DEMOLOT9", "cbvmda:itemExpirationDate": "2028-03-31"}
    here = {"bizLocation": {"id": LOC1}}

    def obj(step, epcs, action="OBSERVE", **f):
        d = dict(type="ObjectEvent", action=action, bizStep=step, epcList=epcs, **here)
        d.update(f)
        return d

    def agg(action, parent, kids, step="packing"):
        return dict(type="AggregationEvent", action=action, bizStep=step, parentID=parent,
                    childEPCs=kids, **here)

    rows = [
        obj("commissioning", [item(n) for n in range(1, 5)], "ADD", ilmd=lot),     # 1
        agg("ADD", sscc(1), [item(1), item(3)]),                                    # 2
        agg("ADD", sscc(2), [item(2)]),                                             # 3
        agg("ADD", sscc(2), [item(3)]),                                             # 4 AGG001
        agg("DELETE", sscc(2), [item(1)], "unpacking"),                             # 5 AGG002
        agg("ADD", sscc(3), [sscc(3)]),                                             # 6 AGG003
        obj("commissioning", [item(1)], "ADD", ilmd=lot),                           # 7 ORD002
        obj("inspecting", [item(99)]),                                              # 8 ORD001
        obj("commissioning", [item(5)], "ADD", ilmd={"cbvmda:lotNumber": "DEMOLOT9"}),  # 9 DSC001
        obj("decommissioning", [item(5)]),                                          # 10
        obj("inspecting", [item(5)]),                                               # 11 ORD003
        obj("decommissioning", [sscc(1)]),                                          # 12 AGG006
        obj("inspecting", [item(2)], recordTime="2026-03-02T11:00:00-05:00"),       # 13 ORD004
        obj("inspecting", []),                                                      # 14 SCH002
        obj("inspecting", [item(4)]),                                               # 15 SCH003
        obj("inspecting", [item(4)], "MOVE"),                                       # 16 SCH004
        obj("inspecting", ["urn:epc:id:sgtin:9520000.01234.DEMO0004"]),             # 17 ID001
        obj("inspecting", [f"https://id.gs1.org/01/{gtin}{wrong}/21/DEMO0004"]),    # 18 ID002
        obj("inspecting", ["urn:epc:id:sgtin:9520000.012345.DEMO~0004"]),           # 19 ID003
        obj("inspecting", [item(4), item(4)]),                                      # 20 ID004
        obj("shipping", [item(4)], **ship_fields(docs=False)),                      # 21 DSC002
        obj("shipping", [item(4)], **ship_fields(sources=False)),                   # 22 DSC003
    ]
    evs = []
    for i, row in enumerate(rows, 1):
        ev = event(row.pop("type"), f"2026-03-02T11:{i:02d}:00-05:00", **{k: v for k, v in row.items() if v})
        if i == 15:
            ev["eventTime"] = "2026-03-02T11:15:00"
        evs.append(ev)
    return json.dumps(document(evs), indent=1)


def build():
    """Sample file name -> text."""
    return {"good-2.0.json": good_json(), "good-receive-1.2.xml": GOOD_XML, "bad.json": bad_json()}
