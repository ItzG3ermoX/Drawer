"""Reads part descriptions, compares them and works out what covers a BOM line."""
import bisect
import math
import re

from . import catalog

KINDS = ["resistor", "pot", "capacitor", "inductor", "transistor", "diode", "ic", "crystal", "fuse", "switch",
         "relay", "connector", "sound", "sensor", "display", "power", "module", "radio", "hardware", "other"]
VALUED = ("resistor", "capacitor", "inductor", "crystal", "pot")

# --- values -----------------------------------------------------------------

MULT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "": 1.0, "R": 1.0,
        "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}


def clean(text):
    """One spelling for micro, ohm and the decimal comma."""
    text = str(text or "")
    text = text.replace("\u00b5", "u").replace("\u03bc", "u")
    text = text.replace("\u2126", "\u03a9")
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)
    return re.sub(r"\s+", " ", text).strip()


def _num(a, mult, b=None):
    return float(a + ("." + b if b else "")) * MULT[mult]


R_TOKEN = re.compile(r"^(\d+(?:\.\d+)?)(R|k|K|M|G|m)?(\d+)?(?:\u03a9|ohms?|Ohms?|OHMS?)?$")
C_TOKEN = re.compile(r"^(\d+(?:\.\d+)?)(p|n|u|m)(\d+)?[fF]?$")
L_TOKEN = re.compile(r"^(\d+(?:\.\d+)?)(p|n|u|m)?(\d+)?(H|h)?$")
F_TOKEN = re.compile(r"^(\d+(?:\.\d+)?)([kM]?)(?:Hz|hz|HZ)?$")


def _join_units(text):
    """'4.7 uF' -> '4.7uF', '10 k ohm' -> '10kohm', so a value is one token."""
    text = re.sub(r"(\d)\s+([kKM])\s*(\u03a9|ohms?\b)", r"\1\2\3", text, flags=re.I)
    text = re.sub(r"(\d)\s+(\u03a9|ohms?\b)", r"\1\2", text, flags=re.I)
    text = re.sub(r"(\d)\s+([pnum]?[FH])\b", r"\1\2", text)
    text = re.sub(r"(\d)\s+([kM]Hz)\b", r"\1\2", text)
    return text


def value_of(kind, text):
    """SI value from a BOM value such as '4k7', '100nF/50V' or '12 MHz'."""
    for tok in re.split(r"[ /;]+", _join_units(clean(text))):
        v = _token_value(kind, tok, loose=True)
        if v is not None:
            return v
    return None


def _token_value(kind, tok, loose=False):
    if kind in ("resistor", "pot"):
        m = R_TOKEN.match(tok)
        if m and (m[2] or loose or not tok[-1].isdigit()):
            if m[3] and not m[2]:
                return None
            return _num(m[1], m[2] or "", m[3])
    elif kind == "capacitor":
        m = C_TOKEN.match(tok)
        if m:
            return _num(m[1], m[2], m[3])
        m = re.match(r"^(\d+(?:\.\d+)?)F$", tok)
        if m:
            return float(m[1])
        if re.match(r"^\d{2}[0-7]$", tok) and loose:      # 104 = 100 nF
            return float(tok[:2]) * 10 ** int(tok[2]) * 1e-12
    elif kind == "inductor":
        m = L_TOKEN.match(tok)
        if m and (m[2] or m[4]):
            return _num(m[1], m[2] or "", m[3])
    elif kind == "crystal":
        m = F_TOKEN.match(tok)
        if m and (m[2] or tok.lower().endswith("hz")):
            return float(m[1]) * MULT[m[2]]
    return None


def fmt(kind, v):
    """SI value back to the way people write it."""
    if v is None:
        return ""
    unit = {"resistor": "\u03a9", "pot": "\u03a9", "capacitor": "F",
            "inductor": "H", "crystal": "Hz"}.get(kind, "")
    if v == 0:
        return "0 " + unit
    steps = [(1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "\u00b5"),
             (1e-9, "n"), (1e-12, "p")]
    if kind == "capacitor":                               # nobody writes 1 mF
        steps = [(1e-6, "\u00b5"), (1e-9, "n"), (1e-12, "p")]
    if kind in ("resistor", "pot"):
        steps = steps[:3]
    for size, pre in steps:
        if v >= size * 0.99999:
            break
    n = f"{v / size:.7g}" if kind == "crystal" else f"{v / size:.4g}"
    if "e" in n:
        n = str(round(float(n)))
    return f"{n} {pre}{unit}"


# --- what we know about common parts ---------------------------------------
# type: (tech, volts, amps, pins, package). Pins are read with the flat or
# printed side facing you and the legs down. None = differs between makers.

_T = {}


def _t(names, tech, v, a, pins, pkg="TO-92", rf=False):
    for n in names.split():
        _T[n] = dict(tech=tech, v=v, a=a, pins=pins, pkg=pkg, rf=rf)


