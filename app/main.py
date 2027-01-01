"""Drawer: parts inventory that checks KiCad projects against your stock."""
import csv
import hmac
import io
import json
import math
import mimetypes
import os
import re
import secrets
import sqlite3
import tempfile
import threading
import time
from datetime import datetime
from urllib.parse import urlsplit

from flask import (Flask, Response, abort, g, jsonify, redirect, request,
                   send_file, send_from_directory, session)
from PIL import Image, ImageOps

from . import catalog, engine, kicad, orders, sheets

# Windows takes these from the registry, where they are sometimes wrong.
for _type, _ext in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg"),
                    ("font/woff2", ".woff2"), ("application/vnd.android.package-archive", ".apk")):
    mimetypes.add_type(_type, _ext)

DATA = os.environ.get("DATA_DIR", "/data")
PASSWORD = os.environ.get("PASSWORD", "")
PHOTOS = os.path.join(DATA, "photos")
SHEETS = os.path.join(DATA, "datasheets")
DB = os.path.join(DATA, "drawer.db")
Image.MAX_IMAGE_PIXELS = 60_000_000

SCHEMA = """
CREATE TABLE IF NOT EXISTS boards(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
  photo TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS parts(
  id INTEGER PRIMARY KEY, kind TEXT NOT NULL, name TEXT NOT NULL, value REAL,
  specs TEXT NOT NULL, desc TEXT NOT NULL, qty INTEGER, location TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '', photo TEXT,
  board_id INTEGER REFERENCES boards(id) ON DELETE CASCADE, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, copies INTEGER NOT NULL DEFAULT 1,
  built TEXT, used TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lines(
  id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  refs TEXT NOT NULL, qty INTEGER NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, value REAL,
  specs TEXT NOT NULL, footprint TEXT NOT NULL DEFAULT '', override TEXT);
CREATE TABLE IF NOT EXISTS places(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, notes TEXT NOT NULL DEFAULT '',
  created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS print_list(
  kind TEXT NOT NULL, ref INTEGER NOT NULL, added TEXT NOT NULL, w REAL, h REAL, PRIMARY KEY(kind, ref));
CREATE TABLE IF NOT EXISTS sheets(
  key TEXT PRIMARY KEY, file TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', created TEXT NOT NULL);
"""


def secret_key():
    path = os.path.join(DATA, "secret.key")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    with open(path) as f:
        return f.read()


os.makedirs(PHOTOS, exist_ok=True)
os.makedirs(SHEETS, exist_ok=True)
app = Flask(__name__, static_folder=None)
app.config.update(SECRET_KEY=secret_key(), MAX_CONTENT_LENGTH=32 * 1024 * 1024,
                  SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_NAME="drawer", PERMANENT_SESSION_LIFETIME=90 * 86400)
STATIC = os.path.join(os.path.dirname(__file__), "static")
with sqlite3.connect(DB) as _c:
    _c.execute("PRAGMA journal_mode=WAL")
    _c.executescript(SCHEMA)
    if "w" not in [r[1] for r in _c.execute("PRAGMA table_info(print_list)")]:      # made before labels had their own sizes
        _c.execute("ALTER TABLE print_list ADD COLUMN w REAL")
        _c.execute("ALTER TABLE print_list ADD COLUMN h REAL")


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB, timeout=10)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.pop("db").close()


def now():
    return datetime.now().isoformat(timespec="seconds")


def fail(message, code=400):
    return jsonify(error=message), code


@app.errorhandler(kicad.BadFile)
def bad_file(e):
    return fail(str(e))


@app.errorhandler(orders.PdfError)
@app.errorhandler(sheets.SheetError)
def bad_sheet(e):
    return fail(str(e))


@app.errorhandler(404)
def not_found(e):
    return fail("Not found. It may have been deleted on another device.", 404)


@app.errorhandler(413)
def too_big(e):
    return fail("That file is over 30 MB.", 413)


# --- login ------------------------------------------------------------------

_tries, _lock = {}, threading.Lock()


def signed_in():
    return not PASSWORD or hmac.compare_digest(session.get("k", ""), pass_mark())


def pass_mark():
    """Changes with the password, so a new password signs every device out."""
    return hmac.new(app.config["SECRET_KEY"].encode(), PASSWORD.encode(), "sha256").hexdigest()


