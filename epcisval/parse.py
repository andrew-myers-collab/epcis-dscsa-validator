"""Read EPCIS 2.0 JSON(-LD) and EPCIS 1.2 XML into one internal event form."""
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone

VOCAB = {"bizstep": "BizStep", "disp": "Disp", "btt": "BTT", "sdt": "SDT"}


class InputError(Exception):
    """The file cannot be read, or it is not JSON or XML. The CLI exits with 2."""


@dataclass
class Event:
    type: str
    event_time: datetime = None          # UTC, or None when missing or not valid
    event_time_raw: str = None
    tz_offset: str = None
    record_time: str = None
    action: str = None
    biz_step: str = None
    disposition: str = None
    epcs: list = field(default_factory=list)
    outputs: list = field(default_factory=list)   # TransformationEvent output EPCs
    parent: str = None
    children: list = field(default_factory=list)
    quantities: list = field(default_factory=list)  # (class URI, quantity)
    read_point: str = None
    biz_location: str = None
    biz_transactions: list = field(default_factory=list)  # (type, id)
    sources: list = field(default_factory=list)
    destinations: list = field(default_factory=list)
    ilmd: dict = field(default_factory=dict)
    event_id: str = None
    file: str = ""
    index: int = 0


def norm(value, vocab):
    """Make the CBV URN, the CBV web URI and the bare word the same bare word."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    for prefix in (f"urn:epcglobal:cbv:{vocab}:", f"https://ref.gs1.org/cbv/{VOCAB[vocab]}-"):
        if value.startswith(prefix):
            return value[len(prefix):]
    return value


def parse_time(raw):
    """Return a UTC datetime, or None when the text is not ISO 8601 with an offset."""
    try:
        t = datetime.fromisoformat(raw.strip())
    except (AttributeError, TypeError, ValueError):
        return None
    return t.astimezone(timezone.utc) if t.tzinfo else None


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _str(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def _uris(value):
    return [v.strip() for v in value if isinstance(v, str)] if isinstance(value, list) else []


def _local(name):
    """Local name of a JSON key or XML tag: drop `{ns}` and `prefix:`."""
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1] if isinstance(name, str) else ""


# ---- EPCIS 2.0 JSON ----

def _json_event(d, file, index):
    if not isinstance(d, dict):
        return Event(type=None, file=file, index=index)
    g = d.get
    pairs = lambda key, idkey, vocab: [(norm(x.get("type"), vocab), _str(x.get(idkey)))
                                      for x in (g(key) or []) if isinstance(x, dict)]
    qty = [(_str(q.get("epcClass")), _num(q.get("quantity")))
           for key in ("quantityList", "childQuantityList", "inputQuantityList", "outputQuantityList")
           for q in (g(key) or []) if isinstance(q, dict)]
    raw = _str(g("eventTime"))
    ilmd = g("ilmd") if isinstance(g("ilmd"), dict) else {}
    return Event(
        type=g("type"), event_time=parse_time(raw), event_time_raw=raw,
        tz_offset=_str(g("eventTimeZoneOffset")), record_time=_str(g("recordTime")),
        action=_str(g("action")), biz_step=norm(g("bizStep"), "bizstep"),
        disposition=norm(g("disposition"), "disp"),
        epcs=_uris(g("epcList")) + _uris(g("inputEPCList")), outputs=_uris(g("outputEPCList")),
        parent=_str(g("parentID")), children=_uris(g("childEPCs")), quantities=qty,
        read_point=_str((g("readPoint") or {}).get("id")) if isinstance(g("readPoint"), dict) else None,
        biz_location=_str(g("bizLocation").get("id")) if isinstance(g("bizLocation"), dict) else None,
        biz_transactions=pairs("bizTransactionList", "bizTransaction", "btt"),
        sources=pairs("sourceList", "source", "sdt"),
        destinations=pairs("destinationList", "destination", "sdt"),
        ilmd={_local(k): str(v) for k, v in ilmd.items() if not isinstance(v, (dict, list))},
        event_id=_str(g("eventID")), file=file, index=index)


def parse_json(text, file):
    doc = json.loads(text)
    problems, events = [], []
    if not isinstance(doc, dict) or doc.get("type") != "EPCISDocument":
        problems.append("no document type EPCISDocument")
    body = doc.get("epcisBody") if isinstance(doc, dict) else None
    lst = body.get("eventList") if isinstance(body, dict) else None
    if not isinstance(lst, list):
        problems.append("no event list (epcisBody.eventList)")
    else:
        events = [_json_event(e, file, i) for i, e in enumerate(lst, 1)]
    return events, problems


# ---- EPCIS 1.2 XML ----

def _kids(el):
    """Children of an element; the content of `extension` elements counts as direct children."""
    for c in el:
        if _local(c.tag) in ("extension", "baseExtension"):
            yield from _kids(c)
        elif isinstance(c.tag, str):
            yield c


def _find(el, name):
    return None if el is None else next((c for c in _kids(el) if _local(c.tag) == name), None)


def _text(el, name):
    c = _find(el, name)
    return _str(c.text) if c is not None else None


def _list(el, name):
    c = _find(el, name)
    return [] if c is None else [x.text.strip() for x in _kids(c) if x.text and x.text.strip()]


def _xml_event(el, file, index):
    pairs = lambda name, vocab: [(norm(x.get("type"), vocab), _str(x.text))
                                 for x in _kids(_find(el, name))] if _find(el, name) is not None else []
    qty = [(_text(q, "epcClass"), _num(_text(q, "quantity")))
           for name in ("quantityList", "childQuantityList", "inputQuantityList", "outputQuantityList")
           for q in (_kids(_find(el, name)) if _find(el, name) is not None else [])]
    ilmd = _find(el, "ilmd")
    raw = _text(el, "eventTime")
    return Event(
        type=_local(el.tag), event_time=parse_time(raw), event_time_raw=raw,
        tz_offset=_text(el, "eventTimeZoneOffset"), record_time=_text(el, "recordTime"),
        action=_text(el, "action"), biz_step=norm(_text(el, "bizStep"), "bizstep"),
        disposition=norm(_text(el, "disposition"), "disp"),
        epcs=_list(el, "epcList") + _list(el, "inputEPCList"), outputs=_list(el, "outputEPCList"),
        parent=_text(el, "parentID"), children=_list(el, "childEPCs"), quantities=qty,
        read_point=_text(_find(el, "readPoint"), "id"), biz_location=_text(_find(el, "bizLocation"), "id"),
        biz_transactions=pairs("bizTransactionList", "btt"),
        sources=pairs("sourceList", "sdt"), destinations=pairs("destinationList", "sdt"),
        ilmd={} if ilmd is None else {_local(c.tag): (c.text or "").strip() for c in _kids(ilmd)},
        event_id=_text(el, "eventID"), file=file, index=index)


def parse_xml(text, file):
    root = ET.fromstring(text)
    problems = [] if _local(root.tag) == "EPCISDocument" else ["root element is not EPCISDocument"]
    lst = _find(_find(root, "EPCISBody"), "EventList")
    if lst is None:
        return [], problems + ["no event list (EPCISBody/EventList)"]
    return [_xml_event(e, file, i) for i, e in enumerate(_kids(lst), 1)], problems


def parse_text(text, file):
    """Return (events, document problems). Raise InputError when the text is not JSON or XML."""
    text = text.lstrip("﻿ \t\r\n")
    try:
        return parse_xml(text, file) if text.startswith("<") else parse_json(text, file)
    except (ValueError, ET.ParseError) as e:
        raise InputError(f"{file}: not valid JSON or XML ({e})") from None


def load(paths):
    """Read the files and merge them into one event list (file order kept)."""
    events, problems = [], []
    for path in paths:
        try:
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError) as e:
            raise InputError(f"cannot read {path}: {e}") from None
        evs, probs = parse_text(text, path)
        events += evs
        problems += [(path, p) for p in probs]
    return events, problems