_t("BC546", "NPN", 65, .1, "CBE")
_t("BC547 BC550", "NPN", 45, .1, "CBE")
_t("BC237", "NPN", 45, .1, "CBE")
_t("BC307", "PNP", 45, .1, "CBE")
_t("BC548 BC549", "NPN", 30, .1, "CBE")
_t("BC556", "PNP", 65, .1, "CBE")
_t("BC557 BC560", "PNP", 45, .1, "CBE")
_t("BC558 BC559", "PNP", 30, .1, "CBE")
_t("BC337", "NPN", 45, .8, "CBE")
_t("BC338", "NPN", 25, .8, "CBE")
_t("BC327", "PNP", 45, .8, "CBE")
_t("BC328", "PNP", 25, .8, "CBE")
_t("2N3904", "NPN", 40, .2, "EBC")
_t("2N3906", "PNP", 40, .2, "EBC")
_t("2N2222 2N2222A", "NPN", 40, .6, None)
_t("PN2222 PN2222A", "NPN", 40, .6, "EBC")
_t("P2N2222A", "NPN", 40, .6, "CBE")
_t("2N2907 2N2907A", "PNP", 60, .6, None)
_t("PN2907A", "PNP", 60, .6, "EBC")
_t("2N4401", "NPN", 40, .6, "EBC")
_t("2N4403", "PNP", 40, .6, "EBC")
_t("2N5551", "NPN", 160, .6, "EBC")
_t("2N5401", "PNP", 150, .6, "EBC")
_t("S8050", "NPN", 25, .5, "EBC")
_t("S8550", "PNP", 25, .5, "EBC")
_t("SS8050", "NPN", 25, 1.5, "EBC")
_t("SS8550", "PNP", 25, 1.5, "EBC")
_t("S9013", "NPN", 25, .5, "EBC")
_t("S9012", "PNP", 25, .5, "EBC")
_t("S9014", "NPN", 45, .1, "EBC")
_t("S9015", "PNP", 45, .1, "EBC")
_t("S9018", "NPN", 15, .05, "EBC", rf=True)
_t("2SC1815", "NPN", 50, .15, "ECB")
_t("2SA1015", "PNP", 50, .15, "ECB")
_t("2SC945", "NPN", 50, .1, "ECB")
_t("H945", "NPN", 50, .15, None)
_t("MPSA42", "NPN", 300, .5, "EBC")
_t("MPSA92", "PNP", 300, .5, "EBC")
_t("BD135", "NPN", 45, 1.5, "ECB", "TO-126")
_t("BD136", "PNP", 45, 1.5, "ECB", "TO-126")
_t("BD137", "NPN", 60, 1.5, "ECB", "TO-126")
_t("BD138", "PNP", 60, 1.5, "ECB", "TO-126")
_t("BD139", "NPN", 80, 1.5, "ECB", "TO-126")
_t("BD140", "PNP", 80, 1.5, "ECB", "TO-126")
_t("TIP31C", "NPN", 100, 3, "BCE", "TO-220")
_t("TIP32C", "PNP", 100, 3, "BCE", "TO-220")
_t("TIP41C", "NPN", 100, 6, "BCE", "TO-220")
_t("TIP42C", "PNP", 100, 6, "BCE", "TO-220")
_t("TIP120", "NPN darlington", 60, 5, "BCE", "TO-220")
_t("TIP122", "NPN darlington", 100, 5, "BCE", "TO-220")
_t("TIP127", "PNP darlington", 100, 5, "BCE", "TO-220")
_t("2N7000", "N-MOSFET", 60, .2, "SGD")
_t("BS170", "N-MOSFET", 60, .5, "DGS")
_t("IRLZ44N", "N-MOSFET", 55, 47, "GDS", "TO-220")
_t("IRFZ44N", "N-MOSFET", 55, 49, "GDS", "TO-220")
_t("IRF540N", "N-MOSFET", 100, 33, "GDS", "TO-220")
_t("IRF9540N", "P-MOSFET", 100, 23, "GDS", "TO-220")
_t("BC846", "NPN", 65, .1, "BEC", "SOT-23")
_t("BC847 BC850", "NPN", 45, .1, "BEC", "SOT-23")
_t("BC848 BC849", "NPN", 30, .1, "BEC", "SOT-23")
_t("BC857 BC860", "PNP", 45, .1, "BEC", "SOT-23")
_t("BC817", "NPN", 45, .5, "BEC", "SOT-23")
_t("BC807", "PNP", 45, .5, "BEC", "SOT-23")
_t("MMBT3904", "NPN", 40, .2, "BEC", "SOT-23")
_t("MMBT3906", "PNP", 40, .2, "BEC", "SOT-23")
_t("MMBT2222A", "NPN", 40, .6, "BEC", "SOT-23")
_t("2N7002", "N-MOSFET", 60, .115, "GSD", "SOT-23")
_t("AO3400", "N-MOSFET", 30, 5.7, "GSD", "SOT-23")
_t("AO3401", "P-MOSFET", 30, 4, "GSD", "SOT-23")

GAIN = {"BC54": {"A": (110, 220), "B": (200, 450), "C": (420, 800)},
        "BC55": {"A": (110, 220), "B": (200, 450), "C": (420, 800)},
        "BC84": {"A": (110, 220), "B": (200, 450), "C": (420, 800)},
        "BC85": {"A": (110, 220), "B": (200, 450), "C": (420, 800)},
        "BC33": {"-16": (100, 250), "-25": (160, 400), "-40": (250, 630)},
        "BC32": {"-16": (100, 250), "-25": (160, 400), "-40": (250, 630)}}

_D = {}


def _d(names, tech, v, a):
    for n in names.split():
        _D[n] = dict(tech=tech, v=v, a=a)


