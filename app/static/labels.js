"use strict";
const $ = s => document.querySelector(s), esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const app = +(navigator.userAgent.match(/DrawerApp\/(\d+)/) || [])[1] || 0;
const sheet = !location.search;                            // no ids: the shared print sheet
const ROOM = {s:68, m:33, l:14};                           // labels on one A4
const keep = {get(){try{return localStorage.getItem("labelsize")}catch{return null}}, set(v){try{localStorage.setItem("labelsize", v)}catch{}}};
let list = null;
if (ROOM[keep.get()]) $("#size").value = keep.get();
function draw() {
  if (!list) return;
  const n = Math.min(20, Math.max(1, +$("#n").value || 1)), all = list.length * n, room = ROOM[$("#size").value], pages = Math.ceil(all / room);
  $("#sheet").innerHTML = list.flatMap((l, i) => Array.from({length:n}, (_, c) => `<div class="lab ${$("#size").value}${l.title.length > 44 ? " xlong" : l.title.length > 24 ? " long" : ""}"><svg viewBox="-2 -2 ${l.size + 4} ${l.size + 4}" shape-rendering="crispEdges"><path d="${l.path}"/></svg><div><b>${esc(l.title)}</b><small>${esc(l.sub)}</small></div>${sheet && !c ? `<button class="off" data-i="${i}" aria-label="Take ${esc(l.title)} off the sheet">×</button>` : ""}</div>`)).join("")
    || `<p>${sheet ? "The print sheet is empty. Open a part or place, tap “QR code”, then “Add to print sheet”." : "Nothing to print. Go back and choose a place or part."}</p>`;
  $("#print").disabled = !all; $("#clear").hidden = !sheet || !all;
  $("#info").textContent = !all ? "" : `${all} ${all === 1 ? "label" : "labels"} on ${pages} A4 ${pages === 1 ? "page" : "pages"}. ` + (pages * room > all ? `Room for ${pages * room - all} more at this size. ` : "") + "Print at 100 %, not “fit to page”.";
}
async function load() {
  try {
    const r = await fetch("/api/labels" + location.search);
    if (r.status === 401) { location.href = "/login"; return; }
    if (!r.ok) throw 0;
    list = await r.json(); draw();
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
$("#size").onchange = () => { keep.set($("#size").value); draw(); };
$("#n").oninput = draw;
$("#sheet").onclick = e => { const b = e.target.closest(".off"); if (b) takeOff([list[b.dataset.i]]); };
$("#clear").onclick = () => { if (confirm("Empty the print sheet? The QR codes you already printed keep working.")) takeOff(list); };
$("#back").onclick = () => history.length > 1 ? history.back() : location.href = "/#places";
$("#print").onclick = () => app >= 2 ? location.href = "drawer://print" : app ? alert("Open this page in a browser on your computer to print.") : print();
document.addEventListener("visibilitychange", () => { if (!document.hidden && sheet) load(); });
load();
