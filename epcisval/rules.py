"""Rule checks: structure, identifiers, event order, aggregation state, DSCSA profile."""
import re
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone

from .ids import IdError, canonical, is_gs1, kind
from .parse import parse_time

TYPES = {"ObjectEvent", "AggregationEvent", "TransactionEvent", "TransformationEvent"}
ACTIONS = {"ADD", "OBSERVE", "DELETE"}
OFFSET = re.compile(r"[+-][0-9]{2}:[0-9]{2}")
# CBV 2.0 subset (spec rule 5).
BIZSTEPS = set("""accepting arriving commissioning decommissioning departing destroying dispensing
inspecting loading other packing picking receiving repackaging shipping staging_outbound storing
unloading unpacking void_shipping""".split())
DISPOSITIONS = set("""active container_closed damaged destroyed dispensed disposed expired in_progress
in_transit inactive recalled returned sellable_accessible sellable_not_accessible stolen unknown""".split())
SHIP_DOCS = {"po", "inv", "desadv"}
ENDS = ("decommissioning", "destroying")


@dataclass
class Finding:
    file: str
    index: int
    event_id: str
    rule: str
    severity: str
    message: str

    def text(self):
        return f"{self.file}#{self.index}: {self.rule} {self.severity} {self.message}"

    def as_dict(self):
        return asdict(self)


def _keys(uris):
    """(uri, key) pairs for the URIs that parse; the structure pass reports the others."""
    out = []
    for uri in uris:
        try:
            out.append((uri, canonical(uri)))
        except IdError:
            pass
    return out


def _loc(uri):
    try:
        return canonical(uri)
    except IdError:
        return uri


def is_commissioning(ev):
    return ev.type == "ObjectEvent" and ev.action == "ADD" and ev.biz_step == "commissioning"


class State:
    """Per-key state, replayed in event time order (spec rules 3 and 4)."""

    def __init__(self, profile="basic", partial=False):
        self.dscsa = profile == "dscsa"
        self.hard = "WARN" if partial else "ERROR"   # severity of ORD001 and AGG005
        self.commissioned, self.decommissioned, self.shipped = set(), set(), set()
        self.parent, self.children, self.location, self.expiry, self.uri = {}, {}, {}, {}, {}

    def ancestors(self, key):
        chain, k = [], self.parent.get(key)
        while k and k not in chain:
            chain.append(k)
            k = self.parent.get(k)
        return chain

    def descendants(self, key):
        out, stack = [], sorted(self.children.get(key, ()))
        while stack:
            k = stack.pop()
            if k not in out:
                out.append(k)
                stack += sorted(self.children.get(k, ()))
        return out

    def _alive(self, uri, key, rule, message, add):
        if key in self.decommissioned:
            add("ORD003", "ERROR", f"event on {uri} after its decommissioning or destroying")
        elif kind(key) == "sgtin" and key not in self.commissioned:
            add(rule, self.hard, message)

    def apply(self, ev, add):
        direct, outs, kids = _keys(ev.epcs), _keys(ev.outputs), _keys(ev.children)
        parent = (_keys([ev.parent]) or [None])[0] if ev.parent else None
        pl = [parent] if parent else []
        for uri, k in direct + outs + kids + pl:
            self.uri.setdefault(k, uri)
        agg_add = ev.type == "AggregationEvent" and ev.action == "ADD"

        # Rule 3: commissioning and life cycle.
        if is_commissioning(ev):
            new = direct
        else:
            new = outs
            for uri, k in direct + pl + ([] if agg_add else kids):
                self._alive(uri, k, "ORD001", f"{uri} has no earlier commissioning event", add)
        for uri, k in new:
            if k in self.commissioned:
                add("ORD002", "ERROR", f"{uri} is commissioned twice")
            self.commissioned.add(k)
            if ev.ilmd.get("itemExpirationDate"):
                self.expiry[k] = ev.ilmd["itemExpirationDate"]

        # Rule 4: aggregation state.
        if ev.type == "AggregationEvent" and parent:
            self._aggregate(ev, parent, kids, add)

        # Location; events on a parent move its children too.
        if ev.biz_location:
            loc = _loc(ev.biz_location)
            for uri, k in direct + outs:
                p = self.parent.get(k)
                if p and self.location.get(p) not in (None, loc):
                    add("AGG004", "WARN", f"{uri} is at {ev.biz_location} but its parent "
                                          f"{self.uri[p]} is at another location")
            moved = direct + outs + pl + (kids if ev.action != "DELETE" else [])
            for _, k in moved:
                for x in [k] + self.descendants(k):
                    self.location[x] = loc

        if ev.biz_step == "receiving":
            for uri, k in direct + pl:
                if not any(x in self.shipped for x in [k] + self.ancestors(k)):
                    add("ORD006", "WARN", f"{uri} is received with no earlier shipping event")
        if ev.biz_step == "shipping":
            day = ev.event_time.date().isoformat()
            for uri, k in direct + pl:
                self.shipped.add(k)
                for x in [k] + self.descendants(k):
                    if self.dscsa and kind(x) == "sgtin" and self.expiry.get(x, "9999") < day:
                        add("DSC005", "WARN", f"{self.uri[x]} expires on {self.expiry[x]}, "
                                              f"before the shipping date {day}")
        if ev.biz_step in ENDS:
            for uri, k in direct:
                if self.children.get(k):
                    add("AGG006", "WARN", f"{ev.biz_step} of {uri}, which still has "
                                          f"{len(self.children[k])} children")
                self.decommissioned.add(k)

    def _aggregate(self, ev, parent, kids, add):
        puri, p = parent
        if any(k == p for _, k in kids):
            return add("AGG003", "ERROR", f"parent {puri} is also a child")
        if ev.action == "ADD":
            loop = [u for u, k in kids if k in self.ancestors(p)]
            if loop:
                return add("AGG003", "ERROR", f"packing {loop[0]} into {puri} makes a loop")
            for uri, k in kids:
                cur = self.parent.get(k)
                if cur and cur != p:
                    add("AGG001", "ERROR", f"child {uri} is already in {self.uri[cur]}")
                    continue
                self._alive(uri, k, "AGG005", f"child {uri} is not commissioned when packed", add)
                self.parent[k] = p
                self.children.setdefault(p, set()).add(k)
        elif ev.action == "DELETE" and not kids:
            for k in self.children.pop(p, ()):
                self.parent.pop(k, None)
        elif ev.action in ("DELETE", "OBSERVE"):
            for uri, k in kids:
                if self.parent.get(k) != p:
                    add("AGG002", "ERROR", f"{ev.action} names child {uri}, which is not in {puri}")
                elif ev.action == "DELETE":
                    del self.parent[k]
                    self.children[p].discard(k)


