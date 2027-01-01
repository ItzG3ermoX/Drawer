import pytest
from app import engine as e, kicad as k


@pytest.mark.parametrize("text,kind,value,qty", [
    ("4k7 x20", "resistor", 4700, 20), ("4,7k 1/4W 1%", "resistor", 4700, None),
    ("220R", "resistor", 220, None), ("10 kΩ", "resistor", 10000, None), ("1M x3", "resistor", 1e6, 3),
    ("resistor 470", "resistor", 470, None), ("100nF 50V x20 @drawer 3", "capacitor", 1e-7, 20),
    ("4,7 µF electrolytic 25V", "capacitor", 4.7e-6, None), ("4n7", "capacitor", 4.7e-9, None),
    ("ceramic 104", "capacitor", 1e-7, None), ("470uF 16V 5 ks", "capacitor", 4.7e-4, 5),
    ("10uH", "inductor", 1e-5, None), ("12.000 MHz x1", "crystal", 12e6, 1),
    ("8.867238 MHz", "crystal", 8867238, None), ("keramický kondenzátor 22p", "capacitor", 2.2e-11, None),
    ("BC547C hFE 507 x10", "transistor", None, 10), ("1N4148 x50", "diode", None, 50),
    ("KA22427", "ic", None, None), ("TDA4555", "ic", None, None), ("2N3904", "transistor", None, None),
    ("D636R", "transistor", None, None), ("ESP32-C3 Super Mini", "module", None, None),
    ("Tuning cap 4-gang 160pF", "capacitor", None, None), ("trimmer 10k", "pot", 10000, None),
    ("ferrite rod with 4 windings", "inductor", None, None), ("small speaker 8R", "sound", None, None),
])
def test_parse(text, kind, value, qty):
    p = e.parse_part(text)
    assert p["kind"] == kind
    assert p["value"] == (pytest.approx(value) if value else None)
    assert p["qty"] == qty


def test_parse_details():
    p = e.parse_part("BC547C hFE 507 x3 @drawer 2, left")
    assert (p["name"], p["specs"]["hfe"], p["location"]) == ("BC547C", 507, "drawer 2, left")
    assert e.parse_part("100nF @box 2 x20")["qty"] == 20
    assert e.parse_part("5V1 zener 0.5W")["specs"]["v"] == 5.1


@pytest.mark.parametrize("kind,v,s", [("resistor", 4700, "4.7 kΩ"), ("resistor", 1e6, "1 MΩ"),
    ("capacitor", 1e-6, "1 µF"), ("capacitor", 1e-7, "100 nF"), ("capacitor", 4.7e-4, "470 µF"),
    ("capacitor", 2.2e-11, "22 pF"), ("crystal", 8867238, "8.867238 MHz"), ("resistor", 0, "0 Ω"),
    ("capacitor", 4.7e-3, "4700 µF")])
def test_fmt(kind, v, s):
    assert e.fmt(kind, v) == s


def stock(*texts):
    out = []
    for i, t in enumerate(texts, 1):
        p = e.parse_part(t)
        p.update(id=i, board_id=None)
        out.append(p)
    return out


def line(refs, value, fp="", lib=""):
    return k.make_line(refs.split(), value, fp, lib)


def one(ln, *texts):
    return e.cover([ln], stock(*texts))[0][0]


def test_exact_and_missing():
    assert one(line("R1", "220"), "220R x5")["status"] == "have"
    assert one(line("R1", "220"), "10k x5")["status"] == "missing"
    assert one(line("R1 R2 R3", "220"), "220R x2")["status"] == "short"
    assert one(line("R1", "220"), "220R x0")["status"] == "missing"
    assert one(line("R1", "220"), "220R")["status"] == "have"          # count unknown


