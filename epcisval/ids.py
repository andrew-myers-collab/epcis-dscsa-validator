"""GS1 identifiers: EPC URIs and GS1 Digital Link URIs to one canonical key."""
import re
from urllib.parse import unquote

# GS1 General Specifications, figure 7.11-1: the 82 characters of set 82.
SET82 = set("!\"%&'()*+,-./0123456789:;<=>?ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz")
DL_HOST = "https://id.gs1.org/"

# scheme: (URI prefix, digits in company prefix + reference, name of the reference, has a third part)
EPC_FORMS = {
    "sgtin": ("urn:epc:id:sgtin:", 13, "item reference", True),
    "lgtin": ("urn:epc:class:lgtin:", 13, "item reference", True),
    "sscc": ("urn:epc:id:sscc:", 17, "serial reference", False),
    "sgln": ("urn:epc:id:sgln:", 12, "location reference", True),
    "pgln": ("urn:epc:id:pgln:", 12, "party reference", False),
}
DL_KEYS = {"01": 14, "00": 18, "414": 13}


class IdError(ValueError):
    """An identifier problem. `rule` is ID001, ID002 or ID003."""

    def __init__(self, rule, message):
        super().__init__(message)
        self.rule = rule


def check_digit(digits):
    """GS1 mod 10: weights 3,1,3,... from the right."""
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits)))
    return str((10 - total % 10) % 10)


def is_gs1(uri):
    """True when the URI has a form that this module reads."""
    return isinstance(uri, str) and (
        uri.startswith(DL_HOST) or any(uri.startswith(f[0]) for f in EPC_FORMS.values()))


def kind(key):
    return key.split(":", 1)[0]


def canonical(uri):
    """Return the canonical key (for example `sgtin:GTIN14:serial`) or raise IdError."""
    if not isinstance(uri, str):
        raise IdError("ID001", "identifier is not a string")
    if uri.startswith(DL_HOST):
        return _digital_link(uri[len(DL_HOST):])
    for scheme, (prefix, total, label, tail) in EPC_FORMS.items():
        if uri.startswith(prefix):
            return _epc(scheme, uri[len(prefix):], total, label, tail)
    raise IdError("ID001", "unsupported identifier form")


def _chars(what, value):
    if not 1 <= len(value) <= 20:
        raise IdError("ID003", f"{what} '{value}' must be 1 to 20 characters")
    bad = "".join(sorted(set(value) - SET82))
    if bad:
        raise IdError("ID003", f"{what} '{value}' has characters outside GS1 set 82: {bad}")
    return value


def _epc(scheme, body, total, label, tail):
    parts = body.split(".", 2 if tail else 1)
    if len(parts) != (3 if tail else 2):
        raise IdError("ID001", f"{scheme} needs {3 if tail else 2} parts separated by '.'")
    cp, ref = parts[0], parts[1]
    if not re.fullmatch(r"[0-9]{6,12}", cp):
        raise IdError("ID001", f"{scheme} company prefix '{cp}' must be 6 to 12 digits")
    if not re.fullmatch(r"[0-9]*", ref):
        raise IdError("ID001", f"{scheme} {label} '{ref}' must be digits only")
    if len(cp) + len(ref) != total:
        raise IdError("ID001", f"{scheme} company prefix + {label} must be {total} digits, "
                               f"got {len(cp) + len(ref)}")
    if scheme in ("sgtin", "lgtin"):
        body13 = ref[0] + cp + ref[1:]
        what = "serial" if scheme == "sgtin" else "lot"
        return f"{scheme}:{body13 + check_digit(body13)}:{_chars(what, unquote(parts[2]))}"
    if scheme == "sscc":
        body17 = ref[0] + cp + ref[1:]
        return f"sscc:{body17 + check_digit(body17)}"
    gln = cp + ref + check_digit(cp + ref)
    return f"sgln:{gln}:{unquote(parts[2])}" if scheme == "sgln" else f"pgln:{gln}"


def _digital_link(path):
    seg = [unquote(s) for s in path.split("?", 1)[0].strip("/").split("/")]
    if len(seg) % 2:
        raise IdError("ID001", "Digital Link path needs AI/value pairs")
    ai, value, rest = seg[0], seg[1], seg[2:]
    if ai not in DL_KEYS:
        raise IdError("ID001", f"Digital Link primary key AI ({ai}) is not supported")
    n = DL_KEYS[ai]
    if not re.fullmatch(r"[0-9]{%d}" % n, value):
        raise IdError("ID001", f"Digital Link AI ({ai}) needs {n} digits")
    expected = check_digit(value[:-1])
    if value[-1] != expected:
        raise IdError("ID002", f"check digit of {value} is wrong, expected {expected}")
    if ai == "01" and not rest:
        return f"gtin:{value}"
    if ai == "01" and len(rest) == 2 and rest[0] == "21":
        return f"sgtin:{value}:{_chars('serial', rest[1])}"
    if ai == "01" and len(rest) == 2 and rest[0] == "10":
        return f"lgtin:{value}:{_chars('lot', rest[1])}"
    if ai == "00" and not rest:
        return f"sscc:{value}"
    if ai == "414" and not rest:
        return f"sgln:{value}:0"
    if ai == "414" and len(rest) == 2 and rest[0] == "254":
        return f"sgln:{value}:{rest[1]}"
    raise IdError("ID001", f"Digital Link qualifiers after AI ({ai}) are not supported")
