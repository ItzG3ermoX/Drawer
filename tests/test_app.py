import importlib, io, json, os, sqlite3
import pytest
from PIL import Image


def client(tmp_path, monkeypatch, password=""):
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); monkeypatch.setenv("PASSWORD", password)
    import app.main as m
    importlib.reload(m)
    return m.app.test_client()


@pytest.fixture
def c(tmp_path, monkeypatch):
    return client(tmp_path, monkeypatch)


def ok(r):
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


BOM = "Reference,Value,Footprint,Qty\nR1,220,Resistor_THT:R_Axial,1\n\"C1,C2\",100nF,,2\nQ1,BC547C,,1\nD1,D,,1\nLS1,Speaker,,1\n"


def add(c, text, **k):
    return ok(c.post("/api/parts", json=dict(text=text, **k)))


def test_full_round(c):
    add(c, "440R x5 @drawer 1\n100nF x1\nBC547C hFE 507")
    s = ok(c.post("/api/projects", json=dict(name="Radio", files=[dict(name="b.csv", text=BOM)])))
    st = {l["refs"][0]: l for l in s["projects"][0]["lines"]}
    assert {k: v["status"] for k, v in st.items()} == dict(R1="sub", C1="short", Q1="have", D1="unset", LS1="missing")
    shop = {i["label"]: (i["need"], i["subs"]) for i in s["shopping"]}
    assert shop == {"220 Ω": (0, 1), "100 nF": (1, 0), "Speaker": (1, 0)}
    s = ok(c.patch(f"/api/lines/{st['LS1']['id']}", json=dict(override="have")))
    assert "Speaker" not in [i["label"] for i in s["shopping"]]
    pid = s["project"] if "project" in s else s["projects"][0]["id"]
    # an update keeps the marks
    s = ok(c.patch(f"/api/projects/{pid}", json=dict(files=[dict(name="b.csv", text=BOM)])))
    assert [l["status"] for l in s["projects"][0]["lines"] if l["refs"] == ["LS1"]] == ["have"]
    s = ok(c.post(f"/api/projects/{pid}/built", json={}))
    q = {p["name"]: p["qty"] for p in s["parts"]}
    assert q == {"440 Ω": 3, "100 nF": 0, "BC547C": None} and s["shopping"] == []
    assert c.patch(f"/api/projects/{pid}", json=dict(copies=3)).status_code == 400
    s = ok(c.post(f"/api/projects/{pid}/unbuilt", json={}))
    assert {p["name"]: p["qty"] for p in s["parts"]} == {"440 Ω": 5, "100 nF": 1, "BC547C": None}


def test_two_projects_share_stock(c):
    add(c, "220R x1")
    b = "Reference,Value\nR1,220\n"
    for n in "AB":
        s = ok(c.post("/api/projects", json=dict(name=n, files=[dict(name="b.csv", text=b)])))
    assert all(p["lines"][0]["status"] == "have" for p in s["projects"])
    assert [(i["label"], i["need"]) for i in s["shopping"]] == [("220 Ω", 1)]


def test_merge_edit_boards(c):
    add(c, "220R x5"); s = add(c, "220 ohm x3")
    assert s["merged"] == 1 and s["parts"][0]["qty"] == 8
    i = s["parts"][0]["id"]
    s = ok(c.patch(f"/api/parts/{i}", json=dict(desc="330R 1%", qty="", location="box")))
    assert (s["parts"][0]["name"], s["parts"][0]["qty"], s["parts"][0]["location"]) == ("330 Ω", None, "box")
    assert ok(c.patch(f"/api/parts/{i}", json=dict(step=1)))["parts"][0]["qty"] == 1
    s = ok(c.post("/api/boards", json=dict(name="TV", parts="TDA4555\n8.867238 MHz")))
    t = next(p for p in s["parts"] if p["name"] == "TDA4555")
    s = ok(c.patch(f"/api/parts/{t['id']}", json=dict(loose=True)))
    assert next(p for p in s["parts"] if p["id"] == t["id"])["notes"] == "From TV."
    s = ok(c.delete(f"/api/boards/{s['boards'][0]['id']}"))
    assert len(s["parts"]) == 2