def test_pairs():
    r = one(line("R1", "220"), "440R x2")
    assert r["status"] == "sub" and r["uses"][0]["how"] == "parallel" and r["uses"][0]["parts"] == [1, 1]
    assert one(line("R1", "220"), "440R x1")["status"] == "missing"
    assert one(line("R1", "2k"), "1k x2")["uses"][0]["how"] == "series"
    assert one(line("C1", "200n"), "100n x2")["uses"][0]["how"] == "parallel"
    assert one(line("C1", "50n"), "100n x2")["uses"][0]["how"] == "series"


def test_capacitors():
    assert one(line("C1", "10uF/25V"), "10uF 16V x5")["status"] == "missing"
    assert one(line("C1", "10uF"), "22uF electrolytic 25V x5")["status"] == "sub"
    assert one(line("C1", "1nF"), "2n2 x5")["status"] == "missing"
    r = one(line("C1", "4.7uF", "Capacitor_THT:C_Disc_D5"), "4.7uF electrolytic x2")
    assert r["status"] == "sub" and "polarised" in r["uses"][0]["notes"][0]


def test_exact_not_stolen_by_substitute():
    res, left = e.cover([line("R1", "240"), line("R2", "220")], stock("220R x1"))
    assert [r["status"] for r in res] == ["missing", "have"]
    assert left[1] == 0


def test_transistors():
    r = one(line("Q1", "BC547C"), "BC547B hFE 338 x1", "2N3904 x5")
    assert r["uses"][0]["parts"] == [1] and "338" in r["uses"][0]["notes"][0]
    r = one(line("Q1", "BC547"), "BC547B x1")
    assert r["status"] == "have"
    r = one(line("Q1", "2N3904"), "BC547B x1")
    assert "turn it around" in " ".join(r["uses"][0]["notes"])
    r = one(line("Q1", "2N2222A"), "BC337 x1")
    assert "check the legs" in " ".join(r["uses"][0]["notes"])
    assert one(line("Q1", "BC547"), "BC557 x3")["status"] == "missing"          # wrong polarity
    assert one(line("Q1", "2N2222A"), "BC547B x3")["status"] == "missing"       # too little current
    assert one(line("Q1", "BC547"), "TIP41C x3")["status"] == "missing"


def test_diodes_ics():
    assert one(line("D1", "1N4001"), "1N4007 x3")["status"] == "sub"
    assert one(line("D1", "1N4007"), "1N4148 x3")["status"] == "missing"
    assert one(line("D1", "D"), "1N4148 x3")["status"] == "unset"
    assert one(line("U1", "LM358N"), "LM358P x1")["status"] == "sub"
    assert one(line("U1", "TL072"), "TL082 x1")["status"] == "sub"
    assert one(line("U1", "KA22427"), "KA22427 x1")["status"] == "have"
    assert one(line("U1", "TDA4555"), "TDA4565 x1")["status"] == "missing"


SCH = '''(kicad_sch (version 20231120) (lib_symbols (symbol "Device:R" (property "Reference" "R")))
 (symbol (lib_id "Device:R") (in_bom yes) (dnp no) (property "Reference" "R1") (property "Value" "1M")
   (property "Footprint" "Resistor_THT:R_Axial_DIN0207"))
 (symbol (lib_id "Device:R") (property "Reference" "R2") (property "Value" "1MΩ")
   (property "Footprint" "Resistor_THT:R_Axial_DIN0207"))
 (symbol (lib_id "Device:C_Polarized") (property "Reference" "C1") (property "Value" "470u") (property "Footprint" ""))
 (symbol (lib_id "Device:C") (dnp yes) (property "Reference" "C9") (property "Value" "1n"))
 (symbol (lib_id "power:GND") (property "Reference" "#PWR01") (property "Value" "GND"))
 (symbol (lib_id "Device:C_Variable") (property "Reference" "CV1") (property "Value" "C_Variable")))'''