_d("1N4148 1N914", "signal", 75, .2)
for _i, _v in enumerate((50, 100, 200, 400, 600, 800, 1000), 1):
    _d(f"1N400{_i}", "rectifier", _v, 1)
_d("1N5400", "rectifier", 50, 3)
_d("1N5401", "rectifier", 100, 3)
_d("1N5402", "rectifier", 200, 3)
_d("1N5404", "rectifier", 400, 3)
_d("1N5406", "rectifier", 600, 3)
_d("1N5407", "rectifier", 800, 3)
_d("1N5408", "rectifier", 1000, 3)
_d("1N5817", "Schottky", 20, 1)
_d("1N5818", "Schottky", 30, 1)
_d("1N5819", "Schottky", 40, 1)
_d("1N5822", "Schottky", 40, 3)
_d("BAT42 BAT43 BAT85", "Schottky", 30, .2)
_d("BAT41", "Schottky", 100, .1)
_d("1N34A", "germanium", 60, .05)
_d("1N60", "germanium", 40, .05)

IC_SAME = [{"NE555", "LM555", "SE555"}, {"LM358", "LM2904"}, {"LM324", "LM2902"},
           {"LM393", "LM2903"}, {"LM339", "LM2901"}, {"LM311", "LM211"},
           {"TL072", "TL082"}, {"TL071", "TL081"},
           {"7805", "LM7805", "L7805", "MC7805", "UA7805"},
           {"7812", "LM7812", "L7812", "MC7812", "UA7812"},
           {"7809", "LM7809", "L7809", "MC7809", "UA7809"}]


def norm_name(name):
    return re.sub(r"[\s_]+", "", str(name or "")).upper()


def split_type(name):
    """'BC547C' -> ('BC547', 'C'); 'BC337-40' -> ('BC337', '-40')."""
    n = norm_name(name)
    if n in _T or n in _D:
        return n, ""
    m = re.match(r"^(BC\d{3})(-\d\d|[ABC])", n)
    if m:
        return m[1], m[2]
    m = re.match(r"^([ABCD])(\d{3,4})[A-Z]?$", n)          # JIS marking: C945
    if m:
        full = f"2S{m[1]}{m[2]}"
        return full, n[len(m[1] + m[2]):]
    m = re.match(r"^(2S[ABCDK]\d+)([A-Z]*)$", n)
    if m:
        return m[1], m[2]
    for k in (len(n) - 1, len(n) - 2, len(n) - 3):
        if k >= 5 and (n[:k] in _T or n[:k] in _D):
            return n[:k], n[k:]
    return n, ""


def transistor_info(name, specs=None):
    base, suffix = split_type(name)
    info = dict(_T.get(base, dict(tech=None, v=None, a=None, pins=None,
                                  pkg=None, rf=False)))
    info["known"] = base in _T
    if not info["tech"]:
        if re.match(r"^2S[CD]\d", base):
            info["tech"] = "NPN"
        elif re.match(r"^2S[AB]\d", base):
            info["tech"] = "PNP"
    for k in ("tech", "v", "a", "pkg"):
        if specs and specs.get(k):
            info[k] = specs[k]
    info.update(base=base, suffix=suffix, gain=GAIN.get(base[:4], {}).get(suffix))
    return info


def diode_info(name, specs=None):
    base, _ = split_type(name)
    info = dict(_D.get(base, dict(tech=None, v=None, a=None)))
    for k in ("tech", "v", "a"):
        if specs and specs.get(k):
            info[k] = specs[k]
    info["base"] = base
    return info


# --- reading a typed line ---------------------------------------------------

WORDS = [
    ("pot", r"\b(pot|potentiometer|potenciometr|trimmer|trimpot|trimr)\b"),
    ("other", r"\b(tuning|variable|lad[i\u00ed]c[i\u00ed]|ferrite|feritov\w*|speaker|reproduktor|"
              r"earphones?|piezo|buzzer|tuner|connector|konektor|switch|vyp[i\u00ed]na[c\u010d]|"
              r"battery|baterie|relay|rel[e\u00e9]|fuse|pojistka|button|tla[c\u010d][i\u00ed]tko|"
              r"transformer|trafo|antenna|ant[e\u00e9]na)\b"),
    ("module", r"\b(module|modul|esp32\S*|esp8266\S*|arduino\S*|nodemcu|raspberry|breakout|board)\b"),
    ("diode", r"\b(diode|dioda|zener\w*|led|schottky)\b"),
    ("transistor", r"\b(transistor|tranzistor|npn|pnp|n-?mosfet|p-?mosfet|mosfet)\b"),
    ("crystal", r"\b(crystal|krystal|xtal|quartz)\b"),
    ("inductor", r"\b(inductor|coil|choke|c[i\u00ed]vka|tlumivka)\b"),
    ("capacitor", r"\b(capacitor|cap|kondenz[a\u00e1]tor|electrolytic|elyt|elektrolyt\w*|ceramic|"
                  r"keramick\w*|tantalum|tantal|foil|f[o\u00f3]liov\w*|mkt|mkp)\b"),
    ("resistor", r"\b(resistor|rezistor|odpor)\b"),
    ("ic", r"\b(ic|chip|[c\u010d]ip|op-?amp|regulator|stabiliz[a\u00e1]tor)\b"),
]
TRANSISTOR_RE = re.compile(
    r"^(BC\d{3}|BD\d{3}|BF\d{3}|BS170|2N\d{4}|P2N\d{4}|PN\d{4}|2S[ABCDKJ]\d+|MPSA?\d+|"
    r"S[89]0\d\d|SS8[05]50|TIP\d+|IRF?L?Z?\d+|IRL\w*\d+|MMBT\w+|AO3\d{3}|[ABCD]\d{3,4}[A-Z]?$)", re.I)
