from app import orders


def rows(t):
    return [(r["desc"], r["qty"]) for r in orders.read(t)]


def test_table_from_email():
    t = """Dobrý den, děkujeme za Vaši objednávku č. 2026123456
Název\tKód\tMnožství\tCena za ks\tCelkem
Yageo AC0603FR-0710KL 0603 10k 1% Rezistor\tLA211003P\t50 ks\t0,60 Kč\t30 Kč
Krystalový rezonátor 12MHz, YIC 12.00M HC49-S\tLA123456\t2 ks\t9 Kč\t18 Kč
1/4W Odpor 220R 5%\tLA211100\t100 ks\t0,50 Kč\t50 Kč
Doprava: Zásilkovna\t\t1 ks\t79 Kč\t79 Kč
Celkem s DPH\t\t\t\t177 Kč"""
    r = orders.read(t)
    assert [(x["name"], x["qty"], x["type"]) for x in r] == [
        ("10 kΩ", 50, "resistor"), ("12 MHz", 2, "crystal"), ("220 Ω", 100, "resistor")]


def test_page_with_one_value_per_line():
    t = """Košík
Tranzistor BC547C NPN TO92
Bipolární tranzistor NPN 45V 100mA v pouzdře TO92
Kód: 1425
10 ks
2,50 Kč
25,00 Kč
Kondenzátor keramický 100nF 50V
Kód: 7781
20 ks
1 Kč
20 Kč
Mikrospínač tlačítko 6x6x5mm
Množství: 5
2 Kč
Poštovné a balné
1 ks
89 Kč"""
    assert rows(t) == [("Tranzistor BC547C NPN TO92", 10), ("Kondenzátor keramický 100nF 50V", 20), ("Mikrospínač tlačítko 6x6x5mm", 5)]


def test_packs_and_plain_lists():
    assert rows("LED červená 5mm 10 ks\t3 ks\t15 Kč\t45 Kč") == [("LED červená 5mm", 30)]
    assert rows("Rezistor 220R 0,25W 10ks\n2 ks\n8 Kč") == [("Rezistor 220R 0.25W", 20)]
    assert rows("3x NE555 časovač\n2 x BC337-40") == [("NE555 časovač", 3), ("BC337-40", 2)]
    assert rows("BC547C\nLM358P\n") == [("BC547C", 1), ("LM358P", 1)]
    assert rows("Kolíková lišta 1x40 2,54mm\t5\t4 Kč\t20 Kč") == [("Kolíková lišta 1x40 2.54mm", 5)]
    assert rows("Name;Qty;Price\nESP32 DevKit board;2;189 Kč\nOLED display 0.96;1;99 Kč") == [("ESP32 DevKit board", 2), ("OLED display 0.96", 1)]
    assert rows("1 299,00 Kč\nCelkem 5 ks\nwww.dratek.cz") == []


def test_sets_are_not_ticked():
    r = orders.read("Sada rezistorů 600 ks\t1 ks\t99 Kč")
    assert r[0]["use"] is False and "set" in r[0]["note"]


INVOICE = [
    "Invoice - tax document:          FV0000000001",
    "Customer: Jan Novak              Bank: CSOB, IBAN: CZ00 0000 0000",
    "Code         Item name                                           Qty     Unit   Unit price    VAT    Total",
    "CODZAS       Cash on delivery, parcel up to CZK 2,000            1.00    pcs    41.32   T21   50.00   8.68   41.32 CZK",
    "9922         Shipping via Zasilkovna                             1.00    pcs    61.98   T21   75.00   13.02   61.98 CZK",
    "N413C        Test leads, banana plugs + crocodile clips, 1 mm2   1.00    pair   51.24   T21   0.068   62.00   10.76   51.24 CZK",
    "N412         Test leads with crocodile clips, 40 cm, set of 10   2.00    pack   24.79   T21   0.100   30.00   5.21   49.58 CZK",
    "N410C        Test leads 1 kV CAT III SK-2010A, 0.8 mm2           2.00    pcs    57.85   T21   70.00   24.30   115.70 CZK",
    "Total:                                                           295.03  61.97  357.00",
    "Issued by: Novakova K.           Page no. 1"]
WANT = [("Test leads, banana plugs + crocodile clips, 1 mm2", 1, "crocodile"),
        ("Test leads with crocodile clips, 40 cm", 20, "crocodile"),
        ("Test leads 1 kV CAT III SK-2010A, 0.8 mm2", 2, "wire")]


def small_pdf(lines):
    """A one-page PDF with fixed-width text, written by hand."""
    body = "BT /F1 7 Tf 20 800 Td 12 TL " + " ".join(
        "(%s) Tj T*" % x.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") for x in lines) + " ET"
    objs = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
            "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            f"<</Length {len(body)}>>stream\n{body}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Courier>>"]
    out, at = "%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out)); out += f"{i} 0 obj{o}endobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n" + "".join(f"{a:010d} 00000 n \n" for a in at)
    return (out + f"trailer<</Size {len(objs) + 1}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF").encode()


def test_invoice_with_a_unit_column():
    r = orders.read("\n".join(INVOICE))
    assert [(x["desc"], x["qty"], x["type"]) for x in r] == WANT and all(x["use"] for x in r)


def test_pdf_invoice():
    r = orders.read(orders.pdf_text(small_pdf(INVOICE)))
    assert [(x["desc"], x["qty"], x["type"]) for x in r] == WANT


def test_columns_that_fell_apart_add_nothing():
    assert orders.read("Invoice - tax document\nJan Novak\nHlavni 1\nN413C\nTest leads\npair\nIBAN: CZ00") == []


def test_bad_pdfs():
    import pytest
    for data in (b"%PDF-1.4 broken", b"nothing", small_pdf([""])):
        with pytest.raises(orders.PdfError):
            orders.pdf_text(data)