def test_starter_list(c):
    s = add(c, open(os.path.join(os.path.dirname(__file__), "..", "starter-parts.txt")).read())
    k = {p["name"]: p["kind"] for p in s["parts"]}
    assert k["BC547C"] == "transistor" and k["12 MHz"] == "crystal" and k["TDA4555"] == "ic"
    assert len(s["boards"]) == 2 and len(s["parts"]) == 24


def test_bad_input(c):
    assert c.post("/api/parts", json=dict(text="  ")).status_code == 400
    assert c.post("/api/parts", data="x").status_code == 400
    assert c.post("/api/projects", json=dict(files=[dict(name="a.csv", text="junk")])).status_code == 400
    assert c.patch("/api/parts/99", json={}).status_code == 404
    s = add(c, "=cmd|x"); i = s["parts"][0]["id"]
    assert c.post(f"/api/parts/{i}/photo", data=b"notaphoto").status_code == 400
    assert "'=cmd" in c.get("/api/parts.csv").get_data(as_text=True)
    assert c.get("/..%2fmain.py").status_code == 404


def test_photo_backup(c, tmp_path):
    i = add(c, "BC547C")["parts"][0]["id"]
    f = io.BytesIO(); Image.new("RGB", (3000, 2000)).save(f, "PNG")
    n = ok(c.post(f"/api/parts/{i}/photo", data=f.getvalue()))["parts"][0]["photo"]
    assert c.get("/photos/" + n).status_code == 200
    ok(c.delete(f"/api/parts/{i}")); assert os.listdir(tmp_path / "photos") == []
    raw = c.get("/api/backup.db").get_data()
    assert raw.startswith(b"SQLite format 3")


def test_login(tmp_path, monkeypatch):
    c = client(tmp_path, monkeypatch, "tajné")
    assert c.get("/api/state").status_code == 401 and c.get("/app.js").status_code == 302
    assert c.get("/login").status_code == 200 and c.get("/login.js").status_code == 200
    assert c.post("/login", data=dict(password="x")).headers["Location"].endswith("wrong")
    assert c.get("/api/state").status_code == 401
    c.post("/login", data=dict(password="tajné")); assert c.get("/api/state").status_code == 200
    d = client(tmp_path, monkeypatch, "new")
    d.set_cookie("drawer", c.get_cookie("drawer").value); assert d.get("/api/state").status_code == 401
    for _ in range(10): d.post("/login", data=dict(password="x"))
    assert d.post("/login", data=dict(password="new")).headers["Location"].endswith("wait")


def test_marking_correction():
    from app import marking as m
    for read, want in {"BC547C": "BC547C", "8C557B": "BC557B", "BC5578": "BC557B", "CD40178E": "CD4017BE", "LM35BP": "LM358P",
                       "KA22427": "KA22427", "C1815": "C1815", "TDA4555": "TDA4555", "NE5S5P": "NE555P", "2N39O4": "2N3904"}.items():
        assert m.correct(read)[0] == want and m.correct(read)[1] > .9, read
    assert m.correct("9412") is None and m.correct("331") is None
    assert m.correct("49KC73M") is None or m.correct("49KC73M")[1] < .9
    assert m.correct("XYZ12O", ["XYZ120"]) == ("XYZ120", 1.0)


def test_read_marking_photo(c):
    pytest.importorskip("rapidocr")
    from PIL import ImageDraw, ImageFont
    im = Image.new("RGB", (900, 400), "#222"); d = ImageDraw.Draw(im)
    d.text((150, 120), "BC547C", font=ImageFont.load_default(120), fill="#888")
    f = io.BytesIO(); im.rotate(90, expand=True).save(f, "JPEG")
    assert ok(c.post("/api/read-marking", data=f.getvalue()))["found"][0] == dict(text="BC547C", sure=True)
    assert c.post("/api/read-marking", data=b"x").status_code == 400


def test_types_api(c):
    assert len(c.get("/api/types").get_json()) > 150
    s = add(c, "10k lin x3", type="pot"); p = s["parts"][0]
    assert (p["type"], p["kind"], p["qty"]) == ("pot", "pot", 3)
    p = ok(c.patch(f"/api/parts/{p['id']}", json=dict(desc="10k log")))["parts"][0]
    assert p["type"] == "pot"                                     # a picked type survives an edit
    p = ok(c.patch(f"/api/parts/{p['id']}", json=dict(type="")))["parts"][0]
    assert p["type"] == "resistor" and p["qty"] == 3
    assert c.patch(f"/api/parts/{p['id']}", json=dict(type="nope")).status_code == 400
    assert "Resistor,10 kΩ" in c.get("/api/parts.csv").get_data(as_text=True)