def structure(ev, add, now, dscsa):
    """Checks on one event alone."""
    if not ev.event_time_raw:
        add("SCH002", "ERROR", "missing eventTime")
    if not ev.tz_offset:
        add("SCH002", "ERROR", "missing eventTimeZoneOffset")
    if ev.type != "TransformationEvent" and not ev.action:
        add("SCH002", "ERROR", "missing action")
    if ev.type == "ObjectEvent" and not ev.epcs and not ev.quantities:
        add("SCH002", "ERROR", "ObjectEvent has no EPCs and no quantities")
    if ev.type == "AggregationEvent" and ev.action in ("ADD", "DELETE") and not ev.parent:
        add("SCH002", "ERROR", f"AggregationEvent {ev.action} has no parentID")
    for name, raw in (("eventTime", ev.event_time_raw), ("recordTime", ev.record_time)):
        if raw and parse_time(raw) is None:
            add("SCH003", "ERROR", f"{name} '{raw}' is not ISO 8601 with an offset")
    good_offset = bool(ev.tz_offset and OFFSET.fullmatch(ev.tz_offset))
    if ev.tz_offset and not good_offset:
        add("SCH003", "ERROR", f"eventTimeZoneOffset '{ev.tz_offset}' is not [+-]hh:mm")
    if ev.action and ev.action not in ACTIONS:
        add("SCH004", "ERROR", f"action '{ev.action}' is not ADD, OBSERVE or DELETE")
    for name, value, known in (("bizStep", ev.biz_step, BIZSTEPS), ("disposition", ev.disposition, DISPOSITIONS)):
        if value and ":" not in value and value not in known:
            add("SCH005", "WARN", f"{name} '{value}' is not in the built-in CBV list")
    if ev.event_time and good_offset:
        written = datetime.fromisoformat(ev.event_time_raw).utcoffset()
        sign = -1 if ev.tz_offset[0] == "-" else 1
        given = sign * timedelta(hours=int(ev.tz_offset[1:3]), minutes=int(ev.tz_offset[4:6]))
        if written != given:
            add("SCH006", "WARN", f"eventTimeZoneOffset {ev.tz_offset} differs from the offset in eventTime")

    # Identifiers. EPC fields must have a known form; other fields are checked when they have one.
    for name, uris in (("epcList", ev.epcs + ev.outputs), ("childEPCs", ev.children)):
        seen = set()
        for uri in uris:
            try:
                key = canonical(uri)
            except IdError as e:
                add(e.rule, "ERROR", f"{uri}: {e}")
                continue
            if key in seen:
                add("ID004", "ERROR", f"{uri} appears twice in {name}")
            seen.add(key)
    others = [ev.parent] if ev.parent else []
    others += [u for u in [q[0] for q in ev.quantities] + [ev.read_point, ev.biz_location]
               + [x[1] for x in ev.sources + ev.destinations] if is_gs1(u)]
    for uri in others:
        try:
            canonical(uri)
        except IdError as e:
            add(e.rule, "ERROR", f"{uri}: {e}")

    rt = parse_time(ev.record_time)
    if rt and ev.event_time and rt < ev.event_time:
        add("ORD004", "ERROR", f"recordTime {ev.record_time} is earlier than eventTime {ev.event_time_raw}")
    if ev.event_time and ev.event_time > now:
        add("ORD005", "ERROR", f"eventTime {ev.event_time_raw} is later than now ({now.isoformat()})")

    if not dscsa:
        return
    if is_commissioning(ev) and any(kind(k) == "sgtin" for _, k in _keys(ev.epcs)):
        missing = [f for f in ("lotNumber", "itemExpirationDate") if not ev.ilmd.get(f)]
        if missing:
            add("DSC001", "ERROR", f"commissioning ILMD has no {' and no '.join(missing)}")
    if ev.biz_step == "shipping":
        if not any(t in SHIP_DOCS for t, _ in ev.biz_transactions):
            add("DSC002", "ERROR", "shipping event has no business transaction of type po, inv or desadv")
        lacks = [n for n, lst in (("source", ev.sources), ("destination", ev.destinations))
                 if not any(t == "owning_party" for t, _ in lst)]
        if lacks:
            add("DSC003", "ERROR", f"shipping event has no owning_party {' and no owning_party '.join(lacks)}")
    for step, disp in (("shipping", "in_transit"), ("receiving", "in_progress")):
        if ev.biz_step == step and ev.disposition != disp:
            add("DSC004", "WARN", f"{step} with disposition '{ev.disposition}', expected '{disp}'")


