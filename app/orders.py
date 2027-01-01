"""Reads the parts out of a shop order, invoice or cart: pasted text or a PDF."""
import re
import threading

from . import catalog, engine

MONEY = r"(?:K\u010d|Kc|CZK|EUR|\u20ac|USD|\$|PLN|z\u0142|HUF|Ft)"
AMOUNT = r"-?\d{1,3}(?:[ .\u202f]\d{3})*(?:[.,]\d{1,4})?|-?\d+(?:[.,]\d{1,4})?"
PRICE = re.compile(rf"(?:{MONEY}\s*(?:{AMOUNT})(?![\w])|(?<![\w.,])(?:{AMOUNT})\s*(?:{MONEY}(?!\w)|,-))(?:\s*/\s*\w+)?")
UNIT = r"(?:ks|kus(?:y|\u016f|u)?|pcs?|pieces?|stk|szt|balen\u00ed|bal)"
UNIT_CELL = re.compile(r"^(?:ks|kus\w{0,2}|pcs?|pieces?|ea|stk|szt|p\u00e1r\w{0,2}|pairs?|packs?|sets?|sad[ay]|balen\u00ed|bal|m|rolls?|role)\.?$", re.I)
PACK = re.compile(r"[,(]?\s*\b(?:set of|pack of|sada po|balen\u00ed po|po)\s+(\d{1,4})(?:\s*(?:ks|kus\w{0,2}|pcs?))?\b\)?", re.I)
NUMBER = re.compile(r"\d{1,5}(?:[.,]0+)?")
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
    r"k uhrade|cash on|recipient|supplier|customer|issued|due date|iban|bank|zaruka|skladem|in stock|recyklac\w*|ico|dic|iban|variabilni|rekapitulac\w*|osobni odber|odberne)\b")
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
    unit = next((i for i, c in enumerate(cells) if i and UNIT_CELL.match(c) and NUMBER.fullmatch(cells[i - 1])), None)
    plain = None
    for i, c in enumerate(cells):
        if unit is not None and i in (unit - 1, unit):    # "2.00 | pcs": that is the count, prices come later
            qty = int(float(cells[unit - 1].replace(",", ".")))
            continue
        bare = PRICE.sub(" ", c).strip()
        if not bare or CODE.match(bare) or LABEL.match(bare):
            continue
        q, rest = _qty(" " + bare + " ")
        if q is not None and _letters(rest) < 2 and unit is None:
            qty, inside = q, False                        # a cell of its own
        elif re.fullmatch(r"\d{1,4}(?:[.,]0+)?", bare) and len(cells) >= 3 and money:
            if name and plain is None or not name:        # the first number after the name
                plain = int(float(bare.replace(",", ".")))
        elif _letters(bare) >= 2 and (name is None or len(bare) > len(name)):
            name = bare
    if qty is None:
        qty = plain
    if name:
        m = PACK.search(name)
        if m and qty is not None:                         # "set of 10", bought twice
            qty, name = qty * int(m[1]), name[:m.start()] + " " + name[m.end():]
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
    if not any_qty and (len(lines) > 12 and re.search(MONEY, str(text)) or re.search(r"\b(invoice|faktura|IBAN)\b", str(text), re.I)):
        return []                                         # an invoice whose columns fell apart when copied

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


class PdfError(ValueError):
    pass


_pdfium = threading.Lock()                                # PDFium does one thing at a time


def _page_lines(page):
    """Rebuilds the lines of a page from where each letter sits, with a tab
    between columns. The order inside the file is often a different one."""
    tp = page.get_textpage()
    try:
        chars = []
        for i in range(min(tp.count_chars(), 40_000)):
            c = tp.get_text_range(i, 1)
            if not c or c.isspace():
                continue
            left, bottom, right, top = tp.get_charbox(i, loose=True)
            if right > left and top > bottom:
                chars.append((left, bottom, right, top - bottom, c))
    finally:
        tp.close()
    rows = []
    for ch in sorted(chars, key=lambda c: -c[1]):
        if rows and abs(rows[-1][0] - ch[1]) < 0.35 * ch[3]:
            rows[-1][1].append(ch)
        else:
            rows.append((ch[1], [ch]))
    out = []
    for _, row in rows:
        row.sort()
        line, end = "", None
        for left, _, right, size, c in row:
            if end is not None:
                gap = left - end
                line += "\t" if gap > 0.75 * size else " " if gap > 0.12 * size else ""
            line += c
            end = max(right, end or right)
        out.append(line)
    return out


def pdf_text(data):
    """The text of a PDF with its columns kept apart. Nothing is stored."""
    import pypdfium2
    with _pdfium:
        try:
            doc = pypdfium2.PdfDocument(data)
        except Exception:
            raise PdfError("That PDF could not be opened. Is it damaged or locked with a password?")
        try:
            text = "\n".join("\n".join(_page_lines(doc[i])) for i in range(min(len(doc), 20)))
        except Exception:
            raise PdfError("That PDF could not be read. Paste the list instead.")
        finally:
            doc.close()
    if len(text.strip()) < 20:
        raise PdfError("That PDF is a scanned picture, so it has no text to read. Paste the list instead.")
    return text