def test_places_and_labels(c):
    s = add(c, "BC547C x3 @drawer 10\n1k x5 @Drawer 2\n2k x5 @drawer 2")
    assert [p["name"] for p in s["places"]] == ["Drawer 2", "drawer 10"]
    box = s["places"][0]["id"]
    assert sum(p["place_id"] == box for p in s["parts"]) == 2
    s = ok(c.patch(f"/api/places/{box}", json=dict(name="blue box")))
    assert {p["location"] for p in s["parts"]} == {"blue box", "drawer 10"}
    assert c.patch(f"/api/places/{box}", json=dict(name="DRAWER 10")).status_code == 400
    empty = ok(c.post("/api/places", json=dict(name="shelf")))["place"]
    s = ok(c.post("/api/parts", json=dict(text="4k7 x5\n10k @drawer 10", location="shelf")))
    assert {p["name"]: p["location"] for p in s["parts"]}["4.7 kΩ"] == "shelf"
    part = next(p for p in s["parts"] if p["name"] == "BC547C")["id"]
    lab = ok(c.get(f"/api/labels?boxes={box},{empty},999&parts={part}"))
    assert [x["code"] for x in lab] == [f"DRAWER:BOX:{box}:blue box", f"DRAWER:BOX:{empty}:shelf", f"DRAWER:PART:{part}:BC547C"]
    assert not any("http" in x["code"] or "192" in x["code"] for x in lab)
    s = ok(c.delete(f"/api/places/{box}"))
    assert len(s["places"]) == 2 and len(s["parts"]) == 5


def test_qr_reads_back(c):
    cv2 = pytest.importorskip("cv2")
    import re
    import numpy as np
    i = ok(c.post("/api/places", json=dict(name="šuplík Ω č. 3")))["place"]
    q = ok(c.get(f"/api/labels?boxes={i}"))[0]
    a = np.full((q["size"] + 8, q["size"] + 8), 255, np.uint8)
    for x, y in re.findall(r"M(\d+) (\d+)h", q["path"]):
        a[int(y) + 4, int(x) + 4] = 0
    text, *_ = cv2.QRCodeDetector().detectAndDecode(cv2.resize(a, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST))
    assert text == f"DRAWER:BOX:{i}:šuplík Ω č. 3"


def test_datasheets(c, monkeypatch, tmp_path):
    from app import sheets
    s = add(c, "BC547C\nBC547B hFE 338\n10k\nLM358P\nTDA4555\nH945 NPN 50V 150mA x5")
    ids = {p["name"]: p["id"] for p in s["parts"]}
    assert {p["name"]: p["number"] for p in s["parts"]} == {"BC547C": "BC547", "BC547B": "BC547", "10 kΩ": None, "LM358P": "LM358", "TDA4555": "TDA4555", "H945": "H945"}
    pdf = b"%PDF-1.4 test"
    s = ok(c.post(f"/api/parts/{ids['BC547C']}/datasheet", data=pdf, content_type="application/pdf"))
    got = {p["name"]: p["sheet"] for p in s["parts"]}
    assert got["BC547C"] == got["BC547B"] and got["BC547C"]["source"] == "Uploaded" and got["10 kΩ"] is None
    r = c.get(got["BC547C"]["url"]); assert r.data == pdf and r.mimetype == "application/pdf"
    asked = []

    def fake(url, timeout=0):
        asked.append(url)
        if "ti.com" in url:
            return pdf
        raise sheets.SheetError("no")
    monkeypatch.setattr(sheets, "fetch", fake)
    s = ok(c.post(f"/api/parts/{ids['LM358P']}/datasheet", json={}))
    assert asked == ["https://www.ti.com/lit/ds/symlink/lm358.pdf"]
    assert {p["name"]: p["sheet"] for p in s["parts"]}["LM358P"]["source"] == "www.ti.com"
    assert c.post(f"/api/parts/{ids['H945']}/datasheet", json={}).status_code == 400
    assert c.post(f"/api/parts/{ids['10 kΩ']}/datasheet", json={}).status_code == 400
    assert c.post(f"/api/parts/{ids['10 kΩ']}/datasheet", data=b"<html>", content_type="application/pdf").status_code == 400
    ok(c.delete(f"/api/parts/{ids['BC547C']}/datasheet"))
    assert len(os.listdir(tmp_path / "datasheets")) == 1