DIODE_RE = re.compile(r"^(1N\d{2,4}|BAT\d+|BA[SV]\d+|BZX\w+|AA\d{3}|OA\d+|SS\d{2}$|UF\d{4})", re.I)
IC_RE = re.compile(r"^([A-Z]{1,5}\d{2,}[A-Z0-9-]*|\d{2}[A-Z]{1,4}\d{2,}[A-Z0-9-]*|78[LM]?\d\d|79\d\d|40\d\d)$", re.I)
PKG_RE = re.compile(r"\b(TO-?\d{2,3}|SOT-?\d{2,3}|SOIC-?\d*|DIP-?\d*|TSSOP-?\d*|SMD|THT|"
                    r"0402|0603|0805|1206|DO-?\d{2,3})\b", re.I)


def _take(rx, text, flags=0):
    m = re.search(rx, text, flags)
    if not m:
        return None, text
    return m, (text[:m.start()] + " " + text[m.end():]).strip()


def parse_part(text, force=None):
    """'BC547C hFE 507 x3 @drawer 2' -> everything we can tell about it."""
    raw = clean(text)
    rest, qty, loc = raw, None, ""
    m = re.search(r"(?:^|\s)@\s*(.+)$", rest)
    if m:
        loc, rest = m[1].strip(), rest[:m.start()].strip()
        q, loc2 = _take(r"(?:^|\s)[x\u00d7]\s?(\d+)$", loc, re.I)
        if q:
            qty, loc = int(q[1]), loc2
    if qty is None:
        for rx in (r"(?:^|\s)[x\u00d7]\s?(\d+)(?=\s|$)", r"(?:^|\s)(\d+)\s?(?:x|\u00d7|ks|pcs)(?=\s|$)"):
            q, r2 = _take(rx, rest, re.I)
            if q:
                qty, rest = int(q[1]), r2
                break
    desc = re.sub(r"\s+", " ", rest).strip()
    part = read_desc(desc, force)
    part.update(qty=qty, location=loc)
    return part


def read_desc(desc, force=None):
    """`force` is a type the person picked instead of the one worked out."""
    desc = clean(desc)
    specs, work = {}, _join_units(desc)

    m, work = _take(r"\bhfe\s*[:=]?\s*(\d+)", work, re.I)
    if m:
        specs["hfe"] = int(m[1])
    m, work = _take(r"(\d+(?:\.\d+)?)\s?%", work)
    if m:
        specs["tol"] = float(m[1])
    m, work = _take(r"(?<![\w.])(?:(\d+)/(\d+)|(\d+(?:\.\d+)?))\s?(m?)W\b", work)
    if m:
        w = int(m[1]) / max(1, int(m[2])) if m[1] else float(m[3])
        specs["w"] = round(w * (1e-3 if m[4] else 1), 4)
    zen = re.search(r"(?<![\w.])(\d+)V(\d)\b", work)
    if zen:
        specs["v"] = float(f"{zen[1]}.{zen[2]}")
    else:
        m, work = _take(r"(?<![\w.])(\d+(?:\.\d+)?)\s?V\b", work)
        if m:
            specs["v"] = float(m[1])
    m, work = _take(r"(?<![\w.-])(\d+(?:\.\d+)?)\s?([mu]?)A\b", work)
    if m:
        specs["a"] = float(m[1]) * MULT[m[2]]
    m = PKG_RE.search(work)
    if m:
        p = m[1].upper()
        specs["pkg"] = re.sub(r"^(TO|SOT|DO)-?(\d)", r"\1-\2", p)
    low = work.lower()
    if re.search(r"\b(electrolytic|elyt|elektrolyt\w*|tantalum|tantal|polari[sz]ed)\b", low):
        specs["polar"] = True
    elif re.search(r"\b(ceramic|keramick\w*|foil|f[o\u00f3]liov\w*|mkt|mkp|non-?polar\w*)\b", low):
        specs["polar"] = False
    for word, tech in (("n-?mosfet", "N-MOSFET"), ("p-?mosfet", "P-MOSFET"), ("npn", "NPN"),
                       ("pnp", "PNP"), ("schottky", "Schottky"), ("zener", "Zener"),
                       (r"zenerov\w*", "Zener"), ("led", "LED"), ("germanium", "germanium")):
        if re.search(rf"\b{word}\b", low):
            specs["tech"] = tech
            break

    kind = None
    for k, rx in WORDS:
        if re.search(rx, low):
            kind = k
            break

    named = force or catalog.from_words(work)
    if named and (force or named not in catalog.BROAD or kind in (None, "other")):
        kind = catalog.TYPES[named]["kind"]
    if force:
        specs["type"] = force

    # "680k (670k)" is a 680k part in a bag or compartment marked 670k
    m, unmarked = _take(r"\(\s*([^()\s]+)\s*\)", work)
    if m and not PKG_RE.fullmatch(m[1]):
        work = unmarked
    toks = [t for t in re.split(r"[ ;]+", work) if t]
    value = None
    name = None
    if kind in (None, "transistor", "diode", "ic", "other"):
        for t in toks:
            if kind in (None, "diode") and DIODE_RE.match(t):
                kind, name = "diode", t.upper()
            elif kind in (None, "transistor") and TRANSISTOR_RE.match(t):
                kind, name = "transistor", t.upper()
            else:
                continue
            break
    if kind is None:
        for t in toks:
            for k, needs in (("crystal", "hz"), ("inductor", "h"), ("capacitor", None), ("resistor", None)):
                if needs and not t.lower().endswith(needs):
                    continue
                v = _token_value(k, t)
                if v is not None:
                    kind, value = k, v
                    break
            if kind:
                break
    elif kind in ("resistor", "capacitor", "inductor", "crystal", "pot"):
        plain_toks = [t for t in toks if not PKG_RE.fullmatch(t)]
        for loose in (False, True):                       # "0603 10k" is 10k, not 603 ohm
            value = next((v for v in (_token_value(kind, t, loose) for t in plain_toks) if v is not None), None)
            if value is not None:
                break
    if kind is None:
        for t in toks:
            if IC_RE.match(t) and not PKG_RE.fullmatch(t):
                kind, name = "ic", t.upper()
                break
    if kind == "ic" and not name:
        name = next((t.upper() for t in toks if IC_RE.match(t)), None)
    if kind is None:
        kind = "other"

    if not name and kind in ("transistor", "diode", "ic", "sensor"):    # "H945 NPN 50V" is called H945
        name = next((t.upper() for t in toks if re.match(r"^[A-Za-z]{1,5}-?\d{2,}[A-Za-z0-9-]*$", t)
                     and not PKG_RE.fullmatch(t)), None)
    if named == "tuning_cap":                             # several sections, each with its own range
        value = None
    if kind in ("resistor", "capacitor", "inductor", "crystal") and value is not None:
        name = fmt(kind, value)
        marked = _token_value(kind, m[1]) if m else None
        if marked and fmt(kind, marked) != name:
            name += f" ({fmt(kind, marked)})"
    if not name:
        name = desc
    if kind == "capacitor" and "polar" not in specs and value and value < 1e-7:
        specs["polar"] = False
    return dict(kind=kind, name=name, value=value, specs=specs, desc=desc)


