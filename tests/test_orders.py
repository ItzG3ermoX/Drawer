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
