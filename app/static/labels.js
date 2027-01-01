"use strict";
const $ = s => document.querySelector(s), esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const app = +(navigator.userAgent.match(/DrawerApp\/(\d+)/) || [])[1] || 0;
const sheet = !location.search;                            // no ids: the shared print sheet
const PAGE = {w:194, h:281};                                // A4 without its margins, in mm
let list = null, size = {w:60, h:25};
/* How many fit on a page. Neighbours share their cutting line, 0.2 mm. */
const room = () => Math.floor(PAGE.w / (size.w - .2)) * Math.floor(PAGE.h / (size.h - .2));
function label(l, i) {
  const d = document.createElement("div"), side = size.w / size.h >= 1.6;      // wide: text beside the code, else below it
  d.className = "lab" + (side ? "" : " tall");
  d.style.width = size.w + "mm"; d.style.height = size.h + "mm";
  const qr = side ? Math.min(size.h - 2.4, size.w * .45) : Math.min(size.w - 2.4, (size.h - 2.4) * .68);
  d.innerHTML = `<svg viewBox="-2 -2 ${l.size + 4} ${l.size + 4}" shape-rendering="crispEdges"><path d="${l.path}"/></svg><div><b>${esc(l.title)}</b><small>${esc(l.sub)}</small></div>${sheet ? `<button class="off" data-i="${i}" aria-label="Take ${esc(l.title)} off the sheet">×</button>` : ""}`;
  d.firstChild.style.width = d.firstChild.style.height = qr + "mm";
  return d;
}
/* Largest text that fits. The small line goes first if there is no room. */
function fit(d) {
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
  const n = Math.min(20, Math.max(1, +$("#n").value || 1)), all = list.length * n, one = room(), pages = Math.ceil(all / one), box = $("#sheet");
  box.replaceChildren();
  list.forEach((l, i) => {
    const d = label(l, i); box.append(d); fit(d);
    for (let c = 1; c < n; c++) { const x = d.cloneNode(true); x.querySelector(".off")?.remove(); box.append(x); }
  });
  if (!all) box.innerHTML = `<p>${sheet ? "The print sheet is empty. Open a part or place, tap “QR code”, then “Add to print sheet”." : "Nothing to print. Go back and choose a place or part."}</p>`;
  $("#print").disabled = !all; $("#clear").hidden = !sheet || !all;
  $("#info").textContent = !all ? "" : `${all} ${all === 1 ? "label" : "labels"} on ${pages} A4 ${pages === 1 ? "page" : "pages"}. ` + (pages * one > all ? `Room for ${pages * one - all} more at this size. ` : "") + "Print at 100 %, not “fit to page”.";
}
function showSize(own) {
  const key = `${size.w}x${size.h}`, known = !own && [...$("#size").options].some(o => o.value === key);
  $("#size").value = known ? key : "own"; $("#own").hidden = known; $("#w").value = size.w; $("#h").value = size.h;
}
async function setSize(w, h, own) {
  if (!(w >= 20 && w <= 190 && h >= 15 && h <= 270)) { $("#info").textContent = "A label can be 20 to 190 mm wide and 15 to 270 mm high."; return; }
  size = {w, h}; showSize(own); draw();
  try { await fetch("/api/label-size", {method:"PUT", headers:{"Content-Type":"application/json"}, body:JSON.stringify(size)}); } catch { /* still right on this screen */ }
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
$("#sheet").onclick = e => { const b = e.target.closest(".off"); if (b) takeOff([list[b.dataset.i]]); };
$("#clear").onclick = () => { if (confirm("Empty the print sheet? The QR codes you already printed keep working.")) takeOff(list); };
$("#back").onclick = () => history.length > 1 ? history.back() : location.href = "/#places";
$("#print").onclick = () => app >= 2 ? location.href = "drawer://print" : app ? alert("Open this page in a browser on your computer to print.") : print();
document.addEventListener("visibilitychange", () => { if (!document.hidden && sheet) load(); });
load();