def type_of(part):
    """The part's type: picked by hand, named in its text, or known from its number."""
    s, k = part["specs"], part["kind"]
    if s.get("type") in catalog.TYPES:
        return s["type"]
    named = catalog.from_words(part.get("desc") or part.get("text") or "")
    if named and named not in catalog.BROAD:
        return named
    name = part.get("name") or part.get("text") or ""
    if k in ("transistor", "diode", "ic", "other", "module", "sensor"):
        number = catalog.from_number(name)
        if number:
            return number
    if k in ("transistor", "diode"):
        tech = (transistor_info if k == "transistor" else diode_info)(name, s)["tech"]
        if tech in catalog.TECH:
            return catalog.TECH[tech]
    if k == "capacitor" and s.get("polar"):
        return "electrolytic_cap"
    return named or catalog.USUAL.get(k, "other")


def place(part):
    """Fills in type and group. Parts saved before types existed get them here."""
    part["type"] = type_of(part)
    if part["kind"] in ("other", "ic", "hardware") or part["specs"].get("type"):    # DHT22 is a sensor, BT136 a triac
        part["kind"] = catalog.TYPES[part["type"]]["kind"]
    return part


def describe(part):
    """Short plain line under the part's name."""
    s, k, out = part["specs"], part["kind"], []
    kind_name = catalog.TYPES[part.get("type") or type_of(part)]["name"]
    if k not in VALUED + ("transistor", "diode"):
        said = catalog.plain(part["name"])
        return "" if catalog.plain(kind_name) in said else kind_name
    if k == "transistor" and transistor_info(part["name"], s)["tech"] is None or \
            k in ("capacitor", "inductor", "pot", "crystal", "diode", "resistor") and part["value"] is None:
        if catalog.plain(kind_name) not in catalog.plain(part["name"]):
            out.append(kind_name)
    if k == "transistor":
        i = transistor_info(part["name"], s)
        if i["tech"]:
            out.append(i["tech"])
        if i["v"]:
            out.append(f"{i['v']:g} V")
        if i["a"]:
            out.append(amps(i["a"]))
        if s.get("hfe"):
            out.append(f"hFE {s['hfe']}")
    elif k == "diode":
        i = diode_info(part["name"], s)
        if i["v"]:
            out.append(f"{i['v']:g} V")
        if i["a"]:
            out.append(amps(i["a"]))
    else:
        t = part.get("type") or type_of(part)
        if part["value"] is not None and t != catalog.USUAL.get(k) and k != "pot":
            out.append(kind_name)
        elif k == "capacitor" and "polar" in s:
            out.append("electrolytic" if s["polar"] else "non-polarised")
        if s.get("v"):
            out.append(f"{s['v']:g} V")
        if s.get("a"):
            out.append(amps(s["a"]))
        if s.get("w"):
            out.append(f"{s['w']:g} W")
        if s.get("tol"):
            out.append(f"{s['tol']:g} %")
    if s.get("pkg"):
        out.append(s["pkg"])
    return ", ".join(out)