def test_sheet_links_stay_off_the_home_network():
    from app import sheets
    for u in ("http://127.0.0.1/x.pdf", "http://192.168.0.1/x.pdf", "http://localhost:8095/", "ftp://a.b/x", "file:///etc/passwd", "x"):
        with pytest.raises(sheets.SheetError):
            sheets.fetch(u)


def test_sheet_download_follows_redirects():
    import http.server
    import threading
    from app import sheets

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/a":
                self.send_response(302); self.send_header("Location", "/b.pdf"); self.end_headers(); return
            self.send_response(200); self.end_headers(); self.wfile.write(b"%PDF-1.7 x" if self.path == "/b.pdf" else b"<html>")

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    assert sheets.fetch(base + "/a", check=lambda h: None).startswith(b"%PDF")
    with pytest.raises(sheets.SheetError, match="web page"):
        sheets.fetch(base + "/c", check=lambda h: None)
    srv.shutdown()


def test_order_batch(c):
    add(c, "220R x5 @drawer 1")
    r = ok(c.post("/api/orders", json=dict(text="Rezistor 220R\t10 ks\t1 Kč\t10 Kč\nPojistka 1A\t5 ks\t3 Kč\t15 Kč")))["rows"]
    s = ok(c.post("/api/parts/batch", json=dict(items=[dict(desc=x["desc"], qty=x["qty"]) for x in r], location="new box")))
    assert len(s["added"]) == 2 and {(p["type"], p["qty"]) for p in s["parts"]} >= {("fuse", 5)}
    assert c.post("/api/orders", json=dict(text="ahoj, jak se máš")).status_code in (200, 400)
    assert c.post("/api/parts/batch", json=dict(items=[])).status_code == 400


def test_order_counts_up_the_same_part(c):
    add(c, "BC547C x3\n10k x5")
    s = ok(c.post("/api/parts/batch", json=dict(items=[dict(desc="Tranzistor BC547C NPN TO92", qty=10), dict(desc="10k 0603", qty=50)])))
    assert s["merged"] == 1 and sorted((p["name"], p["qty"]) for p in s["parts"]) == [("10 kΩ", 5), ("10 kΩ", 50), ("BC547C", 13)]
    add(c, "BC547C hFE 507 x1")
    assert len(ok(c.get("/api/state"))["parts"]) == 4


def test_box_with_several_parts(c):
    s = add(c, "R19A rocker switch x2\ntactile button 12x12 THT x4 @old tin\nLF-10-02 microswitch x2\nmouse microswitch x6")
    i = {p["name"].split()[0]: p["id"] for p in s["parts"]}
    s = ok(c.post("/api/places", json=dict(name="Rocker + Push", parts=[i["R19A"], i["tactile"]], fresh=True)))
    box = s["place"]
    inside = lambda s: {p["name"].split()[0] for p in s["parts"] if p["place_id"] == box}
    assert inside(s) == {"R19A", "tactile"}
    lab = ok(c.get(f"/api/labels?boxes={box}"))[0]
    assert lab["code"] == f"DRAWER:BOX:{box}:Rocker + Push" and lab["sub"] == "R19A rocker switch, tactile button 12x12 THT"
    assert c.post("/api/places", json=dict(name="rocker + push", parts=[i["mouse"]], fresh=True)).status_code == 400
    assert inside(ok(c.patch(f"/api/places/{box}", json=dict(add=[i["mouse"]])))) == {"R19A", "tactile", "mouse"}
    s = ok(c.patch(f"/api/places/{box}", json=dict(name="Switches", parts=[i["R19A"], i["LF-10-02"]])))
    assert inside(s) == {"R19A", "LF-10-02"}
    assert {p["name"].split()[0]: p["location"] for p in s["parts"]}["mouse"] == ""
    assert ok(c.get(f"/api/labels?boxes={box}"))[0]["code"].startswith(f"DRAWER:BOX:{box}:")      # the old print still opens it
    assert c.patch(f"/api/places/{box}", json=dict(parts="x")).status_code == 400
    b = ok(c.post("/api/boards", json=dict(name="TV", parts="TDA4555")))
    chip = next(p for p in b["parts"] if p["name"] == "TDA4555")
    s = ok(c.patch(f"/api/places/{box}", json=dict(add=[chip["id"]])))
    assert next(p for p in s["parts"] if p["id"] == chip["id"])["location"] == ""


