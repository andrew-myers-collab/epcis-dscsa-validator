"""Shared test helpers."""
import contextlib
import io
import json
from pathlib import Path

from epcisval import cli, rules, samples
from epcisval.parse import parse_text, parse_time

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
NOW = parse_time("2026-06-01T00:00:00Z")
LOC1, LOC2, item, sscc = samples.LOC1, samples.LOC2, samples.item, samples.sscc


def ev(i=1, **fields):
    """An ObjectEvent at minute i; fields override the defaults (None removes a field)."""
    e = {"type": "ObjectEvent", "eventTime": f"2026-03-02T09:{i:02d}:00-05:00",
         "eventTimeZoneOffset": "-05:00", "action": "OBSERVE", "bizStep": "inspecting",
         "epcList": [item(1)], "bizLocation": {"id": LOC1}}
    e.update(fields)
    return {k: v for k, v in e.items() if v is not None}


def com(i, *ns, **fields):
    fields.setdefault("ilmd", {"cbvmda:lotNumber": "DEMOLOT1", "cbvmda:itemExpirationDate": "2028-03-31"})
    return ev(i, action="ADD", bizStep="commissioning", epcList=[item(n) for n in ns], **fields)


def agg(i, action, parent, kids, **fields):
    return ev(i, type="AggregationEvent", action=action, bizStep="packing", epcList=None,
              parentID=parent, childEPCs=kids, **fields)


def findings(events, profile="dscsa", partial=False):
    evs, probs = parse_text(json.dumps(samples.document(events)), "t.json")
    return rules.check(evs, [("t.json", p) for p in probs], profile, NOW, partial)


def fired(events, **kw):
    return {f.rule for f in findings(events, **kw)}


def good_events():
    out = []
    for name in ("good-2.0.json", "good-receive-1.2.xml"):
        out += parse_text((SAMPLES / name).read_text(encoding="utf-8"), name)[0]
    return out


def run(*argv):
    """Run the CLI; return (exit code, stdout)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue()