def amps(a):
    return f"{a:g} A" if a >= 1 else f"{a * 1000:g} mA"


# --- comparing --------------------------------------------------------------

def mount(pkg_or_footprint):
    t = str(pkg_or_footprint or "")
    if re.search(r"SMD|SOT-?\d|SOIC|TSSOP|QFN|QFP|SOD-?\d|(^|[_ :])(0402|0603|0805|1206|1210)", t, re.I):
        return "smd"
    if re.search(r"THT|Axial|Radial|_Disc|TO-?92|TO-?126|TO-?220|DIP|DO-?\d", t, re.I):
        return "tht"
    return None


class Hit:
    """One way to cover one piece of a BOM line."""

    def __init__(self, parts, exact, score, notes, how=""):
        self.parts, self.exact, self.score = parts, exact, score
        self.notes, self.how = [n for n in notes if n], how


def pct(have, want):
    d = (have / want - 1) * 100
    return f"{d:+.1f} %" if abs(d) < 9.95 else f"{d:+.0f} %"


def single_hits(line, stock):
    out = []
    for p in stock:
        h = compare(line, p)
        if not h:
            continue
        a, b = mount(line.get("footprint")), mount(p["specs"].get("pkg")
                                                   or (p["kind"] == "transistor"
                                                       and transistor_info(p["name"])["pkg"]))
        if a and b and a != b:
            h.exact = False
            h.score += 30
            h.notes.append("yours is SMD, the board has holes" if b == "smd"
                           else "yours has legs, the board has SMD pads")
        if p.get("board_id"):
            h.score += 1.5
        out.append(h)
    return sorted(out, key=lambda h: (not h.exact, h.score))


def compare(line, p):
    kind = line["kind"]
    if kind in ("resistor", "capacitor", "inductor", "crystal", "pot"):
        if p["kind"] != kind or line["value"] is None or p["value"] is None:
            return None
        return _compare_value(line, p)
    if kind == "transistor":
        return _compare_transistor(line, p) if p["kind"] == kind else None
    if kind == "diode":
        return _compare_diode(line, p) if p["kind"] == kind else None
    if kind == "ic" and p["kind"] in ("ic", "module", "sensor"):
        return _compare_ic(line, p)
    return _compare_words(line, p) or _compare_type(line, p)


def _compare_value(line, p):
    kind, want, have = line["kind"], line["value"], p["value"]
    if p.get("type") in ("tuning_cap", "trimmer_cap"):
        return None                                       # adjustable, not a stand-in for a fixed one
    if want <= 0 or have <= 0:
        return Hit([p], True, 0, []) if want == have else None
    err, notes = abs(have / want - 1), []
    need_v, got_v = line["specs"].get("v"), p["specs"].get("v")
    if kind == "capacitor":
        if need_v and got_v and got_v < need_v:
            return None
        if need_v and not got_v:
            notes.append(f"needs {need_v:g} V, rating of yours is not noted")
    wants_polar, polar = line["specs"].get("polar"), p["specs"].get("polar")
    swap_ok = True
    if kind == "capacitor":
        if polar and wants_polar is False:
            swap_ok = False
            notes.append("yours is polarised, watch the direction")
        elif polar is False and wants_polar:
            notes.append("non-polarised works here, either way round")
    if kind == "resistor" and line["specs"].get("w") and p["specs"].get("w", 9e9) < line["specs"]["w"]:
        swap_ok = False
        notes.append(f"only {p['specs']['w']:g} W, needs {line['specs']['w']:g} W")
    if err < (1e-5 if kind == "crystal" else 0.006):
        return Hit([p], swap_ok, 0 if swap_ok else 8, notes)
    if kind == "crystal":
        return None
    d = pct(have, want)
    if kind in ("resistor", "inductor") and err <= 0.101:
        return Hit([p], False, err * 100 + 1, [f"{d}, fine unless it sets a frequency or timing"] + notes)
    if kind == "pot" and 0.45 <= have / want <= 2.2:
        return Hit([p], False, err * 10 + 5, [f"{d}, fine as a voltage divider"] + notes)
    if kind == "capacitor":
        if err <= 0.21:
            return Hit([p], False, err * 60 + 1, [f"{d}, fine unless it sets a frequency or timing"] + notes)
        if want >= 0.99e-6 and 1 < have / want <= 2.25:
            return Hit([p], False, 14 + err * 10, [f"{d}, fine for smoothing a supply, not for timing"] + notes)
    return None