def test_schematic():
    ls = {",".join(x["refs"]): x for x in k.read_files([("a.kicad_sch", SCH)])}
    assert set(ls) == {"R1,R2", "C1", "CV1"}
    assert ls["R1,R2"]["qty"] == 2 and ls["C1"]["specs"]["polar"] is True and ls["C1"]["value"] == pytest.approx(4.7e-4)


@pytest.mark.parametrize("text", [
    '"Reference","Value","Datasheet","Footprint","Qty","DNP"\n"C1,C2","100nF","~","C_Disc","2",""\n"R9","1k","","","1","DNP"\n',
    '"Id";"Designator";"Footprint";"Quantity";"Designation";"Supplier and ref";\n1;"C1,C2";"C_Disc";2;"100nF";;;\n',
    '\ufeffRef\tQnty\tValue\nC1-C2\t2\t100nF\n'])
def test_csv(text):
    (ln,) = k.read_files([("bom.csv", text)])
    assert ln["refs"] == ["C1", "C2"] and ln["value"] == pytest.approx(1e-7)


def test_bad_files():
    for name, text in (("a.csv", "hello"), ("a.kicad_sch", "nope"), ("a.kicad_sch", "(kicad_sch (x"), ("a.kicad_pcb", "(kicad_pcb)")):
        with pytest.raises(k.BadFile):
            k.read_files([(name, text)])


@pytest.mark.parametrize("text,kind,typ", [
    ("fuse 500mA 250V", "fuse", "fuse"), ("pojistka 1A", "fuse", "fuse"), ("tactile button 6x6", "switch", "push_button"),
    ("tlačítko", "switch", "push_button"), ("toggle switch", "switch", "toggle_switch"), ("potencioneter 50k", "pot", "pot"),
    ("multi-turn trimmer 5k", "pot", "multiturn"), ("capacitor ceramic 1uF", "capacitor", "ceramic_cap"), ("1uF film", "capacitor", "capacitor"),
    ("tantalum 10uF", "capacitor", "tantalum_cap"), ("trimmer capacitor 30pF", "capacitor", "trimmer_cap"), ("BC547C", "transistor", "npn"),
    ("BT136", "transistor", "triac"), ("LM358P", "ic", "op_amp"), ("LM35", "sensor", "temperature"), ("DHT22", "sensor", "humidity"),
    ("9V battery clip", "power", "battery_holder"), ("5V relay module", "relay", "relay_module"), ("B40C1500", "diode", "bridge"),
    ("LTR-390UV", "sensor", "light_sensor"), ("BH1750 x2", "sensor", "light_sensor"), ("T3.15A-L250V", "fuse", "fuse"), ("F500mA 250V", "fuse", "fuse"), ("TIP31C", "transistor", "npn"),
    ("weird thing", "other", "other"), ("220R", "resistor", "resistor"), ("4.7uF electrolytic", "capacitor", "electrolytic_cap")])
def test_types(text, kind, typ):
    p = e.place(e.parse_part(text))
    assert (p["kind"], p["type"]) == (kind, typ)


def test_type_by_hand():
    p = e.place(e.parse_part("10k B-curve x2", "pot"))
    assert (p["kind"], p["type"], p["value"], p["qty"]) == ("pot", "pot", 10000, 2)
    p = e.place(e.parse_part("red round thing", "push_button"))
    assert (p["kind"], e.describe(p)) == ("switch", "Push button")
    old = dict(kind="other", name="Piezo disc", desc="Piezo disc", value=None, specs={})     # saved before types existed
    assert e.place(old)["kind"] == "sound"