@app.before_request
def guard():
    origin = request.headers.get("Origin")
    if request.method not in ("GET", "HEAD") and origin \
            and urlsplit(origin).hostname != urlsplit("//" + request.host).hostname:
        return fail("This request came from another website and was blocked.", 403)
    if signed_in() or request.path in ("/login", "/login.js", "/style.css", "/icon.svg", "/health") \
            or request.path.startswith("/fonts/"):
        return None
    if request.path.startswith(("/api/", "/photos/", "/datasheets/")):
        return fail("Signed out. Reload the page to sign in.", 401)
    return redirect("/login")


@app.after_request
def headers(r):
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Referrer-Policy"] = "same-origin"
    r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob: data:"
    if not request.path.startswith("/fonts/"):
        r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/login")
def login_page():
    if signed_in():
        return redirect("/")
    return send_from_directory(STATIC, "login.html")


@app.post("/login")
def login():
    who = request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[-1].strip()
    t = time.time()
    with _lock:
        recent = [x for x in _tries.get(who, []) if t - x < 300]
        if len(recent) >= 10:
            return redirect("/login?e=wait")
        ok = hmac.compare_digest(request.form.get("password", "").encode(), PASSWORD.encode())
        if ok:
            _tries.pop(who, None)
        else:
            if len(_tries) > 5000:
                _tries.clear()
            _tries[who] = recent + [t]
    if not ok:
        return redirect("/login?e=wrong")
    session.permanent = True
    session["k"] = pass_mark()
    return redirect("/")


@app.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


# --- pages and files --------------------------------------------------------