def pair_hit(line, stock, left):
    """Two parts in series or parallel that make the value."""
    kind, want = line["kind"], line["value"]
    if kind not in ("resistor", "capacitor") or not want:
        return None
    need_v = line["specs"].get("v")
    pool = []
    for p in stock:
        if p["kind"] != kind or not p["value"] or left[p["id"]] < 1:
            continue
        if kind == "capacitor" and need_v and p["specs"].get("v") and p["specs"]["v"] < need_v:
            continue
        a, b = mount(line.get("footprint")), mount(p["specs"].get("pkg"))
        if a and b and a != b:
            continue
        if line["specs"].get("polar") is False and p["specs"].get("polar"):
            continue
        pool.append(p)
    pool.sort(key=lambda p: p["value"])
    vals = [p["value"] for p in pool]
    best = None

    def consider(i, target, add):
        nonlocal best
        k = bisect.bisect_left(vals, target)
        for j in range(max(0, k - 2), min(len(pool), k + 2)):
            if i == j and left[pool[i]["id"]] < 2:
                continue
            a, b = vals[i], vals[j]
            total = a + b if add else a * b / (a + b)
            err = abs(total / want - 1)
            if err > 0.05:
                continue
            score = err * 100 + 4 + sum(1.5 for q in (pool[i], pool[j]) if q.get("board_id"))
            if best is None or score < best.score:
                # resistors add up in series, capacitors in parallel
                how = "series" if add == (kind == "resistor") else "parallel"
                note = "" if err < 0.006 else pct(total, want)
                best = Hit([pool[i], pool[j]], False, score,
                           [f"makes {fmt(kind, total)}" + (f" ({note})" if note else "")], how)

    for i, a in enumerate(vals):
        if a < want:
            consider(i, want - a, True)
        elif a > want and kind == "resistor":
            consider(i, a * want / (a - want), False)
        elif a > want and not pool[i]["specs"].get("polar"):
            consider(i, a * want / (a - want), False)
    return best


def _compare_transistor(line, p):
    w = transistor_info(line["text"], line["specs"])
    h = transistor_info(p["name"], p["specs"])
    hfe, notes = p["specs"].get("hfe"), []
    gain_note = ""
    if w["gain"] and hfe and not w["gain"][0] <= hfe <= w["gain"][1]:
        gain_note = f"yours measured hFE {hfe}, original is {w['gain'][0]} to {w['gain'][1]}"
    if w["base"] == h["base"]:
        if not w["suffix"] or w["suffix"] == h["suffix"]:
            return Hit([p], True, 0, [gain_note])
        return Hit([p], False, 1, [gain_note or "same transistor, other gain group"])
    if not w["tech"] or w["tech"] != h["tech"]:
        return None
    score = 6
    if w["v"] and w["a"]:
        if h["v"] and h["a"]:
            if h["v"] < w["v"] * 0.5 or h["a"] < w["a"] * 0.5 or h["a"] > w["a"] * 15:
                return None
            if h["v"] < w["v"]:
                notes.append(f"takes {h['v']:g} V, original {w['v']:g} V")
                score += 4
            if h["a"] < w["a"]:
                notes.append(f"takes {amps(h['a'])}, original {amps(w['a'])}")
                score += 6
            score += abs(math.log(h["a"] / w["a"])) * 3
        else:
            notes.append("limits of yours are not known, check the datasheet")
            score += 25
    if w["rf"] and not h["rf"]:
        notes.append("original is a radio-frequency type, yours may be too slow")
        score += 15
    if gain_note:
        notes.append(gain_note)
        score += 3
    if w["pins"] and h["pins"]:
        if w["pins"] != h["pins"]:
            score += 3
            rev = " (turn it around)" if w["pins"] == h["pins"][::-1] and h["pkg"] == w["pkg"] else ""
            notes.append(f"legs are {'-'.join(h['pins'])}, original {'-'.join(w['pins'])}{rev}")
    else:
        score += 4
        notes.append("check the legs, the order differs between makers")
    if not notes:
        notes.append("same legs, equal or higher ratings")
    return Hit([p], False, score, notes)


def _compare_diode(line, p):
    w, h = diode_info(line["text"], line["specs"]), diode_info(p["name"], p["specs"])
    if w["base"] == h["base"]:
        return Hit([p], True, 0, [])
    if not w["tech"] or not h["tech"]:
        return None
    if w["tech"] == "Zener" or h["tech"] == "Zener":
        same = w["tech"] == h["tech"] and w["v"] and h["v"] and abs(w["v"] - h["v"]) < 0.06
        return Hit([p], False, 1, ["same Zener voltage, check the power rating"]) if same else None
    if "LED" in (w["tech"], h["tech"]):
        return Hit([p], False, 3, ["check the colour"]) if w["tech"] == h["tech"] else None
    if h["v"] and w["v"] and h["v"] < w["v"] * 0.5 or h["a"] and w["a"] and h["a"] < w["a"]:
        return None
    notes, score = [], 5
    if h["v"] and w["v"] and h["v"] < w["v"]:
        notes.append(f"takes {h['v']:g} V, original {w['v']:g} V")
        score += 5
    if w["tech"] != h["tech"]:
        ok = {("rectifier", "Schottky"): "Schottky, lower voltage drop",
              ("signal", "Schottky"): "Schottky, lower drop but leaks more",
              ("germanium", "Schottky"): "Schottky, the usual stand-in for germanium",
              ("Schottky", "germanium"): "germanium, small currents only"}
        if (w["tech"], h["tech"]) not in ok:
            return None
        notes.append(ok[(w["tech"], h["tech"])])
        score += 6
    elif not notes:
        notes.append("same type, equal or higher rating")
    return Hit([p], False, score, notes)


def _compare_ic(line, p):
    a, b = norm_name(line["text"]), norm_name(p["name"])
    if len(a) < 3 or len(b) < 3:
        return None
    if a == b:
        return Hit([p], True, 0, [])
    base = lambda n: re.sub(r"(?<=\d)[A-Z]{1,4}(-.*)?$", "", n)
    if base(a) == base(b) and any(c.isdigit() for c in base(a)):
        return Hit([p], False, 2, ["same chip, other suffix: check the package and voltage"])
    for g in IC_SAME:
        if base(a) in g and base(b) in g:
            return Hit([p], False, 3, ["equivalent chip, same pins"])
    return None