def test_types_in_projects():
    def typed(refs, value, lib, *texts):
        r = e.cover([line(refs, value, lib=lib)], [e.place(p) for p in stock(*texts)])[0][0]
        return r["status"]
    assert typed("SW1", "SW_Push", "Switch:SW_Push", "tactile button 6x6 x5") == "sub"
    assert typed("SW1", "SW_Push", "Switch:SW_Push", "toggle switch x5") == "missing"
    assert typed("F1", "500mA", "Device:Fuse", "fuse 500mA x2") == "have"
    assert typed("F1", "500mA", "Device:Fuse", "fuse 2A x2") == "missing"
    assert typed("J1", "Conn_01x02", "Connector_Generic:Conn_01x02", "pin header 1x40") == "missing"
    assert typed("CV1", "C_Variable", "Device:C_Variable", "Tuning capacitor 4-gang 160pF") == "sub"
    assert typed("C1", "30pF", "Device:C", "trimmer capacitor 30pF x2") == "missing"
    assert typed("LS1", "Speaker", "Device:Speaker", "small speaker 8R") == "sub"
    assert typed("D1", "LED", "Device:LED", "red LED 5mm x3") == "sub"
    assert typed("RV1", "10k", "Device:R_Potentiometer", "potentiometer 10k") == "have"
    assert typed("T1", "Transformer_1P_1S", "Device:Transformer_1P_1S", "transformer 230V/12V") == "sub"


@pytest.mark.parametrize("text,name,value", [
    ("680k (670k) x27 @box", "680 k\u03a9 (670 k\u03a9)", 680e3),
    ("680k(670k) x27 @box", "680 k\u03a9 (670 k\u03a9)", 680e3),
    ("5,1k (5k\u03a9)", "5.1 k\u03a9 (5 k\u03a9)", 5100),
    ("330R (0.32k)", "330 \u03a9 (320 \u03a9)", 330),
    ("100n (90n)", "100 nF (90 nF)", 1e-7),
    ("10k (10k)", "10 k\u03a9", 10e3),
    ("10k (0603)", "10 k\u03a9", 10e3),
    ("10k (1%)", "10 k\u03a9", 10e3),
    ("10k (old)", "10 k\u03a9", 10e3),
])
def test_marked_with_another_value(text, name, value):
    p = e.parse_part(text)
    assert p["name"] == name and p["value"] == pytest.approx(value)


@pytest.mark.parametrize("text,kind,typ", [
    ("HackRF One", "radio", "sdr"), ("RTL-SDR Blog V4", "radio", "sdr"), ("msi.sdr RSP1 clone", "radio", "sdr"), ("RTL-SDR V4 with dipole antenna", "radio", "sdr"),
    ("SMA female connector", "connector", "sma"), ("SMA connector for RTL-SDR", "connector", "sma"), ("ant\u00e9nn\u00ed konektor SMA", "connector", "sma"),
    ("N konektor", "connector", "n_connector"), ("F connector", "connector", "f_connector"), ("PL-259", "connector", "uhf_connector"), ("BNC x2", "connector", "bnc"),
    ("SMA male to BNC female", "connector", "rf_adapter"), ("SMA to N adapter", "connector", "rf_adapter"), ("redukce SMA na BNC", "connector", "rf_adapter"),
    ("u.FL to SMA pigtail 15cm", "connector", "coax"), ("433 MHz antenna SMA", "radio", "antenna"), ("LNA SPF5189Z SMA", "radio", "lna"),
    ("FM bandstop filter", "radio", "rf_filter"), ("NanoVNA", "radio", "rf_meter"), ("SMA attenuator 10dB", "radio", "attenuator"),
    ("ferrite antenna", "inductor", "ferrite_rod"), ("SS14 SMA", "diode", "diode"), ("dupont wires F-F", "connector", "pin_header"), ("HDMI cable M-F", "connector", "wire"),
    ("N-type transistor", "transistor", "transistor"), ("CC1101 433 MHz module", "module", "radio_module"), ("case for HackRF One", "other", "other")])
def test_radio_gear(text, kind, typ):
    p = e.place(e.parse_part(text))
    assert (p["kind"], p["type"]) == (kind, typ)


def test_old_antenna_moves_to_radio():
    assert e.place(dict(kind="hardware", name="Antenna", desc="Antenna", value=None, specs={}))["kind"] == "radio"
