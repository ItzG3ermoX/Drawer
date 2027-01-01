"use strict";
const $ = s => document.querySelector(s), esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const app = +(navigator.userAgent.match(/DrawerApp\/(\d+)/) || [])[1] || 0;
let list = [];
function draw() {
  const n = Math.min(20, Math.max(1, +$("#n").value || 1));
  $("#sheet").innerHTML = list.flatMap(l => Array(n).fill(`<div class="lab ${$("#size").value}"><svg viewBox="-2 -2 ${l.size + 4} ${l.size + 4}" shape-rendering="crispEdges"><path d="${l.path}"/></svg><div><b>${esc(l.title)}</b><small>${esc(l.sub)}</small></div></div>`)).join("") || "<p>Nothing to print. Go back and choose a place or part.</p>";
}
$("#size").onchange = $("#n").oninput = draw;
$("#back").onclick = () => history.length > 1 ? history.back() : location.href = "/#places";
$("#print").onclick = () => app >= 2 ? location.href = "drawer://print" : app ? alert("Open this page in a browser on your computer to print.") : print();
fetch("/api/labels" + location.search).then(r => { if (r.status === 401) location.href = "/login"; return r.json(); }).then(j => { list = j; draw(); })
  .catch(() => { $("#sheet").textContent = "No connection to the server. Reload the page to try again."; });
