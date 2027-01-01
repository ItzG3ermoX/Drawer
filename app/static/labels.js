"use strict";
const $ = s => document.querySelector(s), esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const app = +(navigator.userAgent.match(/DrawerApp\/(\d+)/) || [])[1] || 0;
const sheet = !location.search;                            // no ids: the shared print sheet
const PAGE = {w:194, h:281};                                // A4 without its margins, in mm
let list = null, size = {w:60, h:25}, chosen = "";              // chosen: the label whose own size is being changed
const key = l => l.kind + l.id, sizeOf = l => l.w ? {w:l.w, h:l.h} : size, mm = z => `${z.w} × ${z.h} mm`;
const okSize = (w, h) => w >= 20 && w <= 190 && h >= 15 && h <= 270, BAD = "A label can be 20 to 190 mm wide and 15 to 270 mm high.";
/* Puts labels into rows and rows onto pages. Same sizes stay together, tallest first, so rows can be cut straight.
   Neighbours share their cutting line, 0.2 mm. */
function arrange(items) {
  const pages = []; let row = null, x = 0, y = 0;
  for (const t of [...items].sort((a, b) => b.h - a.h || b.w - a.w)) {
    if (!row || x + t.w - .2 > PAGE.w + 1e-6) {
      if (!pages.length || y + t.h - .2 > PAGE.h + 1e-6) { pages.push([]); y = 0; }
      pages.at(-1).push(row = []); x = 0; y += t.h - .2;
    }
    row.push(t); x += t.w - .2;
  }
  return pages;
}
function label(l, i) {
  const size = sizeOf(l), d = document.createElement("div"), side = size.w / size.h >= 1.6;      // wide: text beside the code, else below it
  d.className = "lab" + (side ? "" : " tall") + (sheet && key(l) === chosen ? " on" : "");
  d.style.width = size.w + "mm"; d.style.height = size.h + "mm";
  const qr = side ? Math.min(size.h - 2.4, size.w * .45) : Math.min(size.w - 2.4, (size.h - 2.4) * .68);
  d.innerHTML = `<svg viewBox="-2 -2 ${l.size + 4} ${l.size + 4}" shape-rendering="crispEdges"><path d="${l.path}"/></svg><div><b>${esc(l.title)}</b><small>${esc(l.sub)}</small></div>${sheet ? `<button class="pick" data-i="${i}" aria-label="Change the size of ${esc(l.title)}"></button><button class="off" data-i="${i}" aria-label="Take ${esc(l.title)} off the sheet">×</button>` : ""}`;
  d.firstChild.style.width = d.firstChild.style.height = qr + "mm";
  return d;
}
/* Largest text that fits. The small line goes first if there is no room. */
function fit(d, size) {
  const t = d.querySelector("div"), b = t.querySelector("b"), s = t.querySelector("small");
  const over = () => t.scrollHeight > t.clientHeight + 1 || t.scrollWidth > t.clientWidth + 1;
  const most = Math.min(7.5, Math.max(3.2, Math.min(size.h * .2, size.w * .12)));
  for (const small of [true, false]) {
    s.hidden = !small || !s.textContent;
    for (let f = most; f >= (small ? Math.max(2.2, most * .75) : 1.6); f -= .2) {
      b.style.fontSize = f + "mm"; s.style.fontSize = Math.max(1.7, f * .58) + "mm";
      if (!over()) return;
    }
  }
}
function draw() {
  if (!list) return;
  const n = Math.min(20, Math.max(1, +$("#n").value || 1)), all = list.length * n, box = $("#sheet"), own = list.filter(l => l.w).length;
  const items = list.flatMap((l, i) => Array.from({length:n}, (_, c) => ({...sizeOf(l), l, i, c}))), plan = arrange(items), pages = plan.length;
  const el = (cls, to) => { const d = document.createElement("div"); d.className = cls; to.append(d); return d; };
  let last = null;
  box.replaceChildren();
  for (const rows of plan) {
    const page = el("page", box);
    for (const r of rows) {
      const row = el("row", page);
      for (const t of r) {
        if (t.c) { const x = last.cloneNode(true); x.querySelector(".off")?.remove(); row.append(x); }
        else { row.append(last = label(t.l, t.i)); fit(last, t); }
      }
    }
  }
  let more = 0;
  while (all && arrange([...items, ...Array(more + 1).fill(size)]).length === pages) more++;
  if (!all) box.innerHTML = `<p class="page">${sheet ? "The print sheet is empty. Open a part or place, tap “QR code”, then “Add to print sheet”." : "Nothing to print. Go back and choose a place or part."}</p>`;
  $("#print").disabled = !all; $("#clear").hidden = !sheet || !all;
  $("#info").textContent = !all ? "" : `${all} ${all === 1 ? "label" : "labels"} on ${pages} A4 ${pages === 1 ? "page" : "pages"}. ` + (more ? `Room for ${more} more at ${mm(size)}. ` : "") + (own ? `${own} ${own === 1 ? "label has its" : "labels have their"} own size. ` : "") + "Print at 100 %, not “fit to page”." + (sheet ? " Tap a label to change only its size." : "");
  if (chosen && !list.some(l => key(l) === chosen)) closeOne();
}
function showSize(own) {
  const now = `${size.w}x${size.h}`, known = !own && [...$("#size").options].some(o => o.value === now);
  $("#size").value = known ? now : "own"; $("#own").hidden = known; $("#w").value = size.w; $("#h").value = size.h;
}
async function setSize(w, h, own) {
  if (!okSize(w, h)) { $("#info").textContent = BAD; return; }
  size = {w, h}; showSize(own); draw(); if (chosen) fillOne();
  try { await fetch("/api/label-size", {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify(size)}); } catch { /* still right on this screen */ }
}
/* One label with a size of its own */
const theOne = () => list.find(l => key(l) === chosen);
function fillOne(own) {
  const l = theOne(), z = sizeOf(l), now = `${z.w}x${z.h}`, known = new Map([...$("#size").options].filter(o => o.value !== "own").map(o => [o.value, o.text]));
  for (const s of [size, ...list.filter(x => x.w)]) if (!known.has(`${s.w}x${s.h}`)) known.set(`${s.w}x${s.h}`, mm(s));      // sizes already used here
  $("#onesize").replaceChildren(new Option(`Same as the rest, ${mm(size)}`, "same"), ...[...known].map(([v, t]) => new Option(t, v)), new Option("Another size", "own"));
  $("#onesize").value = own ? "own" : l.w ? now : "same";
  $("#oneown").hidden = !own; $("#onew").value = z.w; $("#oneh").value = z.h;
  $("#onename").textContent = l.title; $("#onemsg").textContent = "";
}
function openOne(i) {
  chosen = key(list[i]); $("#one").hidden = false; document.body.classList.add("sizing"); fillOne(); draw(); seeOne(); $("#onesize").focus({preventScroll:true});
}
function closeOne() { chosen = ""; $("#one").hidden = true; document.body.classList.remove("sizing"); document.querySelectorAll(".lab.on").forEach(d => d.classList.remove("on")); }
const seeOne = () => $(".lab.on")?.scrollIntoView({block:"nearest"});
async function sizeOne(w, h, own) {
  if (w !== null && !okSize(w, h)) { $("#onemsg").textContent = BAD; return; }
  const l = theOne(), was = [l.w, l.h];
  [l.w, l.h] = [w, h]; fillOne(own); draw(); seeOne();
  let wrong = "";
  try {
    const r = await fetch("/api/print-list", {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify({kind:l.kind, id:l.id, w, h})});
    if (!r.ok) wrong = (await r.json()).error || "The size was not saved.";
  } catch { wrong = "No connection to the server. The size was not saved."; }
  if (wrong) { [l.w, l.h] = was; draw(); if (chosen === key(l)) { fillOne(own); $("#onemsg").textContent = wrong; } }
}
async function load() {
  try {
    const r = await fetch("/api/labels" + location.search);
    if (r.status === 401) { location.href = "/login"; return; }
    if (!r.ok) throw 0;
    list = await r.json();
    const z = await fetch("/api/label-size");
    if (z.ok && !$("#own").contains(document.activeElement)) { size = await z.json(); showSize(!$("#own").hidden); }
    await document.fonts.load("600 20px BarlowSC"); draw();
  } catch { $("#info").textContent = "No connection to the server. Reload the page to try again."; }
}
async function takeOff(items) {
  try {
    const ids = k => items.filter(l => l.kind === k).map(l => l.id);
    const r = await fetch("/api/print-list", {method:"DELETE", headers:{"Content-Type":"application/json"}, body:JSON.stringify({boxes:ids("box"), parts:ids("part")})});
    if (!r.ok) throw 0;
    await load();
  } catch { $("#info").textContent = "No connection to the server. Nothing was removed."; }
}
$("#size").onchange = () => { const v = $("#size").value; if (v === "own") { $("#own").hidden = false; $("#w").focus(); $("#w").select(); } else setSize(...v.split("x").map(Number)); };
$("#w").onchange = $("#h").onchange = () => setSize(+$("#w").value, +$("#h").value, true);
$("#n").oninput = draw;
$("#sheet").onclick = e => { const b = e.target.closest(".off"); if (b) return takeOff([list[b.dataset.i]]); const p = e.target.closest(".pick"); if (p) openOne(p.dataset.i); };
$("#onesize").onchange = () => { const v = $("#onesize").value; if (v === "own") { $("#oneown").hidden = false; $("#onew").focus(); $("#onew").select(); } else v === "same" ? sizeOne(null, null) : sizeOne(...v.split("x").map(Number)); };
$("#onew").onchange = $("#oneh").onchange = () => sizeOne(+$("#onew").value, +$("#oneh").value, true);
$("#onedone").onclick = closeOne;
document.addEventListener("keydown", e => { if (e.key === "Escape" && chosen) closeOne(); });
$("#clear").onclick = () => { if (confirm("Empty the print sheet? The QR codes you already printed keep working.")) takeOff(list); };
$("#back").onclick = () => history.length > 1 ? history.back() : location.href = "/#places";
$("#print").onclick = () => app >= 2 ? location.href = "drawer://print" : app ? alert("Open this page in a browser on your computer to print.") : print();
document.addEventListener("visibilitychange", () => { if (!document.hidden && sheet) load(); });
load();