@app.get("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.get("/<path:name>")
def static_file(name):
    return send_from_directory(STATIC, name)


@app.get("/photos/<name>")
def photo(name):
    return send_from_directory(PHOTOS, name)


def open_image():
    try:
        im = Image.open(io.BytesIO(request.get_data()))
        im.load()
        return ImageOps.exif_transpose(im).convert("RGB")
    except Exception:
        return None


def drop_photo(name):
    if name:
        try:
            os.remove(os.path.join(PHOTOS, os.path.basename(name)))
        except OSError:
            pass


@app.post("/api/<any(parts,boards):table>/<int:i>/photo")
def save_photo(table, i):
    row = db().execute(f"SELECT photo FROM {table} WHERE id=?", (i,)).fetchone() or abort(404)
    im = open_image()
    if not im:
        return fail("That file is not a photo this can read. Use JPG or PNG.")
    im.thumbnail((1600, 1600))
    name = f"{table}-{i}-{secrets.token_hex(6)}.jpg"
    im.save(os.path.join(PHOTOS, name), quality=84)
    with db():
        db().execute(f"UPDATE {table} SET photo=? WHERE id=?", (name, i))
    drop_photo(row["photo"])
    return state()


@app.post("/api/read-marking")
def read_marking():
    """Guesses for the marking in a photo, best first."""
    im = open_image()
    if not im:
        return fail("That file is not a photo this can read. Use JPG or PNG.")
    mine = [r["name"] for r in db().execute(
        "SELECT DISTINCT name FROM parts WHERE kind IN ('transistor','diode','ic','module') AND LENGTH(name) BETWEEN 4 AND 16")]
    try:
        from . import marking
        return jsonify(found=marking.read(im, mine))
    except Exception:
        app.logger.exception("reading a marking failed")
        return fail("The reader did not start. Type the marking in instead.", 503)


# --- reading the database ---------------------------------------------------

def part_out(r):
    p = dict(r)
    p["specs"] = json.loads(p["specs"])
    engine.place(p)
    p["about"] = engine.describe(p)
    if p["kind"] == "transistor":
        i = engine.transistor_info(p["name"], p["specs"])
        p["pins"] = i["pins"]
        p["pkg"] = i["pkg"]
    return p


def sync_places():
    """Every place written on a part gets its own page and label."""
    new = db().execute("SELECT DISTINCT location FROM parts WHERE location<>'' AND location COLLATE NOCASE "
                       "NOT IN (SELECT name FROM places)").fetchall()
    if new:
        with db():
            db().executemany("INSERT OR IGNORE INTO places(name,created) VALUES(?,?)", [(r[0], now()) for r in new])


def all_parts():
    return [part_out(r) for r in db().execute("SELECT * FROM parts ORDER BY kind, value, name COLLATE NOCASE")]


def project_lines(pr):
    out = []
    for r in db().execute("SELECT * FROM lines WHERE project_id=? ORDER BY id", (pr["id"],)):
        ln = dict(r)
        ln["refs"], ln["specs"] = json.loads(ln["refs"]), json.loads(ln["specs"])
        ln["qty"] *= pr["copies"]
        ln["project"] = pr["name"]
        out.append(ln)
    return out


def line_out(r):
    ln = r["line"]
    label = engine.fmt(ln["kind"], ln["value"]) if ln["value"] is not None else ln["text"]
    if ln["kind"] in ("resistor", "capacitor", "inductor") and ln["specs"].get("v"):
        label += f" {ln['specs']['v']:g} V"
    return dict(id=ln["id"], refs=ln["refs"], qty=ln["qty"], kind=ln["kind"], label=label or "no value",
                footprint=ln["footprint"], status=r["status"], need=r["need"], uses=r["uses"],
                override=ln["override"], project=ln["project"],
                v=ln["value"], polar=ln["specs"].get("polar"), type=engine.type_of(ln))


def state(extra=None):
    sync_places()
    parts = all_parts()
    places = [dict(r) for r in db().execute("SELECT * FROM places")]
    places.sort(key=lambda r: [(0, int(t), "") if t.isdigit() else (1, 0, t.lower())
                               for t in re.split(r"(\d+)", r["name"]) if t])      # drawer 2 before drawer 10
    where = {r["name"].lower(): r["id"] for r in places}
    have = {r["key"]: r for r in db().execute("SELECT * FROM sheets")}
    for p in parts:
        p["place_id"] = where.get(p["location"].lower())
        p["number"] = sheets.number(p)
        s = have.get(sheets.key(p))
        p["sheet"] = dict(url=f"/datasheets/{s['file']}", source=s["source"]) if s else None
    projects, open_lines = [], []
    for r in db().execute("SELECT * FROM projects ORDER BY built IS NOT NULL, id DESC"):
        pr = dict(r)
        pr.pop("used")
        lines = project_lines(pr)
        if pr["built"]:
            pr["lines"] = [line_out(dict(line=ln, status="built", need=0, uses=[])) for ln in lines]
        else:
            res, _ = engine.cover(lines, parts)
            pr["lines"] = [line_out(x) for x in res]
            open_lines.append(lines)
        projects.append(pr)
    shared, _ = engine.cover([ln for group in reversed(open_lines) for ln in group], parts)
    out = dict(parts=parts, projects=projects, shopping=shopping(shared), places=places,
               boards=[dict(r) for r in db().execute("SELECT * FROM boards ORDER BY id DESC")],
               labels=len(waiting()), locked=bool(PASSWORD))
    out.update(extra or {})
    return jsonify(out)


def shopping(results):
    """What every open project together still lacks. `subs` counts pieces that
    are only covered by a substitute."""
    items = {}
    for r in results:
        ln = r["line"]
        subs = sum(u["n"] for u in r["uses"] if not u["exact"])
        if r["status"] in ("have", "skip", "unset") or not r["need"] + subs:
            continue
        o = line_out(r)
        pkg = engine.mount(ln["footprint"]) or ""
        key = (ln["kind"], o["label"].lower(), pkg)
        it = items.setdefault(key, dict(kind=ln["kind"], label=o["label"], need=0, subs=0,
                                        footprint=ln["footprint"], projects=[],
                                        v=ln["value"], type=o["type"], smd=pkg == "smd", polar=ln["specs"].get("polar")))
        it["need"] += r["need"]
        it["subs"] += subs
        if ln["project"] not in it["projects"]:
            it["projects"].append(ln["project"])
    order = {k: i for i, k in enumerate(engine.KINDS)}
    return sorted(items.values(), key=lambda i: (order.get(i["kind"], 99), i["label"]))


@app.get("/api/types")
def types():
    return jsonify(catalog.public())


@app.get("/api/state")
def get_state():
    return state()


# --- parts ------------------------------------------------------------------

def body():
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        abort(400)
    return d


@app.errorhandler(400)
def bad_request(e):
    return fail("The request was not readable. Reload the page and try again.")


def as_qty(v):
    if v in (None, ""):
        return None
    try:
        v = int(v)
    except (TypeError, ValueError, OverflowError):
        abort(400)
    return max(0, min(v, 1_000_000))


def picked(d):
    """A type picked by hand, or None to work it out."""
    t = d.get("type") or None
    if t is not None and t not in catalog.TYPES:
        abort(400)
    return t


@app.post("/api/parse")
def parse():
    d = body()
    p = engine.place(engine.parse_part(str(d.get("text", ""))[:300], picked(d)))
    p["about"] = engine.describe(p)
    if p["kind"] == "transistor":
        p["pins"] = engine.transistor_info(p["name"], p["specs"])["pins"]
    return jsonify(p)


def add_line(text, board_id, force=None, here=""):
    p = engine.parse_part(text, force)
    p["location"] = p["location"] or here
    return add_part(p, board_id)


def same_specs(kind, a, b):
    """BC547C and "BC547C NPN TO92" are the same part; 10k and "10k 0603" may not be."""
    loose = {"tech", "type", "polar"} | ({"pkg"} if kind in ("transistor", "diode", "ic") else set())
    return all(a.get(k) == b.get(k) for k in set(a) | set(b) if not (k in loose and (k not in a or k not in b)))


def add_part(p, board_id=None):
    if not p["desc"]:
        return None
    if not board_id and p["qty"]:                         # same thing again: count it up
        for r in db().execute("SELECT * FROM parts WHERE kind=? AND name=? AND board_id IS NULL "
                              "AND qty IS NOT NULL", (p["kind"], p["name"])):
            same_place = not p["location"] or r["location"].lower() == p["location"].lower()
            if same_specs(p["kind"], json.loads(r["specs"]), p["specs"]) and same_place:
                db().execute("UPDATE parts SET qty=qty+? WHERE id=?", (p["qty"], r["id"]))
                return r["id"], True
    cur = db().execute(
        "INSERT INTO parts(kind,name,value,specs,desc,qty,location,board_id,created) VALUES(?,?,?,?,?,?,?,?,?)",
        (p["kind"], p["name"], p["value"], json.dumps(p["specs"]), p["desc"], p["qty"],
         p["location"], board_id, now()))
    return cur.lastrowid, False


@app.post("/api/parts")
def add_parts():
    d = body()
    board = d.get("board_id")
    if board is not None:
        db().execute("SELECT 1 FROM boards WHERE id=?", (board,)).fetchone() or abort(404)
    lines = [x.strip()[:300] for x in str(d.get("text", "")).splitlines()]
    lines = [x for x in lines if x and not x.startswith("#")][:1000]
    if not lines:
        return fail("Type a part first, for example: 100nF 50V x20 @drawer 3")
    done, force = [], picked(d) if len(lines) == 1 else None
    here = str(d.get("location", "")).strip()[:200]
    with db():
        for t in lines:
            m = re.fullmatch(r"\[(.*)\]", t)               # [Beko TV board] starts a salvaged board
            if m:
                name = m[1].strip()[:200]
                have = db().execute("SELECT id FROM boards WHERE name=? COLLATE NOCASE", (name,)).fetchone()
                board = None if not name else have["id"] if have else db().execute(
                    "INSERT INTO boards(name,created) VALUES(?,?)", (name, now())).lastrowid
                continue
            done += [x for x in [add_line(t, board, force, here)] if x]
    if not done:
        return fail("There is a place or a count, but no part name.")
    return state(dict(added=[i for i, _ in done], merged=sum(m for _, m in done)))


@app.post("/api/orders")
def read_order():
    if request.mimetype == "application/pdf":
        rows = orders.read(orders.pdf_text(request.get_data())[:400_000])
        if not rows:
            return fail("No parts found in that PDF. Copy the item lines from the order email instead.")
        return jsonify(rows=rows)
    rows = orders.read(str(body().get("text", ""))[:200_000])
    if not rows:
        return fail("No parts with counts found in that text. If it comes from a PDF, choose the PDF instead.")
    return jsonify(rows=rows)


@app.post("/api/parts/batch")
def add_batch():
    d = body()
    items, here = d.get("items"), str(d.get("location", "")).strip()[:200]
    if not isinstance(items, list) or not items or not all(isinstance(x, dict) for x in items):
        return fail("Tick at least one part.")
    done = []
    with db():
        for x in items[:300]:
            p = engine.read_desc(str(x.get("desc", ""))[:300])
            p.update(qty=as_qty(x.get("qty")), location=here)
            done += [r for r in [add_part(p)] if r]
    if not done:
        return fail("The ticked lines have no names.")
    return state(dict(added=[i for i, _ in done], merged=sum(m for _, m in done)))


@app.patch("/api/parts/<int:i>")
def edit_part(i):
    r = db().execute("SELECT * FROM parts WHERE id=?", (i,)).fetchone() or abort(404)
    d, new = body(), dict(r)
    if "desc" in d or "type" in d:
        force = picked(d) if "type" in d else json.loads(r["specs"]).get("type")
        p = engine.read_desc(str(d.get("desc", r["desc"]))[:300], force)
        if not p["desc"]:
            return fail("The part needs a name or value.")
        new.update(kind=p["kind"], name=p["name"], value=p["value"],
                   specs=json.dumps(p["specs"]), desc=p["desc"])
    if "qty" in d:
        new["qty"] = as_qty(d["qty"])
    for k in ("location", "notes"):
        if k in d:
            new[k] = str(d[k])[:2000].strip()
    with db():
        db().execute("UPDATE parts SET kind=?,name=?,value=?,specs=?,desc=?,qty=?,location=?,notes=? WHERE id=?",
                     (*[new[k] for k in ("kind", "name", "value", "specs", "desc", "qty", "location", "notes")], i))
        if "step" in d:
            db().execute("UPDATE parts SET qty=MAX(0,COALESCE(qty,0)+?) WHERE id=?",
                         (1 if d["step"] == 1 else -1, i))
        if d.get("loose"):                                # desoldered from its board
            b = db().execute("SELECT name FROM boards WHERE id=?", (r["board_id"],)).fetchone()
            db().execute("UPDATE parts SET board_id=NULL, notes=TRIM(notes||?) WHERE id=?",
                         (f" From {b['name']}." if b else "", i))
    return state()


@app.delete("/api/parts/<int:i>")
def del_part(i):
    r = db().execute("SELECT photo FROM parts WHERE id=?", (i,)).fetchone() or abort(404)
    drop_sheet(f"#{i}")
    with db():
        db().execute("DELETE FROM parts WHERE id=?", (i,))
        db().execute("DELETE FROM print_list WHERE kind='part' AND ref=?", (i,))
    drop_photo(r["photo"])
    return state()


# --- places and labels ------------------------------------------------------

def part_ids(d, key):
    ids = d.get(key)
    if ids is None:
        return None
    if not isinstance(ids, list) or not all(type(x) is int for x in ids):
        abort(400)
    return list(dict.fromkeys(ids))[:500]


def put_in(name, ids):
    """Loose parts get this place. Parts soldered on a board stay where they are."""
    db().executemany("UPDATE parts SET location=? WHERE id=? AND board_id IS NULL", [(name, i) for i in ids])


@app.post("/api/places")
def add_place():
    d = body()
    parts = part_ids(d, "parts") or []
    name = str(d.get("name", "")).strip()[:200]
    if not name:
        return fail("Give the place a name, for example: drawer 3")
    if d.get("fresh") and db().execute("SELECT 1 FROM places WHERE name=?", (name,)).fetchone():
        return fail(f"There is already a place called {name}. Use another name.")
    with db():
        db().execute("INSERT OR IGNORE INTO places(name,notes,created) VALUES(?,?,?)",
                     (name, str(d.get("notes", ""))[:2000], now()))
        put_in(db().execute("SELECT name FROM places WHERE name=?", (name,)).fetchone()["name"], parts)
    return state(dict(place=db().execute("SELECT id FROM places WHERE name=?", (name,)).fetchone()["id"]))


@app.patch("/api/places/<int:i>")
def edit_place(i):
    d = body()
    r = db().execute("SELECT * FROM places WHERE id=?", (i,)).fetchone() or abort(404)
    name = str(d.get("name", r["name"])).strip()[:200] or r["name"]
    only, more = part_ids(d, "parts"), part_ids(d, "add") or []
    if db().execute("SELECT 1 FROM places WHERE name=? AND id<>?", (name, i)).fetchone():
        return fail(f"There is already a place called {name}.")
    with db():
        db().execute("UPDATE places SET name=?,notes=? WHERE id=?", (name, str(d.get("notes", r["notes"]))[:2000], i))
        if only is None:
            db().execute("UPDATE parts SET location=? WHERE location=? COLLATE NOCASE", (name, r["name"]))
        else:                                             # the whole content of the box was given
            db().execute("UPDATE parts SET location='' WHERE location=? COLLATE NOCASE", (r["name"],))
        put_in(name, (only or []) + more)
    return state()


@app.delete("/api/places/<int:i>")
def del_place(i):
    r = db().execute("SELECT * FROM places WHERE id=?", (i,)).fetchone() or abort(404)
    with db():
        db().execute("UPDATE parts SET location='' WHERE location=? COLLATE NOCASE", (r["name"],))
        db().execute("DELETE FROM places WHERE id=?", (i,))
        db().execute("DELETE FROM print_list WHERE kind='box' AND ref=?", (i,))
    return state()


def qr(text):
    import segno
    code = segno.make(text, error="m", mode="byte", encoding="utf-8", micro=False, boost_error=False)
    path = "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(code.matrix) for x, on in enumerate(row) if on)
    return dict(size=len(code.matrix), path=path)


def waiting():
    """Labels on the print sheet, oldest first, without things deleted since."""
    return [(r["kind"], r["ref"]) for r in db().execute(
        "SELECT kind, ref FROM print_list WHERE (kind='box' AND ref IN (SELECT id FROM places)) "
        "OR (kind='part' AND ref IN (SELECT id FROM parts)) ORDER BY added, rowid")]


@app.post("/api/print-list")
def add_labels():
    d = body()
    want = [("box", i) for i in part_ids(d, "boxes") or []] + [("part", i) for i in part_ids(d, "parts") or []]
    before = len(waiting())
    with db():
        db().executemany("INSERT OR IGNORE INTO print_list(kind,ref,added) VALUES(?,?,?)", [(*w, now()) for w in want])
    return state(dict(new=len(waiting()) - before))


@app.delete("/api/print-list")
def remove_labels():
    """Takes off only the labels named, so one added meanwhile on the phone stays."""
    d = body()
    gone = [("box", i) for i in part_ids(d, "boxes") or []] + [("part", i) for i in part_ids(d, "parts") or []]
    with db():
        db().executemany("DELETE FROM print_list WHERE kind=? AND ref=?", gone)
    return jsonify(left=len(waiting()))


BAD_SIZE = "A label can be 20 to 190 mm wide and 15 to 270 mm high."


def good_size(w, h):
    return all(type(x) in (int, float) for x in (w, h)) and 20 <= w <= 190 and 15 <= h <= 270


@app.put("/api/print-list")
def size_one_label():
    """A size for one label on the sheet. Without a size it follows the rest again."""
    d = body()
    kind, i, w, h = (d.get(k) for k in ("kind", "id", "w", "h"))
    if kind not in ("box", "part") or type(i) is not int:
        return fail("Choose a label.")
    if not (w is None and h is None) and not good_size(w, h):
        return fail(BAD_SIZE)
    with db():
        if not db().execute("UPDATE print_list SET w=?, h=? WHERE kind=? AND ref=?", (w, h, kind, i)).rowcount:
            return fail("This label is no longer on the print sheet.", 404)
    return jsonify(w=w, h=h)


@app.get("/api/label-size")
def get_label_size():
    """Kept here, so a size set on the phone is used when printing from a computer."""
    r = db().execute("SELECT value FROM settings WHERE key='label_size'").fetchone()
    w, h = json.loads(r["value"]) if r else (60, 25)
    return jsonify(w=w, h=h)


@app.put("/api/label-size")
def set_label_size():
    d = body()
    w, h = d.get("w"), d.get("h")
    if not good_size(w, h):
        return fail(BAD_SIZE)
    with db():
        db().execute("INSERT OR REPLACE INTO settings(key,value) VALUES('label_size',?)", (json.dumps([w, h]),))
    return jsonify(w=w, h=h)


@app.get("/api/labels")
def labels():
    """Codes hold only what the thing is, never an address, so they outlive any change of network.
    Without ids it gives the labels on the print sheet."""
    asked = {k: [int(x) for x in request.args.get(k, "").split(",") if x.isdigit()][:500] for k in ("boxes", "parts")}
    sizes = {}
    if not request.args:
        sizes = {(r["kind"], r["ref"]): dict(w=r["w"], h=r["h"]) for r in db().execute("SELECT * FROM print_list WHERE w IS NOT NULL")}
        asked = dict(boxes=[i for k, i in waiting() if k == "box"], parts=[i for k, i in waiting() if k == "part"])
    ids = asked.get
    out = []
    for i in ids("boxes"):
        r = db().execute("SELECT * FROM places WHERE id=?", (i,)).fetchone()
        if r:
            code = f"DRAWER:BOX:{i}:{r['name'][:40]}"
            inside = [x["name"] for x in db().execute("SELECT name FROM parts WHERE location=? COLLATE NOCASE "
                                                      "AND board_id IS NULL ORDER BY name COLLATE NOCASE", (r["name"],))]
            sub = r["notes"][:60] or ", ".join(inside[:6]) + (f" and {len(inside) - 6} more" if len(inside) > 6 else "")
            out.append(dict(kind="box", id=i, title=r["name"], sub=sub, code=code, **qr(code), **sizes.get(("box", i), {})))
    for i in ids("parts"):
        r = db().execute("SELECT * FROM parts WHERE id=?", (i,)).fetchone()
        if r:
            p = part_out(r)
            code = f"DRAWER:PART:{i}:{p['name'][:40]}"
            out.append(dict(kind="part", id=i, title=p["name"], sub=p["about"], code=code, **qr(code), **sizes.get(("part", i), {})))
    return jsonify(out)


# --- datasheets -------------------------------------------------------------

@app.get("/datasheets/<name>")
def datasheet(name):
    r = db().execute("SELECT key FROM sheets WHERE file=?", (name,)).fetchone() or abort(404)
    nice = re.sub(r"[^\w.-]+", "", r["key"]) or "datasheet"
    return send_from_directory(SHEETS, name, mimetype="application/pdf", download_name=f"{nice}.pdf")


def keep_sheet(k, data, source):
    name = f"{re.sub(r'[^A-Za-z0-9]+', '', k)[:40] or 'part'}-{secrets.token_hex(5)}.pdf"
    with open(os.path.join(SHEETS, name), "wb") as f:
        f.write(data)
    drop_sheet(k)
    with db():
        db().execute("INSERT INTO sheets(key,file,source,created) VALUES(?,?,?,?)", (k, name, source, now()))


def drop_sheet(k):
    r = db().execute("SELECT file FROM sheets WHERE key=?", (k,)).fetchone()
    if r:
        with db():
            db().execute("DELETE FROM sheets WHERE key=?", (k,))
        try:
            os.remove(os.path.join(SHEETS, os.path.basename(r["file"])))
        except OSError:
            pass


def one_part(i):
    return part_out(db().execute("SELECT * FROM parts WHERE id=?", (i,)).fetchone() or abort(404))


@app.post("/api/parts/<int:i>/datasheet")
def get_sheet(i):
    p = one_part(i)
    if request.mimetype != "application/json":            # an uploaded file
        data = request.get_data()
        sheets.check_pdf(data)
        keep_sheet(sheets.key(p), data, "Uploaded")
        return state()
    url = str(body().get("url", "")).strip()
    if url:
        keep_sheet(sheets.key(p), sheets.fetch(url, 25), urlsplit(url).hostname or "")
        return state()
    num = sheets.number(p)
    if not num:
        return fail("This part has no part number to look for. Paste a link or upload the PDF.")
    end = time.monotonic() + 40
    for link in sheets.candidates(num):
        if time.monotonic() > end:
            break
        try:
            data = sheets.fetch(link, 8)
        except sheets.SheetError:
            continue
        keep_sheet(sheets.key(p), data, urlsplit(link).hostname)
        return state()
    return fail(f"No datasheet for {num} on the sites Drawer checks. Use “Search the web”, then paste the link here.")


@app.delete("/api/parts/<int:i>/datasheet")
def del_sheet(i):
    drop_sheet(sheets.key(one_part(i)))
    return state()


# --- salvaged boards --------------------------------------------------------

@app.post("/api/boards")
def add_board():
    d = body()
    name = str(d.get("name", "")).strip()[:200]
    if not name:
        return fail("Give the board a name, for example: Beko TV main board")
    with db():
        i = db().execute("INSERT INTO boards(name,notes,created) VALUES(?,?,?)",
                         (name, str(d.get("notes", ""))[:2000], now())).lastrowid
        for t in str(d.get("parts", "")).splitlines()[:1000]:
            if t.strip():
                add_line(t.strip()[:300], i)
    return state(dict(board=i))


@app.patch("/api/boards/<int:i>")
def edit_board(i):
    d = body()
    r = db().execute("SELECT * FROM boards WHERE id=?", (i,)).fetchone() or abort(404)
    name = str(d.get("name", r["name"])).strip()[:200] or r["name"]
    with db():
        db().execute("UPDATE boards SET name=?,notes=? WHERE id=?",
                     (name, str(d.get("notes", r["notes"]))[:2000], i))
    return state()


@app.delete("/api/boards/<int:i>")
def del_board(i):
    r = db().execute("SELECT photo FROM boards WHERE id=?", (i,)).fetchone() or abort(404)
    pics = [x["photo"] for x in db().execute("SELECT photo FROM parts WHERE board_id=?", (i,))]
    with db():
        db().execute("DELETE FROM boards WHERE id=?", (i,))
    for p in pics + [r["photo"]]:
        drop_photo(p)
    return state()


# --- projects ---------------------------------------------------------------

def put_lines(pid, lines, keep=None):
    for ln in lines:
        ov = (keep or {}).get((ln["kind"], ln["text"], ",".join(ln["refs"])))
        db().execute("INSERT INTO lines(project_id,refs,qty,kind,text,value,specs,footprint,override) "
                     "VALUES(?,?,?,?,?,?,?,?,?)",
                     (pid, json.dumps(ln["refs"]), ln["qty"], ln["kind"], ln["text"], ln["value"],
                      json.dumps(ln["specs"]), ln["footprint"], ov))


def read_upload(d):
    files = d.get("files")
    if not isinstance(files, list) or not files:
        abort(400)
    return kicad.read_files([(str(f.get("name", "")), str(f.get("text", ""))) for f in files[:50]
                             if isinstance(f, dict)])


@app.post("/api/projects")
def add_project():
    d = body()
    lines = read_upload(d)
    name = str(d.get("name", "")).strip()[:200] or "Project"
    with db():
        pid = db().execute("INSERT INTO projects(name,created) VALUES(?,?)", (name, now())).lastrowid
        put_lines(pid, lines)
    return state(dict(project=pid))


@app.patch("/api/projects/<int:i>")
def edit_project(i):
    r = db().execute("SELECT * FROM projects WHERE id=?", (i,)).fetchone() or abort(404)
    d = body()
    if r["built"] and ("files" in d or "copies" in d):
        return fail("This project is marked as built. Undo that first.")
    lines = read_upload(d) if "files" in d else None
    name = str(d.get("name", r["name"])).strip()[:200] or r["name"]
    copies = max(1, min(as_qty(d.get("copies", r["copies"])) or 1, 1000))
    with db():
        db().execute("UPDATE projects SET name=?,copies=? WHERE id=?", (name, copies, i))
        if lines is not None:
            keep = {(x["kind"], x["text"], ",".join(json.loads(x["refs"]))): x["override"]
                    for x in db().execute("SELECT * FROM lines WHERE project_id=?", (i,)) if x["override"]}
            db().execute("DELETE FROM lines WHERE project_id=?", (i,))
            put_lines(i, lines, keep)
    return state()


@app.delete("/api/projects/<int:i>")
def del_project(i):
    with db():
        db().execute("DELETE FROM projects WHERE id=?", (i,)).rowcount or abort(404)
    return state()


@app.patch("/api/lines/<int:i>")
def edit_line(i):
    ov = body().get("override")
    if ov not in (None, "have", "skip"):
        abort(400)
    with db():
        db().execute("UPDATE lines SET override=? WHERE id=?", (ov, i)).rowcount or abort(404)
    return state()


@app.post("/api/projects/<int:i>/built")
def built(i):
    r = db().execute("SELECT * FROM projects WHERE id=? AND built IS NULL", (i,)).fetchone() or abort(404)
    parts = all_parts()
    _, left = engine.cover(project_lines(dict(r)), parts)
    used = {p["id"]: p["qty"] - int(left[p["id"]]) for p in parts
            if p["qty"] is not None and left[p["id"]] != math.inf and left[p["id"]] != p["qty"]}
    with db():
        for pid, n in used.items():
            db().execute("UPDATE parts SET qty=MAX(0,qty-?) WHERE id=?", (n, pid))
        db().execute("UPDATE projects SET built=?,used=? WHERE id=?", (now(), json.dumps(used), i))
    return state()


@app.post("/api/projects/<int:i>/unbuilt")
def unbuilt(i):
    r = db().execute("SELECT * FROM projects WHERE id=? AND built IS NOT NULL", (i,)).fetchone() or abort(404)
    with db():
        for pid, n in json.loads(r["used"] or "{}").items():
            db().execute("UPDATE parts SET qty=COALESCE(qty,0)+? WHERE id=?", (n, int(pid)))
        db().execute("UPDATE projects SET built=NULL,used=NULL WHERE id=?", (i,))
    return state()


# --- getting data out -------------------------------------------------------

def safe_cell(v):
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


@app.get("/api/parts.csv")
def parts_csv():
    boards = {r["id"]: r["name"] for r in db().execute("SELECT * FROM boards")}
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow(["Type", "Name", "Details", "Quantity", "Place", "Salvage board", "Typed as", "Notes"])
    for p in all_parts():
        w.writerow([safe_cell(x) for x in (catalog.TYPES[p["type"]]["name"], p["name"], p["about"], p["qty"], p["location"],
                                           boards.get(p["board_id"], ""), p["desc"], p["notes"])])
    return Response("\ufeff" + f.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=parts.csv"})


@app.get("/api/backup.db")
def backup():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        dst = sqlite3.connect(path)
        db().backup(dst)
        dst.close()
        with open(path, "rb") as f:
            data = io.BytesIO(f.read())
    finally:
        os.remove(path)
    return send_file(data, as_attachment=True, download_name=f"drawer-{datetime.now():%Y-%m-%d}.db")


@app.get("/health")
def health():
    db().execute("SELECT 1")
    return "drawer ok"                                    # the Android app looks for this