def _compare_words(line, p):
    words = lambda t: {w for w in re.split(r"[^a-z0-9\u00c0-\u024f]+", t.lower()) if len(w) >= 3}
    a, b = words(line["text"]), words(p["desc"] + " " + p["name"])
    if line["kind"] in TYPE_NOTE and a and a <= words(catalog.TYPES[type_of(line)]["name"] + " " +
                                                     " ".join(catalog.TYPES[type_of(line)]["words"])):
        return None                                       # says "Speaker" and no more, so compare the type
    if a and a <= b:
        return Hit([p], True, 0, [])
    return None


TYPE_NOTE = {"switch": "same kind of switch, check the size and legs", "fuse": "same kind, check the current rating",
             "relay": "same kind, check the coil voltage and legs", "connector": "same kind, check the number of pins",
             "sound": "same kind, check the impedance and size", "display": "same kind, check how it is driven",
             "sensor": "same kind of sensor, it may be wired and read differently",
             "power": "same kind, check the voltage and current"}


def _compare_type(line, p):
    """Fuses, switches and the like: the same type of part, when the text differs."""
    if line["specs"].get("type") in ("tuning_cap", "trimmer_cap"):
        return Hit([p], False, 5, ["same kind, check its range"]) if p.get("type") == line["specs"]["type"] else None
    if line["kind"] not in TYPE_NOTE or p["kind"] != line["kind"]:
        return None
    a, b = type_of(line), p.get("type") or type_of(p)
    broad = catalog.USUAL.get(line["kind"])
    if a != b and not (line["kind"] == "switch" and a == broad and b not in ("keypad", "encoder", "joystick")):
        return None
    if a == b == broad and line["kind"] == "connector":
        return None
    for key in ("a", "v"):
        w, h = line["specs"].get(key), p["specs"].get(key)
        if line["kind"] == "fuse" and key == "a" and w and h:
            return Hit([p], True, 0, []) if abs(w / h - 1) < 0.01 else None
        if line["kind"] in ("relay", "power") and key == "v" and w and h and abs(w / h - 1) > 0.05:
            return None
    pins = [re.search(r"(\d+)x(\d+)", x.get("text") or x.get("desc") or "") for x in (line, p)]
    if line["kind"] == "connector" and all(pins) and pins[0].groups() != tuple(str(int(g)).zfill(len(w)) for g, w in
                                                                              zip(pins[1].groups(), pins[0].groups())):
        return None
    return Hit([p], False, 5, [TYPE_NOTE[line["kind"]]])


# --- covering a whole BOM ---------------------------------------------------

UNSET = re.compile(r"^(~|\?|r|c|l|d|q|u|j|k|sw|r_.*|c_.*|l_.*|d_.*|q_.*|value|tbd|)$", re.I)


def is_unset(line):
    if line["kind"] in ("resistor", "capacitor", "inductor", "crystal"):
        return line["value"] is None and bool(UNSET.match(line["text"].strip()) or
                                              not re.search(r"\d", line["text"]))
    return bool(UNSET.match(line["text"].strip()))


def cover(lines, stock):
    """Share the stock out over the lines. Exact matches go first, so a
    substitute never takes a part that another line needs exactly."""
    left = {p["id"]: math.inf if p["qty"] is None else p["qty"] for p in stock}
    res = []
    for ln in lines:
        res.append(dict(line=ln, need=ln["qty"], uses=[], status=None))
    todo = []
    for r in res:
        ov = r["line"].get("override")
        if ov in ("have", "skip"):
            r["status"], r["need"] = ov, 0
        elif is_unset(r["line"]) and not r["line"]["specs"].get("type"):
            r["status"] = "unset"
        else:
            r["hits"] = single_hits(r["line"], stock)
            todo.append(r)

    def use(r, hit):
        per = {}
        for p in hit.parts:
            per[p["id"]] = per.get(p["id"], 0) + 1
        n = min([r["need"]] + [left[i] // k if left[i] != math.inf else math.inf for i, k in per.items()])
        n = int(n)
        if n < 1:
            return
        for i, k in per.items():
            left[i] -= n * k
        r["need"] -= n
        r["uses"].append(dict(n=n, exact=hit.exact, how=hit.how, notes=hit.notes,
                              parts=[p["id"] for p in hit.parts]))

    for r in todo:
        for h in r["hits"]:
            if h.exact and r["need"]:
                use(r, h)
    for r in todo:
        for h in r["hits"]:
            if h.exact or not r["need"]:
                continue
            pair = pair_hit(r["line"], stock, left) if h.score > 6 else None
            if pair and pair.score < h.score:
                use(r, pair)
            if r["need"]:
                use(r, h)
        while r["need"]:
            pair = pair_hit(r["line"], stock, left)
            before = r["need"]
            if pair:
                use(r, pair)
            if r["need"] == before:
                break
    for r in todo:
        if r["need"] == 0:
            r["status"] = "have" if all(u["exact"] for u in r["uses"]) else "sub"
        else:
            r["status"] = "short" if r["uses"] else "missing"
        r.pop("hits", None)
    return res, left
