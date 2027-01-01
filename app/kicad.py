"""Reads a KiCad schematic (.kicad_sch) or an exported BOM (.csv)."""
import csv
import io
import re

from . import catalog, engine

TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)')
PREFIX = {"R": "resistor", "C": "capacitor", "L": "inductor", "FB": "other", "Q": "transistor",
          "T": "transistor", "VT": "transistor", "D": "diode", "LED": "diode", "ZD": "diode",
          "U": "ic", "IC": "ic", "Y": "crystal", "X": "crystal", "RV": "pot", "VR": "pot",
          "POT": "pot", "P": "connector", "CV": "other", "VC": "other", "A": "module",
          "F": "fuse", "SW": "switch", "S": "switch", "BTN": "switch", "K": "relay", "RL": "relay", "RE": "relay",
          "J": "connector", "CN": "connector", "CON": "connector", "LS": "sound", "SP": "sound", "BZ": "sound",
          "MK": "sound", "BT": "power", "TR": "power", "DS": "display", "TH": "sensor", "M": "hardware"}
NOT_PARTS = re.compile(r"^(#|MH|TP|FID|NT|LOGO|REF\*|H\d|G\d|kibuzzard)", re.I)


class BadFile(ValueError):
    pass


def sexpr(text):
    stack, cur = [], []
    for m in TOKEN.finditer(text):
        if m[2] == "(":
            stack.append(cur)
            cur = []
        elif m[2] == ")":
            if not stack:
                raise BadFile("The schematic file is damaged: brackets do not match.")
            stack[-1].append(cur)
            cur = stack.pop()
        elif m[1] is not None:
            cur.append(m[1].replace('\\"', '"').replace("\\\\", "\\"))
        else:
            cur.append(m[3])
    if stack:
        raise BadFile("The schematic file is cut off. Save it in KiCad and try again.")
    return cur


def _kids(node, name):
    return [c for c in node if isinstance(c, list) and c and c[0] == name]


def read_sch(text):
    tree = sexpr(text)
    if not tree or not isinstance(tree[0], list) or tree[0][:1] != ["kicad_sch"]:
        raise BadFile("This is not a KiCad 6 or newer schematic.")
    rows = {}
    for sym in _kids(tree[0], "symbol"):
        props = {p[1]: p[2] for p in _kids(sym, "property") if len(p) > 2 and isinstance(p[2], str)}
        flag = lambda n: any(c[1:2] == ["yes"] for c in _kids(sym, n))
        ref = props.get("Reference", "")
        if flag("dnp") or any(c[1:2] == ["no"] for c in _kids(sym, "in_bom")):
            continue
        refs = {ref}
        for inst in _kids(sym, "instances"):              # a sheet used more than once
            for proj in _kids(inst, "project"):
                found = {r[1] for path in _kids(proj, "path") for r in _kids(path, "reference")}
                if ref in found:
                    refs |= found
        lib = next((c[1] for c in _kids(sym, "lib_id") if len(c) > 1), "")
        for r in refs:
            if r and not NOT_PARTS.match(r):
                rows[r] = (props.get("Value", ""), props.get("Footprint", ""), lib)
    return [([r], *v) for r, v in rows.items()]


HEAD = {"ref": ("reference", "references", "designator", "ref", "refs", "reference(s)", "part reference"),
        "value": ("value", "designation", "val", "comment"),
        "footprint": ("footprint", "package"),
        "qty": ("qty", "quantity", "quantity per pcb", "qnty", "count"),
        "dnp": ("dnp", "do not populate")}


def read_csv(text):
    lines = text.splitlines()
    best = None
    for delim in (",", ";", "\t"):
        rows = list(csv.reader(io.StringIO(text), delimiter=delim))
        for i, row in enumerate(rows[:15]):
            low = [c.strip().lower().strip('"') for c in row]
            cols = {k: next((low.index(n) for n in names if n in low), None) for k, names in HEAD.items()}
            if cols["ref"] is not None and cols["value"] is not None:
                best = (rows[i + 1:], cols)
                break
        if best:
            break
    if not best or not lines:
        raise BadFile("No parts table found. The file needs Reference and Value columns.")
    out = []
    rows, cols = best
    for row in rows:
        get = lambda k: row[cols[k]].strip() if cols[k] is not None and cols[k] < len(row) else ""
        if get("dnp").lower() in ("dnp", "yes", "1", "true", "x"):
            continue
        refs = expand_refs(get("ref"))
        refs = [r for r in refs if not NOT_PARTS.match(r)]
        if refs:
            out.append((refs, get("value"), get("footprint"), ""))
    return out


