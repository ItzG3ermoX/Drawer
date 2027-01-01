"""Reads the parts out of a pasted shop order, invoice or cart."""
import re

from . import catalog, engine

MONEY = r"(?:K\u010d|Kc|CZK|EUR|\u20ac|USD|\$|PLN|z\u0142|HUF|Ft)"
AMOUNT = r"-?\d{1,3}(?:[ .\u202f]\d{3})*(?:[.,]\d{1,4})?|-?\d+(?:[.,]\d{1,4})?"
PRICE = re.compile(rf"(?:{MONEY}\s*(?:{AMOUNT})(?![\w])|(?<![\w.,])(?:{AMOUNT})\s*(?:{MONEY}(?!\w)|,-))(?:\s*/\s*\w+)?")
UNIT = r"(?:ks|kus(?:y|\u016f|u)?|pcs?|pieces?|stk|szt|balen\u00ed|bal)"
QTY = re.compile(rf"(?<![\w.,+-])(\d{{1,5}})\s*{UNIT}(?![\w])\.?", re.I)
QTY_WORD = re.compile(r"(?:mno\u017estv\u00ed|po\u010det(?:\s+kus\u016f)?|quantity|qty|menge)\s*[:=]?\s*(\d{1,5})(?!\w)", re.I)
QTY_FRONT = re.compile(r"^\s*(\d{1,4})\s*[x\u00d7]\s+(?=\D)", re.I)
QTY_BACK = re.compile(r"\s[x\u00d7]\s?(\d{1,4})\s*$", re.I)
CODE = re.compile(r"^(?:[A-Z]{1,4}[-_]?)?\d{5,14}[A-Z]{0,2}$", re.I)
CODE_IN = re.compile(r"\bLA\d{6}[A-Z]?\b")
NOISE = re.compile(
    r"\b(doprav\w*|dopravne|postovn\w*|baln\w*|platb\w*|dobirk\w*|celkem|mezisoucet|soucet|dph|vat|slev\w*|kupon\w*|zaokrouhl\w*|"
    r"total|subtotal|shipping|delivery|payment|discount|zasilkovn\w*|packeta|ppl|dpd|gls|balikovn\w*|ceska posta|faktur\w*|invoice|"
    r"objednavk\w*|order|datum|date|adres\w*|address|telefon\w*|phone|e-?mail|dekujeme|thank you|dobry den|vazeny|http\S*|www\S*|"
    r"k uhrade|zaruka|skladem|in stock|recyklac\w*|ico|dic|iban|variabilni|rekapitulac\w*|osobni odber|odberne)\b")
HEADER = re.compile(r"\b(nazev|polozk\w*|produkt|zbozi|popis|mnozstvi|cena|kusu|jednotk\w*|product|item|name|description|quantity|price|unit)\b")
LABEL = re.compile(r"^\s*(?:k\u00f3d|kod|code|sku|ean|kat|obj|v\u00fdrobce|vyrobce|zna\u010dka|manufacturer|dostupnost)\b[^:]{0,20}:", re.I)


def _cells(line):
    parts = re.split(r"\t+|\s{3,}|\s*\|\s*", line)
    if len(parts) < 3 and line.count(";") >= 2:
        parts = line.split(";")
    return [c.strip(" \"'") for c in parts if c.strip(" \"'")]


def _qty(text):
    for rx in (QTY_WORD, QTY):
        m = None
        for m in rx.finditer(text):
            pass
        if m:
            return int(m[1]), (text[:m.start()] + " " + text[m.end():])
    for rx in (QTY_FRONT, QTY_BACK):
        m = rx.search(text)
        if m:
            return int(m[1]), text[:m.start()] + " " + text[m.end():]
    return None, text


def _letters(t):
    return len(re.findall(r"[^\W\d_]", t))


def _tidy(t):
    t = CODE_IN.sub(" ", PRICE.sub(" ", t))
    t = re.sub(r"\(\s*\)|\[\s*\]", " ", t)
    return re.sub(r"\s+", " ", t).strip(" ,;:-\u2013*\u2022.()")


def _line(line):
    """One line -> (name or None, count or None, whether the count stood inside the name)."""
    cells = _cells(line)
    money = any(PRICE.search(c) for c in cells)
    name, qty, inside = None, None, False
    for c in cells:
        bare = PRICE.sub(" ", c).strip()
        if not bare or CODE.match(bare) or LABEL.match(bare):
            continue
        q, rest = _qty(" " + bare + " ")
        if q is not None and _letters(rest) < 2:
            qty, inside = q, False                        # a cell of its own
        elif re.fullmatch(r"\d{1,4}(?:[.,]0+)?", bare) and len(cells) >= 3 and money:
            qty, inside = int(float(bare.replace(",", "."))), False
        elif _letters(bare) >= 2 and (name is None or len(bare) > len(name)):
            name = bare
    if name:
        q, rest = _qty(name)
        if qty is None and q is not None:
            qty, inside, name = q, True, rest
            pack, rest = _qty(name)                       # "10 ks ... 2 ks": a pack of ten, twice
            if pack:
                qty, inside, name = qty * pack, False, rest
        elif qty is not None and q is not None:
            qty, name = qty * q, rest
        name = _tidy(name)
        if _letters(name) < 2:
            name = None
    return name, qty, inside


def read(text):
    rows, open_names, last = [], [], None
    lines = [x.replace("\u00a0", " ").replace("\u202f", " ").rstrip() for x in str(text).splitlines()]
    any_qty = any(_line(x)[1] is not None for x in lines if x.strip())

    def close(qty, inside=False):
        nonlocal last, open_names
        if open_names:
            known = [n for n in open_names if engine.type_of(engine.read_desc(n)) != "other"]
            name = known[0] if known else open_names[-1]
            last = dict(desc=name[:200], qty=qty, inside=inside)
            rows.append(last)
        open_names = []

    for line in lines:
        flat = catalog.plain(line)
        if not flat:
            continue
        name, qty, inside = _line(line)
        noisy = NOISE.search(flat) or (HEADER.search(flat) and not re.search(r"\d", flat))
        if noisy and (not name or engine.type_of(engine.read_desc(name)) == "other"):
            if NOISE.search(flat):
                open_names, last = [], None
            continue
        if name and qty is not None:
            open_names = [name]
            close(qty, inside)
        elif name:
            if any_qty:
                open_names.append(name)
            else:
                open_names = [name]
                close(None)
        elif qty is not None:
            if open_names:
                close(qty)
            elif last and last["inside"]:                 # "Resistor 220R 10ks" and then "2 ks" below
                last.update(qty=last["qty"] * qty, inside=False)
    out = []
    for r in rows[:300]:
        p = engine.place(engine.read_desc(r["desc"]))
        kit = bool(re.search(r"\b(sada|set|kit|sortiment|mix)\b", catalog.plain(r["desc"])))
        out.append(dict(desc=p["desc"], qty=r["qty"] if r["qty"] is not None else 1, name=p["name"], type=p["type"],
                        kind=p["kind"], about=engine.describe(p), use=not kit,
                        note="A set. Add what is in it one by one." if kit else
                        "" if r["qty"] is not None else "No count found."))
    return out
