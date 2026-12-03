"""Command line: check, trace, hierarchy, sample-data, demo."""
import argparse
import json
import os
import sys

from . import rules, samples
from .ids import IdError, canonical
from .parse import InputError, load, parse_text, parse_time


def _time(raw, flag):
    t = parse_time(raw)
    if t is None:
        raise InputError(f"{flag} '{raw}' is not ISO 8601 with an offset")
    return t


def run_check(events, problems, names, profile, now, partial, fmt):
    """Print the findings and the summary. Return the exit code."""
    found = rules.check(events, problems, profile, now, partial)
    errors = sum(f.severity == "ERROR" for f in found)
    summary = {"files": names, "profile": profile, "errors": errors, "warnings": len(found) - errors}
    if fmt == "json":
        print(json.dumps({"events": len(events), "findings": [f.as_dict() for f in found],
                          "summary": summary}, indent=1))
    else:
        for f in found:
            print(f.text())
        print(f"{' + '.join(names)}: {len(events)} events, {errors} ERROR, "
              f"{summary['warnings']} WARN (profile {profile})")
    return 1 if errors else 0


def trace_lines(events, uri):
    rows = []
    for ev, via in rules.trace(events, uri):
        row = [ev.event_time_raw, ev.biz_step or "-", ev.action or "-", ev.disposition or "-",
               ev.biz_location or "-"]
        rows.append("  ".join(row) + (f"  (via parent {via})" if via else ""))
    return rows


def tree(state):
    def node(k):
        return {"id": state.uri[k], "children": [node(c) for c in sorted(state.children.get(k, ()))]}
    roots = sorted(k for k, kids in state.children.items() if kids and k not in state.parent)
    return [node(k) for k in roots]


def tree_lines(nodes, depth=0):
    out = []
    for n in sorted(nodes, key=lambda n: n["id"]):
        out.append("  " * depth + n["id"])
        out += tree_lines(n["children"], depth + 1)
    return out


def cmd_check(a):
    events, problems = load(a.files)
    now = _time(a.now, "--now") if a.now else None
    return run_check(events, problems, a.files, a.profile, now, a.partial, a.format)


def cmd_trace(a):
    events, _ = load(a.files)
    try:
        canonical(a.epc)
    except IdError as e:
        raise InputError(f"--epc {a.epc}: {e}") from None
    if a.format == "json":
        print(json.dumps([{"file": ev.file, "index": ev.index, "event_time": ev.event_time_raw,
                           "biz_step": ev.biz_step, "action": ev.action, "disposition": ev.disposition,
                           "location": ev.biz_location, "via_parent": via}
                          for ev, via in rules.trace(events, a.epc)], indent=1))
    else:
        print("\n".join(trace_lines(events, a.epc)))
    return 0


def cmd_hierarchy(a):
    events, _ = load(a.files)
    nodes = tree(rules.replay(events, _time(a.at, "--at")))
    print(json.dumps(nodes, indent=1) if a.format == "json" else "\n".join(tree_lines(nodes)))
    return 0


def cmd_sample_data(a):
    os.makedirs(a.out, exist_ok=True)
    for name, text in samples.build().items():
        with open(os.path.join(a.out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(os.path.join(a.out, name))
    return 0


def cmd_demo(a):
    files = {name: parse_text(text, name) for name, text in samples.build().items()}
    now = _time("2026-06-01T00:00:00Z", "--now")

    def merged(*names):
        return [e for n in names for e in files[n][0]], [(n, p) for n in names for p in files[n][1]]

    good = ["good-2.0.json", "good-receive-1.2.xml"]
    print("== check good files (profile dscsa)")
    run_check(*merged(*good), good, "dscsa", now, False, "text")
    print("\n== check bad.json (profile dscsa): one planted problem per rule")
    run_check(*merged("bad.json"), ["bad.json"], "dscsa", now, False, "text")
    events = merged(*good)[0]
    print(f"\n== trace {samples.item(1)}")
    print("\n".join(trace_lines(events, samples.item(1))))
    print("\n== hierarchy at 2026-03-02T14:30:00Z (after packing, before shipping)")
    print("\n".join(tree_lines(tree(rules.replay(events, _time("2026-03-02T14:30:00Z", "--at"))))))
    return 0


def main(argv=None):
    fmt = argparse.ArgumentParser(add_help=False)
    fmt.add_argument("--format", choices=["text", "json"], default=argparse.SUPPRESS)
    p = argparse.ArgumentParser(prog="epcisval", description="Check GS1 EPCIS 2.0 JSON and 1.2 XML files.")
    p.add_argument("--format", choices=["text", "json"], default="text")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", parents=[fmt], help="check files (merged into one event list)")
    c.add_argument("files", nargs="+")
    c.add_argument("--profile", choices=["basic", "dscsa"], default="basic")
    c.add_argument("--now", help="ISO 8601 time for ORD005 (default: system time)")
    c.add_argument("--partial", action="store_true", help="ORD001 and AGG005 become WARN")
    t = sub.add_parser("trace", parents=[fmt], help="events that name one EPC")
    t.add_argument("files", nargs="+")
    t.add_argument("--epc", required=True)
    h = sub.add_parser("hierarchy", parents=[fmt], help="packing tree at one time")
    h.add_argument("files", nargs="+")
    h.add_argument("--at", required=True)
    s = sub.add_parser("sample-data", help="write the synthetic sample files")
    s.add_argument("--out", required=True)
    sub.add_parser("demo", help="run the checks on the built-in samples")
    a = p.parse_args(argv)
    handler = {"check": cmd_check, "trace": cmd_trace, "hierarchy": cmd_hierarchy,
               "sample-data": cmd_sample_data, "demo": cmd_demo}[a.cmd]
    try:
        return handler(a)
    except (InputError, OSError) as e:
        print(f"epcisval: {e}", file=sys.stderr)
        return 2