def expand_refs(text):
    out = []
    for r in re.split(r"[,;\s]+", text):
        m = re.match(r"^([A-Za-z]+)(\d+)-(?:\1)?(\d+)$", r)
        if m and 0 <= int(m[3]) - int(m[2]) < 500:
            out += [f"{m[1]}{n}" for n in range(int(m[2]), int(m[3]) + 1)]
        elif r:
            out.append(r)
    return out


def ref_key(r):
    m = re.match(r"^(\D*)(\d*)", r)
    return m[1], int(m[2] or 0), r


def make_line(refs, value, footprint, lib=""):
    prefix = re.match(r"^[A-Za-z]*", refs[0])[0].upper()
    kind = PREFIX.get(prefix, "other")
    value = engine.clean(value)
    if kind == "crystal" and not re.search(r"\d", value) and value:
        kind = "crystal"
    if kind == "resistor" and re.search(r"potentiometer|trim", lib + footprint, re.I):
        kind = "pot"
    if kind == "capacitor" and re.search(r"variable|trim", lib, re.I):
        kind = "other"
    specs = engine.read_desc(value)["specs"] if value else {}
    # KiCad's own symbol names say what a part is: Switch:SW_Push, Device:Polyfuse
    named = catalog.from_words(value) or catalog.from_words(lib.split(":")[-1]) or catalog.from_words(footprint)
    if named and named != "other":
        group = catalog.TYPES[named]["kind"]
        if kind in engine.TYPE_NOTE or kind == "other" or prefix in ("T", "RV"):
            if group != "ic" and not (kind == "other" and group == "capacitor"):
                kind = group
            if kind == group or named in ("tuning_cap", "trimmer_cap"):
                specs["type"] = named
    if kind == "capacitor":
        specs.pop("polar", None)
        if re.search(r"(^|:)CP_|C_Polarized|:CP$|tantal", footprint + " " + lib, re.I):
            specs["polar"] = True
        elif re.search(r"(^|:)C_(Disc|Rect|Axial|0|1)", footprint):
            specs["polar"] = False
    if kind == "transistor" and not specs.get("tech"):
        m = re.search(r"\bQ?_?(NPN|PNP|NMOS|PMOS)", value + " " + lib, re.I)
        if m:
            specs["tech"] = {"NMOS": "N-MOSFET", "PMOS": "P-MOSFET"}.get(m[1].upper(), m[1].upper())
    val = engine.value_of(kind, value)
    if kind == "capacitor" and val is not None and re.fullmatch(r"\d{3}", value):
        specs["code"] = value
    return dict(refs=sorted(refs, key=ref_key), qty=len(refs), kind=kind, text=value,
                value=val, specs=specs, footprint=footprint.split(":")[-1])


def read_files(files):
    """files: [(name, text)] -> grouped BOM lines."""
    raw = []
    for name, text in files:
        text = text.lstrip("\ufeff")
        if text.lstrip().startswith("(kicad_sch"):
            raw += read_sch(text)
        elif name.lower().endswith(".kicad_sch"):
            raise BadFile(f"{name} is not a KiCad 6 or newer schematic.")
        elif name.lower().endswith((".kicad_pcb", ".kicad_pro", ".zip")):
            raise BadFile("Upload the .kicad_sch file or a BOM saved as .csv.")
        else:
            raw += read_csv(text)
    groups, seen = {}, set()
    for refs, value, fp, lib in raw:
        refs = [r for r in refs if r not in seen]
        seen.update(refs)
        if not refs:
            continue
        ln = make_line(refs, value, fp, lib)
        same = ln["value"] if ln["value"] is not None else ln["text"].lower()
        key = (ln["kind"], same, str(sorted(ln["specs"].items())), ln["footprint"])
        if key in groups:
            g = groups[key]
            g["refs"] = sorted(g["refs"] + ln["refs"], key=ref_key)
            g["qty"] = len(g["refs"])
        else:
            groups[key] = ln
    if not groups:
        raise BadFile("The file has no parts in it.")
    return sorted(groups.values(), key=lambda g: ref_key(g["refs"][0]))