def ordered(events):
    """Events with a valid eventTime, sorted by UTC time, then file order."""
    timed = [(ev.event_time, n, ev) for n, ev in enumerate(events) if ev.event_time]
    return [ev for _, _, ev in sorted(timed, key=lambda t: t[:2])]


def check(events, problems=(), profile="basic", now=None, partial=False):
    """Return the sorted findings for one merged event list."""
    now = now or datetime.now(timezone.utc)
    findings = [Finding(file, 0, None, "SCH001", "ERROR", msg) for file, msg in problems]

    def adder(ev):
        return lambda rule, sev, msg: findings.append(Finding(ev.file, ev.index, ev.event_id, rule, sev, msg))

    good = []
    for ev in events:
        if ev.type not in TYPES:
            adder(ev)("SCH001", "ERROR", f"unknown event type '{ev.type}'")
        else:
            structure(ev, adder(ev), now, profile == "dscsa")
            good.append(ev)
    state = State(profile, partial)
    for ev in ordered(good):
        state.apply(ev, adder(ev))
    return sorted(findings, key=lambda f: (f.file, f.index, f.rule))


def replay(events, until=None):
    """Aggregation state after all events up to `until` (inclusive)."""
    state = State()
    for ev in ordered([e for e in events if e.type in TYPES]):
        if until is None or ev.event_time <= until:
            state.apply(ev, lambda *a: None)
    return state


def trace(events, uri):
    """(event, via parent URI or None) for each event that names the key or one of its parents."""
    key, state, out = canonical(uri), State(), []
    for ev in ordered([e for e in events if e.type in TYPES]):
        named = {k: u for u, k in _keys(ev.epcs + ev.outputs + ev.children + ([ev.parent] if ev.parent else []))}
        if key in named:
            out.append((ev, None))
        else:
            via = next((a for a in state.ancestors(key) if a in named), None)
            if via:
                out.append((ev, state.uri[via]))
        state.apply(ev, lambda *a: None)
    return out