def test_print_sheet(c):
    s = add(c, "BC547C x3\n1k x5 @drawer 1")
    p, box = {x["name"]: x["id"] for x in s["parts"]}, s["places"][0]["id"]
    assert s["labels"] == 0 and ok(c.get("/api/labels")) == []
    s = ok(c.post("/api/print-list", json=dict(boxes=[box], parts=[p["BC547C"]])))
    assert (s["labels"], s["new"]) == (2, 2)
    s = ok(c.post("/api/print-list", json=dict(parts=[p["BC547C"], 999])))
    assert (s["labels"], s["new"]) == (2, 0)
    assert [(x["kind"], x["title"]) for x in ok(c.get("/api/labels"))] == [("box", "drawer 1"), ("part", "BC547C")]
    assert len(ok(c.get(f"/api/labels?parts={p['1 kΩ']}"))) == 1                   # one label on its own leaves the sheet alone
    ok(c.post("/api/print-list", json=dict(parts=[p["1 kΩ"]])))
    assert ok(c.delete("/api/print-list", json=dict(boxes=[box], parts=[p["BC547C"]])))["left"] == 1     # added meanwhile, stays
    ok(c.delete(f"/api/parts/{p['1 kΩ']}"))
    assert ok(c.get("/api/state"))["labels"] == 0
    assert c.post("/api/print-list", json=dict(parts=["x"])).status_code == 400


def test_own_label_size(c):
    assert ok(c.get("/api/label-size")) == dict(w=60, h=25)
    ok(c.put("/api/label-size", json=dict(w=37, h=34)))
    assert ok(c.get("/api/label-size")) == dict(w=37, h=34)
    for bad in (dict(w=5, h=34), dict(w=37, h=999), dict(w="37", h=34), dict(w=True, h=34), {}):
        assert c.put("/api/label-size", json=bad).status_code == 400


def test_size_of_one_label(c):
    s = add(c, "BC547C x3\n1k x5 @drawer 1")
    p, box = {x["name"]: x["id"] for x in s["parts"]}, s["places"][0]["id"]
    ok(c.post("/api/print-list", json=dict(boxes=[box], parts=[p["BC547C"]])))
    sizes = lambda: {x["title"]: (x.get("w"), x.get("h")) for x in ok(c.get("/api/labels"))}
    ok(c.put("/api/print-list", json=dict(kind="box", id=box, w=37, h=34)))
    assert sizes() == {"drawer 1": (37, 34), "BC547C": (None, None)}
    assert ok(c.get("/api/label-size")) == dict(w=60, h=25)                          # the rest keep theirs
    ok(c.post("/api/print-list", json=dict(boxes=[box])))
    assert sizes()["drawer 1"] == (37, 34)                                           # adding it again changes nothing
    assert "w" not in ok(c.get(f"/api/labels?boxes={box}"))[0]
    for bad in (dict(w=5, h=34), dict(w=37), dict(w="37", h=34), dict(w=37, h=34, kind="x"), dict(w=37, h=34, id="1")):
        assert c.put("/api/print-list", json=dict(dict(kind="box", id=box), **bad)).status_code == 400
    assert c.put("/api/print-list", json=dict(kind="part", id=p["1 kΩ"], w=37, h=34)).status_code == 404      # not on the sheet
    ok(c.put("/api/print-list", json=dict(kind="box", id=box, w=None, h=None)))
    assert sizes()["drawer 1"] == (None, None)


def test_marked_value_is_counted_apart(c):
    s = add(c, "680R x6 @box\n680R (670R) x10 @box\n680R(670R) x2 @box")
    assert {p["name"]: p["qty"] for p in s["parts"]} == {"680 \u03a9": 6, "680 \u03a9 (670 \u03a9)": 12}
