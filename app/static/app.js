"use strict";
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const KIND = {resistor:"Resistors",pot:"Potentiometers and trimmers",capacitor:"Capacitors",inductor:"Coils",transistor:"Transistors",diode:"Diodes and LEDs",ic:"Chips",crystal:"Crystals and filters",fuse:"Fuses and protection",switch:"Switches and buttons",relay:"Relays",connector:"Connectors and wire",sound:"Sound",sensor:"Sensors",display:"Displays and lamps",power:"Power",module:"Modules",radio:"Radio and antennas",hardware:"Mechanical",other:"Other parts"};
let TYPES = [], T = {};
const typeName = p => T[p.type]?.name || "Other part";
const plural = (n, a, b) => `${n} ${n === 1 ? a : b || a + "s"}`;
let S = {parts:[],places:[],boards:[],projects:[],shopping:[]}, kindFilter = "", typeFilter = "", hint = null, addType = "";
const store = {get(k){try{return localStorage.getItem(k)}catch{return null}}, set(k,v){try{localStorage.setItem(k,v)}catch{}}};
const inApp = +(navigator.userAgent.match(/DrawerApp\/(\d+)/) || [])[1] || 0;    // version 2 has a live scanner
let alsoSubs = store.get("subs") === "1";

/* ---- talking to the server ---- */
async function api(method, path, data) {
  const o = {method, headers:{}};
  if (data instanceof Blob) { o.body = data; o.headers["Content-Type"] = data.type || "image/jpeg"; }
  else if (data) { o.body = JSON.stringify(data); o.headers["Content-Type"] = "application/json"; }
  let r, j;
  try { r = await fetch(path, o); } catch { throw new Error("No connection to the server. Nothing was saved."); }
  if (r.status === 401) { location.href = "/login"; throw new Error("Signed out."); }
  try { j = await r.json(); } catch { throw new Error("The server had a problem. Nothing was saved."); }
  if (!r.ok) throw new Error(j.error || "That did not work.");
  return j;
}
async function act(method, path, data, done) {
  try {
    const j = await api(method, path, data);
    if (j.parts) { S = j; draw(); }
    if (done) toast(typeof done === "function" ? done(j) : done);
    return j;
  } catch (e) { toast(e.message); return null; }
}
let tt;
function toast(m) { const t = $("#toast"); t.textContent = m; t.className = "on"; clearTimeout(tt); tt = setTimeout(() => t.className = "", 4200); }

/* ---- drawings of the parts ---- */
const M = 'stroke="var(--metal)" stroke-width="2" fill="none"', K = 'fill="#2a2f35" stroke="var(--metal)"';
const LEDART = c => `<path d="M27 28v12M37 28v10" ${M}/><path d="M22 28V15a10 10 0 0 1 20 0v13z" fill="${c}"/><path d="M19 28h26" stroke="${c}" stroke-width="4"/>`;
const KINDART = {
  fuse:`<path d="M0 20h64" ${M}/><rect x="13" y="12" width="38" height="16" rx="2" fill="#dfe8ee" stroke="#8f9ba7"/><path d="M21 20q5.500-6 11 0t11 0" stroke="#6a7682" stroke-width="1.600" fill="none"/><path d="M13 12h8v16h-8zM43 12h8v16h-8z" fill="#b8902f"/>`,
  switch:`<path d="M6 28h14M44 28h14" ${M}/><path d="M20 28L42 14" stroke="var(--ink)" stroke-width="3" stroke-linecap="round"/><circle cx="20" cy="28" r="3.500" fill="var(--ink)"/><circle cx="44" cy="28" r="3.500" fill="var(--ink)"/>`,
  relay:`<path d="M16 32v8M28 32v8M40 32v8M48 32v8" ${M}/><rect x="9" y="6" width="46" height="27" rx="2" fill="#2f6db3"/><path d="M16 14h20M16 20h13" stroke="#fff" stroke-width="2"/>`,
  connector:`<rect x="10" y="12" width="44" height="14" rx="1.500" ${K}/><path d="M17 26v12M27 26v12M37 26v12M47 26v12M17 4v8M27 4v8M37 4v8M47 4v8" stroke="#c9a53a" stroke-width="2.600"/>`,
  sound:`<path d="M20 15h8l11-9v28l-11-9h-8z" fill="#5c6a78"/><path d="M44 13q5 7 0 14M50 9q8 11 0 22" ${M}/>`,
  sensor:`<path d="M26 28v12M32 28v12M38 28v12" ${M}/><rect x="20" y="4" width="24" height="25" rx="2" fill="#e9edf1" stroke="#8f9ba7"/><path d="M25 10h14M25 15h14M25 20h14" stroke="#6a7682" stroke-width="2.200"/>`,
  display:`<rect x="7" y="5" width="50" height="30" rx="2" fill="#1f5c3d"/><rect x="12" y="10" width="40" height="20" fill="#bcd85f"/><path d="M17 17h20M17 23h28" stroke="#33451a" stroke-width="2.400"/>`,
  power:`<rect x="8" y="10" width="44" height="21" rx="3" fill="#2a2f35" stroke="var(--metal)"/><rect x="38" y="10" width="14" height="21" fill="#c98a2b"/><rect x="52" y="16" width="4" height="9" fill="var(--metal)"/><path d="M42 20.500h7M45.500 17v7" stroke="#2a1503" stroke-width="1.800"/>`,
  radio:`<rect x="6" y="15" width="40" height="18" rx="2.500" ${K}/><rect x="46" y="20" width="8" height="8" fill="#c9a53a"/><path d="M54 24h6V3" ${M}/><circle cx="14" cy="24" r="2.500" fill="#5fc27a"/><path d="M21 24h3l2-5 3 10 3-8 2 3h5" stroke="#8fb8cf" stroke-width="1.800" fill="none"/>`,
  hardware:`<path d="M22 7h20l10 13.500L42 34H22L12 20.500z" fill="#aeb8c2" stroke="#8f9ba7"/><circle cx="32" cy="20.500" r="7.500" fill="var(--sheet)" stroke="#8f9ba7"/>`,
};
const PLUGART = `<path d="M4 20h9" ${M}/><rect x="13" y="11" width="12" height="18" rx="1.500" fill="#c9a53a" stroke="#8a6d1c"/><path d="M25 8h17v24H25z" fill="#d9b94e" stroke="#8a6d1c"/><path d="M29 8v24M33 8v24M37 8v24" stroke="#8a6d1c" stroke-width="1.400"/><path d="M42 20h12" stroke="#c9a53a" stroke-width="3"/>`;
const TYPEART = {
  sma:PLUGART, bnc:PLUGART, n_connector:PLUGART, f_connector:PLUGART, uhf_connector:PLUGART, mcx:PLUGART, tv_connector:PLUGART, rf_connector:PLUGART,
  rf_adapter:`<path d="M6 11h18v18H6zM40 11h18v18H40z" fill="#d9b94e" stroke="#8a6d1c"/><path d="M24 15h16v10H24z" fill="#b9bec3" stroke="#8f9ba7"/><path d="M11 11v18M16 11v18M48 11v18M53 11v18" stroke="#8a6d1c" stroke-width="1.400"/>`,
  coax:`<path d="M13 12C34 4 28 36 51 28" stroke="var(--ink)" stroke-width="4" fill="none"/><path d="M3 8h11v8H3zM50 24h11v8H50z" fill="#d9b94e" stroke="#8a6d1c"/>`,
  antenna:`<path d="M32 38V9" ${M}/><circle cx="32" cy="7" r="3" fill="var(--ink)"/><path d="M24 38h16" stroke="var(--ink)" stroke-width="3"/><path d="M24 2q-5 5 0 11M18 0q-8 8 0 16M40 2q5 5 0 11M46 0q8 8 0 16" stroke="#3b78d8" stroke-width="1.800" fill="none"/>`,
  push_button:`<path d="M14 30v9M50 30v9" ${M}/><rect x="12" y="9" width="40" height="23" rx="2" ${K}/><circle cx="32" cy="20.500" r="7.500" fill="#c9d2db"/>`,
  led:LEDART("#d9463c"), ir_led:LEDART("#6b5a86"), photodiode:LEDART("#5c6a78"), rgb_led:LEDART("#d9463c") + `<path d="M28.700 28V6h6.600v22z" fill="#3aa65a"/><path d="M35.300 28V6.500Q42 8 42 15v13z" fill="#3b78d8"/>`,
  tantalum_cap:`<path d="M28 28v12M36 28v12" ${M}/><path d="M32 3q13 10 11 19-2 8-11 8t-11-8Q19 13 32 3z" fill="#d9a21f"/><path d="M36 15v7M32.500 18.500h7" stroke="#4a3200" stroke-width="1.800"/>`,
  film_cap:`<path d="M20 30v10M44 30v10" ${M}/><rect x="13" y="7" width="38" height="24" rx="2" fill="#a8342c"/>`,
  tuning_cap:`<path d="M32 2v36M18 20h28" ${M}/><path d="M20 10h24a12 12 0 0 1-24 0z" fill="#b4bec8" stroke="#8f9ba7"/><path d="M20 30h24a12 12 0 0 0-24 0z" fill="#8f9ba7"/>`,
  ferrite_rod:`<rect x="3" y="15" width="58" height="11" rx="5" fill="#3a3f45" stroke="var(--metal)"/><path d="M19 13v15M23 13v15M27 13v15M31 13v15M35 13v15" stroke="#c77a35" stroke-width="2.600"/>`,
  transformer:`<path d="M32 4v33" ${M}/><path d="M24 5q-11 4 0 8-11 4 0 8-11 4 0 8-11 4 0 8M40 5q11 4 0 8 11 4 0 8 11 4 0 8 11 4 0 8" stroke="#b3662a" stroke-width="2.600" fill="none"/>`,
};
const BAND = ["#1b1b1b","#6b3f1d","#c0392b","#e07b1a","#e8c51d","#2e8b45","#2a5db0","#7b3fa0","#8a8f94","#f5f5f5"];
function glyph(p) {
  const legs = d => `<path d="${d}" stroke="var(--metal)" stroke-width="2" fill="none"/>`;
  const txt = (x, y, s, fill, size = 9) => `<text x="${x}" y="${y}" font-size="${size}" font-family="BarlowSC,sans-serif" font-weight="600" text-anchor="middle" fill="${fill}">${esc(s)}</text>`;
  const s = p.specs || {}, v = p.value;
  let g = TYPEART[p.type] || KINDART[p.kind] || "";
  if (g) { /* drawn by type */ }
  else if (p.kind === "resistor") {
    let bands = [];
    if (v >= 1) {
      let e = Math.floor(Math.log10(v) + 1e-9), d = Math.round(v / 10 ** (e - 2));
      if (d >= 1000) { d /= 10; e++; }
      const digits = String(d).padStart(3, "0").split("").map(Number);
      const two = digits[2] === 0, m = two ? e - 1 : e - 2;
      const mult = m >= 0 ? BAND[m] : m === -1 ? "#b8902f" : "#b9bec3";
      bands = [...(two ? digits.slice(0, 2) : digits).map(i => BAND[i]), mult, two ? "#b8902f" : BAND[1]];
    } else if (v === 0) bands = [BAND[0]];
    const xs = bands.length === 5 ? [16,23,30,37,46] : bands.length === 4 ? [17,25,33,46] : [32];
    g = legs("M0 20h64") + `<rect x="11" y="10" width="42" height="20" rx="8" fill="${bands.length === 5 ? "#8fb8cf" : "#e6cfa3"}"/>` +
      bands.map((c, i) => `<rect x="${xs[i] - 2}" y="10" width="4.4" height="20" fill="${c}"/>`).join("");
  } else if (p.kind === "capacitor") {
    if (s.polar || (s.polar === undefined && v >= 1e-6)) {
      g = legs("M27 30v10M37 30v10") + `<rect x="20" y="2" width="24" height="30" rx="3" fill="#2b4a78"/><rect x="37" y="2" width="7" height="30" fill="#c8d2de"/><path d="M39 17h3" stroke="#2b4a78" stroke-width="2"/>`;
    } else {
      const pf = v * 1e12; let code = "";
      if (v) { if (pf < 10) code = String(+pf.toPrecision(2)); else { const e = Math.floor(Math.log10(pf) + 1e-9) - 1; code = String(Math.round(pf / 10 ** e)) + e; } }
      g = legs("M26 28l-3 12M38 28l3 12") + `<ellipse cx="32" cy="17" rx="17" ry="14.5" fill="#cf7a33"/>` + txt(32, 21, code, "#2a1503", 12);
    }
  } else if (p.kind === "transistor") {
    const pins = p.pins || "";
    g = legs("M24 24v8M32 24v8M40 24v8") + `<path d="M17 26V13q0-10 15-10t15 10v13z" fill="#2a2f35" stroke="var(--metal)"/>` +
      txt(32, 18, String(p.name || "").slice(0, 7), "#e8ecef", 7.6) +
      [...pins].map((c, i) => txt(24 + i * 8, 40, c, "var(--ink)", 9)).join("");
  } else if (p.kind === "diode") {
    const glass = !/^(1N[45]0|1N58|SR|UF)/.test(p.name || "");
    g = legs("M0 20h64") + `<rect x="17" y="12" width="30" height="16" rx="${glass ? 7 : 2}" fill="${glass ? "#d98b4a" : "#2a2f35"}" stroke="var(--metal)" stroke-width=".8"/><rect x="39" y="12" width="4" height="16" fill="${glass ? "#1b1b1b" : "#dfe4e8"}"/>`;
  } else if (p.kind === "ic") {
    g = legs("M15 4v32M23 4v32M31 4v32M39 4v32M47 4v32") + `<rect x="8" y="9" width="48" height="22" rx="1.5" fill="#2a2f35" stroke="var(--metal)"/><path d="M8 16a4 4 0 0 1 0 8" fill="var(--sheet)"/>` + txt(33, 23.5, String(p.name || "").slice(0, 9), "#e8ecef", 8.6);
  } else if (p.kind === "inductor") {
    g = `<path d="M2 24h8c0-14 10-14 10 0 0-14 12-14 12 0 0-14 12-14 12 0 0-14 10-14 10 0h8" stroke="#b3662a" stroke-width="3.2" fill="none"/>`;
  } else if (p.kind === "crystal") {
    g = legs("M25 28v11M39 28v11") + `<rect x="12" y="6" width="40" height="23" rx="10" fill="#b4bec8"/><rect x="10" y="26" width="44" height="4" fill="#8f9ba7"/>`;
  } else if (p.kind === "pot") {
    g = legs("M22 28v11M32 28v11M42 28v11") + `<rect x="17" y="4" width="30" height="26" rx="2" fill="#2f6db3"/><circle cx="32" cy="17" r="8.5" fill="#e9edf1"/><path d="M27 17h10M32 12v10" stroke="#2a2f35" stroke-width="2.4"/>`;
  } else if (p.kind === "module") {
    g = `<rect x="6" y="6" width="52" height="28" rx="2" fill="#1f5c3d"/><rect x="25" y="12" width="16" height="16" fill="#2a2f35"/><path d="M11 10h42M11 30h42" stroke="#e8c51d" stroke-width="2.6" stroke-dasharray="2.6 3.4"/>`;
  } else {
    g = `<path d="M10 14l22-8 22 8v14l-22 8-22-8z" fill="none" stroke="var(--metal)" stroke-width="2"/><path d="M10 14l22 8 22-8M32 22v14" fill="none" stroke="var(--metal)" stroke-width="2"/>`;
  }
  return `<svg class="g" viewBox="0 0 64 42" aria-hidden="true">${g}</svg>`;
}

/* ---- parts ---- */
const boardName = id => S.boards.find(b => b.id === id)?.name || "";
const placeTag = p => p.board_id ? `<span class="tag">on ${esc(boardName(p.board_id))}</span>` : p.location ? `<span class="tag">${esc(p.location)}</span>` : "";
const placeName = id => S.places.find(x => x.id === id)?.name || "";
function extra(p) {
  if (p.kind === "other" || p.name.toLowerCase() === p.desc.toLowerCase()) return "";
  if (["ic", "module"].includes(p.kind)) return p.desc;
  const words = p.desc.split(" ").filter(w => !/\d/.test(w) && !/^(ohms?|Ω|k?Ω|[kM]?Hz|[pnuµm]?[FHVAW]|%|resistor|capacitor|crystal|coil|inductor|ceramic|electrolytic|transistor|diode|npn|pnp|hfe|zener|schottky|led|[mu]A)$/i.test(w) && !T[p.type]?.find.includes(bare(w)));
  return words.length ? p.desc : "";
}
function partRow(p, onBoard) {
  return `<li${p.qty === 0 ? ' class="zero"' : ""}><span class="pick" data-do="part" data-id="${p.id}">${glyph(p)}</span><button class="open" data-do="part" data-id="${p.id}">
    <span class="name">${esc(p.name)}</span>${[p.about, extra(p)].filter(Boolean).map(t => `<span class="meta">${esc(t)}</span>`).join("")}${onBoard ? "" : placeTag(p)}</button>
    <span class="step"><button data-do="less" data-id="${p.id}" aria-label="One less ${esc(p.name)}">−</button><input class="qty" data-id="${p.id}" value="${p.qty ?? ""}" placeholder="?" inputmode="numeric" enterkeyhint="next" maxlength="6" autocomplete="off" aria-label="Count of ${esc(p.name)}"><button data-do="more" data-id="${p.id}" aria-label="One more ${esc(p.name)}">+</button></span></li>`;
}
/* Counts are saved one after another and shown in place, so typing down the
   list never loses the cursor or closes the phone's keyboard. */
let queue = Promise.resolve();
function setCount(id, change) {
  queue = queue.then(async () => {
    try { S = await api("PATCH", `/api/parts/${id}`, change); showCounts(); }
    catch (e) { toast(e.message); showCounts(true); }
  });
}
function showCounts(undo) {
  document.querySelectorAll(".qty").forEach(el => {
    const p = S.parts.find(x => x.id === +el.dataset.id), typing = el === document.activeElement && el.value !== el.defaultValue;
    if (!p) return;
    el.defaultValue = p.qty ?? "";
    if (!typing || undo) el.value = el.defaultValue;
    el.closest("li").classList.toggle("zero", p.qty === 0);
  });
}
function saveTyped(el) { if (el.value !== el.defaultValue) setCount(+el.dataset.id, {qty:el.value}); }
function stepCount(b, by) {
  const el = b.parentNode.querySelector(".qty");
  if (el.value === el.defaultValue) return setCount(+el.dataset.id, {step:by});
  el.value = Math.max(0, Number(el.value) + by);           // typed but not saved yet
  saveTyped(el); el.defaultValue = el.value;
}
document.addEventListener("focusin", e => { if (e.target.matches(".qty")) e.target.select(); });
document.addEventListener("focusout", e => { if (e.target.matches(".qty") && e.target.isConnected) saveTyped(e.target); });
document.addEventListener("input", e => { if (e.target.matches(".qty")) e.target.value = e.target.value.replace(/\D/g, ""); });
document.addEventListener("mousedown", e => { if (e.target.closest(".step button")) e.preventDefault(); });
document.addEventListener("keydown", e => {
  if (!e.target.matches(".qty")) return;
  if (e.key === "Enter") { e.preventDefault(); const all = [...document.querySelectorAll(".qty")], next = all[all.indexOf(e.target) + 1]; next ? next.focus() : e.target.blur(); }
  if (e.key === "Escape") { e.target.value = e.target.defaultValue; e.target.blur(); }
});
const bare = t => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
function found() {
  const words = bare($("#q").value.replace(/[µμ]/g, "u")).replace(/@/g, " ").split(/\s+/).filter(w => w && !/^x\d+$/.test(w));
  return S.parts.filter(p => {
    if (!words.length) return true;
    if (hint && hint.value !== null && hint.kind === p.kind && p.value !== null && Math.abs(p.value / hint.value - 1) < .001) return true;
    const hay = bare([p.name, p.desc, p.about, p.location, p.notes, T[p.type]?.find, boardName(p.board_id)].join(" ").replace(/[µμ]/g, "u"));
    const tight = hay.replace(/\s/g, "");
    return words.every(w => hay.includes(w) || tight.includes(w));
  });
}
function viewParts() {
  const list = found(), kinds = Object.keys(KIND).filter(k => S.parts.some(p => p.kind === k));
  if (kindFilter && !kinds.includes(kindFilter)) kindFilter = "";
  if (!S.parts.length) return `<div class="empty"><h2>The drawer is empty</h2><p>Type a part in the box above and press Enter. Put what you know: value, rating, count and place.</p>
    <p><code>4k7 x20</code> <code>BC547C hFE 507 x3</code> <code>100nF 50V @drawer 3</code></p><div class="bar"><button class="btn" data-do="bulk">Add a whole list</button><button class="btn" data-do="order">Add from a shop order</button></div></div>`;
  if (typeFilter && !S.parts.some(p => p.type === typeFilter)) typeFilter = "";
  let h = `<div class="chips" role="group" aria-label="Show">${typeFilter ? `<button data-do="untype" aria-pressed="true" aria-label="Stop showing only ${esc(T[typeFilter].name)}">${esc(T[typeFilter].name)} ×</button>` : ""}<button class="find" data-do="findtype">Find a type</button><button data-do="kind" data-k="" aria-pressed="${!kindFilter && !typeFilter}">All ${S.parts.length}</button>${kinds.map(k => `<button data-do="kind" data-k="${k}" aria-pressed="${kindFilter === k}">${KIND[k]}</button>`).join("")}</div>`;
  const shown = list.filter(p => (!kindFilter || p.kind === kindFilter) && (!typeFilter || p.type === typeFilter));
  if (!shown.length) h += `<div class="empty"><h2>Nothing like that in the drawer</h2><p>${$("#q").value.trim() ? "Use “Add to drawer” above if you have one." : "Pick another group."}</p></div>`;
  for (const k of kinds) {
    const g = shown.filter(p => p.kind === k);
    if (g.length) h += `<div class="head"><h2>${KIND[k]}</h2><span class="count">${plural(g.length, "type")}</span></div><ul class="sheet">${g.map(p => partRow(p)).join("")}</ul>`;
  }
  return h + `<div class="foot"><button data-do="bulk">Add a whole list</button><button data-do="order">Add from a shop order</button><a href="/api/parts.csv">Download as CSV</a><a href="/api/backup.db">Download a backup</a>${inApp ? `${inApp < 2 ? `<a href="/drawer.apk">Update the app for live scanning</a>` : ""}<a href="drawer://setup">Change server</a>` : `<a href="/drawer.apk">Android app</a>`}${S.locked ? `<button data-do="out">Sign out</button>` : ""}</div>`;
}
let pt, pseq = 0;
function preview() {
  const box = $("#preview"), text = $("#q").value.trim();
  clearTimeout(pt); const n = ++pseq;
  if (!text) { hint = null; addType = ""; box.innerHTML = ""; return; }
  pt = setTimeout(async () => {
    try {
      const p = await api("POST", "/api/parse", {text, type:addType});
      if (n !== pseq) return;
      hint = p;
      const more = [p.about, p.qty !== null ? plural(p.qty, "piece") : "", p.location].filter(Boolean).join(", ");
      box.innerHTML = `<div class="adder">${glyph(p)}<div><span class="name">${esc(p.name || "No name yet")}</span>${more ? `<span class="meta">${esc(more)}</span>` : ""}<button class="btn small type" data-do="addtype">Type: ${esc(typeName(p))}</button></div><button class="main" data-do="add">Add to drawer</button></div>`;
      if (tab() === "parts") draw();
    } catch { /* the list still filters without the preview */ }
  }, 140);
}
async function addTyped() {
  const text = $("#q").value.trim();
  if (!text) return;
  const j = await act("POST", "/api/parts", {text, type:addType}, j => j.merged ? "Added to the ones you had" : "Added to drawer");
  if (j) { $("#q").value = ""; addType = ""; preview(); draw(); }
}

/* ---- places ---- */
function viewPlaces(id) {
  const b = S.places.find(x => x.id === id);
  if (b) {
    const ps = S.parts.filter(p => p.place_id === b.id && !p.board_id);
    return `<a class="back" href="#places">All places</a><h1>${esc(b.name)}</h1>${b.notes ? `<p class="meta">${esc(b.notes)}</p>` : ""}
      <div class="bar"><button class="main" data-do="putscan" data-id="${b.id}">Scan a part into it</button><button class="btn" data-do="putpart" data-id="${b.id}">+ Add</button><button class="btn" data-do="placenew" data-id="${b.id}">Type new parts</button><button class="btn" data-do="qrplace" data-id="${b.id}">QR code</button><button class="btn" data-do="placeedit" data-id="${b.id}">Edit</button></div>
      ${ps.length ? `<ul class="sheet">${ps.map(p => partRow(p, true)).join("")}</ul>` : `<div class="empty"><h2>Nothing in here yet</h2><p>Tap “+ Add” to pick from the parts you have, scan a part’s label into it, or type new ones.</p></div>`}`;
  }
  const lost = S.parts.filter(p => !p.place_id && !p.board_id).length;
  return `<div class="head"><h1>Places</h1><button class="main" data-do="newplace">Add a place</button></div>${S.places.length ? `<ul class="sheet">${S.places.map(b => {
    const n = S.parts.filter(p => p.place_id === b.id && !p.board_id);
    return `<li><a class="open" href="#places/${b.id}"><span class="name">${esc(b.name)}</span><span class="meta">${n.length ? esc(n.slice(0, 5).map(p => p.name).join(", ")) + (n.length > 5 ? ` and ${n.length - 5} more` : "") : "Empty"}</span></a></li>`;
  }).join("")}</ul>` : `<div class="empty"><h2>No places yet</h2><p>Add your boxes and drawers, then print a label for each. Scan a label in this app to see what is inside or to put something away.</p></div>`}
    ${lost ? `<p class="meta">${plural(lost, "part")} without a place.</p>` : ""}
    ${S.places.length ? `<div class="bar"><button class="btn" data-do="labels">Make labels for places</button></div>` : ""}`;
}

/* ---- scanning labels ---- */
let scanFor = null;                                        // null opens what is scanned, otherwise {place} or {field}
function startScan(job) {
  scanFor = job;
  if (inApp >= 2) { location.href = "drawer://scan"; return; }
  if (isSecureContext && navigator.mediaDevices?.getUserMedia) return liveScan();
  $("#qrcam").click();
}
function readCode(im, w, h) {
  for (const side of [900, 1600, 500]) {
    const k = Math.min(1, side / Math.max(w, h)), c = document.createElement("canvas");
    c.width = Math.round(w * k); c.height = Math.round(h * k);
    const g = c.getContext("2d", {willReadFrequently:true}); g.drawImage(im, 0, 0, c.width, c.height);
    const hit = jsQR(g.getImageData(0, 0, c.width, c.height).data, c.width, c.height);
    if (hit?.data) return hit.data;
    if (k === 1) break;
  }
  return "";
}
async function liveScan() {
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:"environment"}}); } catch { return $("#qrcam").click(); }
  pickBox.innerHTML = `<h2>Scan a label</h2><video id="live" playsinline muted></video><div class="bar"><button class="btn" data-do="unpick">Cancel</button></div>`;
  pickBox.showModal();
  const v = $("#live"); v.srcObject = stream; v.play();
  const stop = () => stream.getTracks().forEach(t => t.stop());
  pickBox.addEventListener("close", stop, {once:true});
  const look = () => {
    if (!pickBox.open) return;
    const text = v.videoWidth ? readCode(v, v.videoWidth, v.videoHeight) : "";
    if (text) { pickBox.close(); onScan(text); } else setTimeout(look, 180);
  };
  look();
}
/* Called with the text of a code, also by the Android app. */
async function onScan(text) {
  const job = scanFor; scanFor = null;
  const m = String(text || "").match(/^DRAWER:(BOX|PART):(\d+):([^]*)$/);
  if (!m) {
    const pm = String(text).match(/[{,]pm:([^,}]+)/), qty = String(text).match(/[{,]qty:(\d+)/);   // shop bags such as LCSC
    if (pm) { if (dlg.open) dlg.close(); location.hash = "parts"; $("#q").value = pm[1] + (qty ? ` x${qty[1]}` : ""); preview(); draw(); return toast("Read from the shop’s bag. Check it, then add it"); }
    return toast(text ? "That is not a Drawer label" : "No label found in that photo. Get closer and try again");
  }
  const list = m[1] === "BOX" ? S.places : S.parts, same = x => x.name.toLowerCase().startsWith(m[3].toLowerCase());
  const hit = list.find(x => x.id === +m[2] && same(x)) || list.find(same) || list.find(x => x.id === +m[2]);
  if (!hit) return toast(`${m[3]} is not in Drawer any more`);
  if (job?.field) {
    if (m[1] !== "BOX") return toast("Scan the label of a place, not of a part");
    const f = dlg.querySelector("[name=location]"); if (f) f.value = hit.name;
    return toast(`Place set to ${hit.name}. Save to keep it`);
  }
  if (job?.place && m[1] === "PART") return act("PATCH", `/api/parts/${hit.id}`, {location:placeName(job.place)}, `${hit.name} is now in ${placeName(job.place)}`);
  if (dlg.open) dlg.close();
  if (m[1] === "BOX") { location.hash = `places/${hit.id}`; draw(); scrollTo(0, 0); }
  else partDialog(hit);
}

/* ---- boards ---- */
function viewBoards(id) {
  const b = S.boards.find(x => x.id === id);
  if (b) {
    const ps = S.parts.filter(p => p.board_id === b.id);
    return `<a class="back" href="#boards">All boards</a><div class="head"><h1>${esc(b.name)}</h1></div>${b.notes ? `<p class="meta">${esc(b.notes)}</p>` : ""}
      ${b.photo ? `<img class="pic" src="/photos/${esc(b.photo)}" alt="Photo of ${esc(b.name)}">` : ""}
      <div class="bar"><button class="main" data-do="boardparts" data-id="${b.id}">Add parts from it</button><label class="btn">${b.photo ? "Change photo" : "Add photo"}<input type="file" accept="image/*" data-photo="boards/${b.id}"></label><button class="btn" data-do="boardedit" data-id="${b.id}">Edit</button></div>
      ${ps.length ? `<ul class="sheet">${ps.map(p => partRow(p, true)).join("")}</ul>` : `<div class="empty"><h2>No parts noted yet</h2><p>List the chips, coils, transistors and connectors worth saving. They count as stock, marked as still soldered in.</p></div>`}`;
  }
  return `<div class="head"><h1>Salvaged boards</h1><button class="main" data-do="newboard">Add a board</button></div>` + (S.boards.length ? `<ul class="sheet">${S.boards.map(b => {
    const n = S.parts.filter(p => p.board_id === b.id);
    return `<li>${b.photo ? `<img class="thumb" src="/photos/${esc(b.photo)}" alt="">` : glyph({kind:"module"})}<a class="open" href="#boards/${b.id}"><span class="name">${esc(b.name)}</span><span class="meta">${n.length ? esc(n.slice(0, 5).map(p => p.name).join(", ")) + (n.length > 5 ? ` and ${n.length - 5} more` : "") : "No parts noted yet"}</span></a></li>`;
  }).join("")}</ul>` : `<div class="empty"><h2>No boards yet</h2><p>Add a dead radio or TV board once with the parts worth saving. After that they turn up in search and in project checks, before you throw the board away.</p></div>`);
}

/* ---- projects ---- */
const good = l => ["have", "sub", "skip"].includes(l.status);
function tally(pr) {
  const t = {all:0, have:0, sub:0, miss:0, unset:0};
  for (const l of pr.lines) {
    if (l.status === "skip") continue;
    t.all += l.qty;
    if (l.status === "unset") t.unset += l.qty;
    else if (l.status === "have") t.have += l.qty;
    else { const s = l.uses.reduce((a, u) => a + (u.exact ? 0 : u.n), 0), h = l.uses.reduce((a, u) => a + (u.exact ? u.n : 0), 0); t.sub += s; t.have += h; t.miss += l.need; }
  }
  return t;
}
function coverBar(t) {
  const a = t.all || 1, w = 100 / a;
  return `<svg class="cover" viewBox="0 0 100 4" preserveAspectRatio="none" aria-hidden="true"><rect class="fill-miss" width="100" height="4"/><rect class="fill-have" width="${t.have * w}" height="4"/><rect class="fill-sub" x="${t.have * w}" width="${t.sub * w}" height="4"/></svg>`;
}
function sentence(t) {
  if (t.miss + t.unset === 0) return t.sub ? `You can build this. ${plural(t.sub, "part")} of ${t.all} would be a substitute.` : "You can build this with exact parts.";
  const bits = [`${t.have} of ${t.all} in the drawer`];
  if (t.sub) bits.push(`${t.sub} with a substitute`);
  if (t.miss) bits.push(`${t.miss} missing`);
  if (t.unset) bits.push(`${t.unset} without a value`);
  return bits.join(", ") + ".";
}
function useText(l, u) {
  const ps = u.parts.map(i => S.parts.find(p => p.id === i)).filter(Boolean);
  if (!ps.length) return "";
  const names = ps.length === 2 && ps[0].id === ps[1].id ? `two ${ps[0].name}` : ps.map(p => p.name).join(" and ");
  const places = [...new Map(ps.map(p => [p.id, placeTag(p)])).values()].join(" ");
  const cnt = l.qty > 1 && (l.uses.length > 1 || l.need || ps.length > 1) ? u.n === l.qty ? "For each one: " : `For ${u.n} of ${l.qty}: ` : "";
  const notes = u.notes.length ? (u.how ? ", " : ": ") + esc(u.notes.join("; ")) : "";
  if (u.exact) return `<p class="meta">${cnt}${notes ? esc(names) + notes + ". " : cnt ? esc(names) + " " : ""}${places}</p>`;
  return `<p>${cnt}Use ${esc(names)}${u.how ? ` in ${u.how}` : ""}${notes}. ${places}</p>`;
}
const GROUPS = [["missing","Missing"],["short","Not enough"],["unset","No value in the schematic"],["sub","Covered by a substitute"],["have","In the drawer"],["skip","Skipped"],["built","Parts used"]];
function bomLine(l) {
  const place = {missing:"You have nothing that fits.", short:`${plural(l.need, "piece")} still missing.`, unset:"Give it a value in KiCad and update the project, or mark it below."}[l.status];
  const btn = (o, t) => `<button class="btn small" data-do="line" data-id="${l.id}" data-o="${o}">${t}</button>`;
  return `<li>${glyph({kind:l.kind, type:l.type, name:l.label, value:l.v, specs:{polar:l.polar}})}<div class="body"><span class="name">${l.qty > 1 ? l.qty + " × " : ""}${esc(l.label)}</span><span class="meta">${esc(l.refs.join(", "))}${l.footprint ? ", " + esc(l.footprint) : ""}</span>
    ${l.uses.map(u => useText(l, u)).join("")}${place ? `<p class="${l.status}">${place}</p>` : ""}${l.override === "have" ? `<p class="meta">You marked this as in the drawer.</p>` : ""}
    ${l.status === "built" ? "" : l.override ? `<div class="bar">${btn("", "Check it again")}</div>` : l.status !== "have" ? `<div class="bar">${btn("have", "I have it")}${btn("skip", "Skip it")}</div>` : ""}</div></li>`;
}
function viewProjects(id) {
  const pr = S.projects.find(x => x.id === id);
  const up = (t, a, c) => `<label class="${c}">${t}<input type="file" multiple accept=".kicad_sch,.csv,.txt,.tsv" ${a}></label>`;
  if (pr) {
    const t = tally(pr);
    return `<a class="back" href="#projects">All projects</a><h1>${esc(pr.name)}</h1>${pr.built ? `<p class="meta">Built on ${esc(pr.built.slice(0, 10))}. Its parts were taken out of the drawer.</p>` : coverBar(t) + `<p>${sentence(t)}</p>`}
      <div class="bar">${pr.built ? `<button class="btn" data-do="unbuilt" data-id="${pr.id}">Undo and put parts back</button>` : `<button class="main" data-do="built" data-id="${pr.id}">Mark as built</button>${up("Update from KiCad", `data-update="${pr.id}"`, "btn")}`}<button class="btn" data-do="projedit" data-id="${pr.id}">Edit</button></div>
      ${GROUPS.map(([k, name]) => { const ls = pr.lines.filter(l => l.status === k); return ls.length ? `<h2 class="${k}">${name}</h2><ul class="sheet bom">${ls.map(bomLine).join("")}</ul>` : ""; }).join("")}`;
  }
  return `<div class="head"><h1>Projects</h1>${up("Add from KiCad", "data-new", "btn main")}</div>` + (S.projects.length ? `<ul class="sheet">${S.projects.map(p => { const t = tally(p);
    return `<li><a class="open" href="#projects/${p.id}"><span class="name">${esc(p.name)}</span>${p.built ? `<span class="meta">Built on ${esc(p.built.slice(0, 10))}</span>` : coverBar(t) + `<span class="meta">${sentence(t)}</span>`}</a></li>`; }).join("")}</ul>` :
    `<div class="empty"><h2>No projects yet</h2><p>Choose the <code>.kicad_sch</code> file of a project. If it has several sheets, choose all of them together. A BOM saved as <code>.csv</code> works too.</p><p>You will see what is in the drawer, what can stand in for a missing part, and what to buy.</p></div>`);
}

/* ---- shopping ---- */
const toBuy = () => S.shopping.map((s, i) => ({...s, i, n: s.need + (alsoSubs ? s.subs : 0)})).filter(s => s.n);
function viewShopping() {
  const list = toBuy(), hidden = S.shopping.filter(s => s.subs).length;
  return `<div class="head"><h1>Shopping list</h1>${list.length ? `<button class="btn" data-do="copy">Copy the list</button>` : ""}</div>
    ${hidden ? `<label class="check"><input type="checkbox" id="subs" ${alsoSubs ? "checked" : ""}>Also buy parts I only have a substitute for</label>` : ""}
    ${list.length ? `<ul class="sheet">${list.map(s => `<li>${glyph({kind:s.kind, type:s.type, name:s.label, value:s.v, specs:{polar:s.polar}})}<div class="body"><span class="name">${s.n} × ${esc(s.label)}</span><span class="meta">${esc([s.footprint, "for " + s.projects.join(", ")].filter(Boolean).join(", "))}</span></div><button class="btn small" data-do="bought" data-i="${s.i}">Bought</button></li>`).join("")}</ul>` :
    `<div class="empty"><h2>Nothing to buy</h2><p>${S.projects.some(p => !p.built) ? "Every open project is covered by what you have." : "Add a project and the parts it lacks are collected here."}</p></div>`}`;
}

/* ---- dialogs ---- */
const dlg = $("#dlg");
function ask(html, onSave) {
  dlg.innerHTML = `<form>${html}</form>`; if (!dlg.open) dlg.showModal();
  dlg.querySelector("form").onsubmit = async e => { e.preventDefault(); if (await onSave(Object.fromEntries(new FormData(e.target)))) dlg.close(); };
}
const buttons = (save, del) => `<div class="bar"><button class="main">${save}</button><button type="button" class="btn" data-do="close">Cancel</button>${del ? `<button type="button" class="btn danger" data-do="${del}">Delete</button>` : ""}</div>`;
const area = (name, label, val, rows, h) => `<label class="f">${label}<textarea name="${name}" rows="${rows}">${esc(val)}</textarea>${h ? `<p class="hint">${h}</p>` : ""}</label>`;
const LISTHINT = "One part per line. Add <code>x5</code> for the count and <code>@drawer 2</code> for the place. If a bag is marked with another value, put that in brackets: <code>680k (670k)</code>. Without a count it is saved as not counted. A line like <code>[Old TV board]</code> puts the parts below it on that salvaged board.";
let cur = null;
function partDialog(p) {
  cur = p;
  ask(`<h2 tabindex="-1" autofocus>${esc(p.name)}</h2><p class="meta">${esc([typeName(p), p.about].filter((x, i, l) => x && !(i === 0 && l[1].includes(x))).join(", "))}</p>
    ${p.pins ? `<p class="hint">Legs, flat side facing you: ${esc([...p.pins].join(" "))}. Check with a tester before soldering.</p>` : ""}
    ${p.photo ? `<img class="pic" src="/photos/${esc(p.photo)}" alt="Photo of ${esc(p.name)}">` : ""}
    <label class="f">Part<input name="desc" value="${esc(p.desc)}" required><p class="hint">Write ratings and measurements here, for example <code>hFE 338</code> or <code>NPN 50V 100mA</code>.</p></label>
    <div class="f">Type<button type="button" class="btn pickbtn" data-do="edittype" id="ptype">${esc(typeName(p))}</button><input type="hidden" name="type" value="${esc(p.specs.type || "")}"></div>
    <label class="f">Count<input name="qty" type="number" min="0" inputmode="numeric" value="${p.qty ?? ""}" placeholder="?"></label>
    ${p.board_id ? `<p class="hint">Still on ${esc(boardName(p.board_id))}.</p>` : placeField(p.location)}
    ${sheetBlock(p)}
    ${area("notes", "Notes", p.notes, 2)}
    <div class="bar"><label class="btn small">${p.photo ? "Change photo" : "Add photo"}<input type="file" accept="image/*" data-photo="parts/${p.id}"></label><button type="button" class="btn small" data-do="qr">QR code</button>${p.board_id ? `<button type="button" class="btn small" data-do="loose">Desoldered, move to drawer</button>` : ""}</div>
    ${buttons("Save", "delpart")}`, d => act("PATCH", `/api/parts/${p.id}`, d, "Saved"));
}

/* ---- picking a part, choosing labels, reading an order ---- */
function pickParts(title, list, done) {
  const on = new Set();
  pickBox.innerHTML = `<h2>${title}</h2><input id="tq" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" placeholder="Search your parts" aria-label="Search your parts"><div id="tl"></div><div class="bar"><button class="main" id="pickdone" disabled>Add</button><button class="btn" data-do="unpick">Cancel</button></div>`;
  const show = () => {
    const words = bare($("#tq").value.replace(/[µμ]/g, "u")).split(/\s+/).filter(Boolean);
    const hit = list.filter(p => { const h = bare([p.name, p.desc, p.about, p.location, T[p.type]?.find].join(" ").replace(/[µμ]/g, "u")), t = h.replace(/\s/g, ""); return words.every(w => h.includes(w) || t.includes(w)); });
    $("#tl").innerHTML = hit.map(p => `<label class="typerow"><input type="checkbox" value="${p.id}"${on.has(p.id) ? " checked" : ""}>${glyph(p)}<span>${esc(p.name)}<span class="meta">${esc([p.about, p.location ? `now in ${p.location}` : ""].filter(Boolean).join(", "))}</span></span></label>`).join("") || `<p class="meta">${list.length ? "No part like that." : "There are no other parts to add."}</p>`;
  };
  $("#tl").onchange = e => { const id = +e.target.value; e.target.checked ? on.add(id) : on.delete(id); const b = $("#pickdone"); b.disabled = !on.size; b.textContent = on.size ? `Add ${plural(on.size, "part")}` : "Add"; };
  $("#tq").oninput = show;
  $("#pickdone").onclick = () => { pickBox.close(); done([...on]); };
  show(); pickBox.showModal(); $("#tq").focus();
}

/* A QR code for one part, or for a box that holds several. */
let qrJob = null;
const byId = id => S.parts.find(p => p.id === id);
const plurals = t => / or | with |s$/.test(t) ? t : /(x|ch|sh|ss)$/.test(t) ? t + "es" : /[^aeiou]y$/.test(t) ? t.slice(0, -1) + "ies" : t + "s";
/* A short name for what is inside: "Microswitches", "Speaker + buzzer", "Switches and buttons" or "Fuses and more". */
function boxName(ids, own) {
  const ps = ids.map(byId).filter(Boolean), count = {};
  ps.forEach(p => { const t = typeName(p); count[t] = (count[t] || 0) + 1; });
  const known = t => t !== "Other part", types = Object.keys(count).sort((a, b) => known(b) - known(a) || count[b] - count[a]), kinds = new Set(ps.map(p => p.kind));
  const two = types.length === 2 ? `${types[0]} + ${types[1].replace(/^[A-Z](?=[a-z])/, c => c.toLowerCase())}` : "";
  const base = !types.length ? "Box" : types.length === 1 ? plurals(types[0]) : two && two.length <= 24 ? two : kinds.size === 1 ? KIND[ps[0].kind] : `${plurals(types[0])} and more`;
  let name = base;
  for (let n = 2; S.places.some(b => b.id !== own && b.name.toLowerCase() === name.toLowerCase()); n++) name = `${base} ${n}`;
  return name;
}
function qrStart(p, box) {
  const inside = box ? S.parts.filter(x => x.place_id === box && !x.board_id).map(x => x.id) : [];
  qrJob = {part:p?.id, solo:!!p?.board_id, home:p && !p.board_id && p.place_id, box, ids:[...(p ? [p.id] : []), ...inside.filter(i => i !== p?.id)], name:box ? placeName(box) : ""};
  qrDraw();
}
function qrDraw() {
  const j = qrJob, many = j.box || j.ids.length > 1;
  dlg.innerHTML = `<form><h2 tabindex="-1" autofocus>QR code</h2>
    ${j.home ? `<label class="f">Label for<select id="qrbox"><option value="${j.home}"${j.box ? " selected" : ""}>${esc(placeName(j.home))}, where it is now</option><option value="">${j.ids.length > 1 && !j.box ? "A new box" : "This part, or a new box"}</option></select></label>` : ""}
    <div class="f">${many ? "In this box" : "On this label"}<ul class="sheet inbox">${j.ids.map(byId).filter(Boolean).map(p => `<li>${glyph(p)}<div class="body"><span class="name">${esc(p.name)}</span>${p.location && p.place_id !== j.box ? `<span class="meta">Moves here from ${esc(p.location)}</span>` : ""}</div>${j.ids.length > 1 ? `<button type="button" class="btn small" data-do="qrdrop" data-id="${p.id}" aria-label="Take out ${esc(p.name)}">×</button>` : ""}</li>`).join("")}</ul>
    ${j.solo ? "" : `<button type="button" class="btn" data-do="qradd">+ Add</button>`}</div>
    ${many ? `<label class="f">Name on the label<input name="name" required maxlength="100" value="${esc(j.name || boxName(j.ids))}"></label><p class="hint">Scanning it opens this box. You can add or remove parts later without printing it again.</p>` : `<p class="hint">Scanning it opens this part.${j.solo ? "" : " Tap “+ Add” if the box holds more than this."}</p>`}
    <div class="bar"><button class="main" name="go" value="sheet">Add to print sheet</button><button class="btn" name="go" value="now">Print only this</button><button type="button" class="btn" data-do="close">Cancel</button></div></form>`;
  if (!dlg.open) dlg.showModal();
  const sel = $("#qrbox"), name = dlg.querySelector("[name=name]");
  if (sel) sel.onchange = () => qrStart(byId(j.part), +sel.value || null);
  if (name) name.oninput = () => j.name = name.value;
  dlg.querySelector("form").onsubmit = async e => {
    e.preventDefault();
    const now = e.submitter?.value === "now";
    let what = {parts:[j.ids[0]]};
    if (many) {
      const d = {name:name.value.trim(), parts:j.ids};
      const r = j.box ? await act("PATCH", `/api/places/${j.box}`, d) : await act("POST", "/api/places", {...d, fresh:true});
      if (!r) return;
      what = {boxes:[j.box || r.place]};
    }
    if (now) { dlg.close(); if (many) location.hash = `places/${what.boxes[0]}`; location.href = `/labels.html?${many ? "boxes" : "parts"}=${(what.boxes || what.parts)[0]}`; }
    else if (await toSheet(what)) dlg.close();
  };
}
const toSheet = what => act("POST", "/api/print-list", what, j => (j.new ? `${plural(j.new, "label")} added. ` : "Already on the print sheet. ") + `${plural(j.labels, "label")} waiting to be printed`);
function labelDialog() {
  const box = (n, v, t, on) => `<label class="check"><input type="checkbox" name="${n}" value="${v}"${on ? " checked" : ""}>${esc(t)}</label>`;
  dlg.innerHTML = `<form><h2>Labels</h2><p class="hint">Each label holds only the place itself, not the server’s address, so it keeps working if the address changes.</p>
    ${S.places.map(p => box("b", p.id, p.name, true)).join("")}<label class="check"><input type="checkbox" name="parts">Also a label for every part in these places</label>
    <div class="bar"><button class="main">Add to print sheet</button><button type="button" class="btn" data-do="close">Cancel</button></div></form>`;
  dlg.showModal();
  dlg.querySelector("form").onsubmit = async e => {
    e.preventDefault(); const f = new FormData(e.target), b = f.getAll("b").map(Number);
    if (!b.length) return toast("Tick at least one place");
    if (await toSheet({boxes:b, parts:f.get("parts") ? S.parts.filter(p => b.includes(p.place_id)).map(p => p.id) : []})) dlg.close();
  };
}
function orderDialog() {
  ask(`<h2>Add from a shop order</h2><p class="hint">Choose the PDF invoice, or paste the list of items from the order email or cart. You check the list before anything is added, and the invoice itself is not saved.</p>
    <div class="bar"><label class="btn">Choose a PDF invoice<input type="file" accept="application/pdf,.pdf" id="orderpdf"></label></div>
    ${area("text", "Or paste the order", "", 8)}${buttons("Find the parts")}`, async d => {
    try { const j = await api("POST", "/api/orders", d); setTimeout(() => orderReview(j.rows), 0); return true; } catch (e) { toast(e.message); }
  });
}
function orderReview(rows) {
  dlg.innerHTML = `<form><h2>Check the parts</h2><p class="hint">Untick what is not a part. Fix names and counts if needed.</p>
    <ul class="order">${rows.map((x, i) => `<li><input type="checkbox" name="u${i}" aria-label="Add ${esc(x.name)}"${x.use ? " checked" : ""}><div><input name="d${i}" value="${esc(x.desc)}" aria-label="Part"><span class="meta">${esc([T[x.type]?.name, x.name === x.desc ? "" : x.name, x.note].filter(Boolean).join(", "))}</span></div><input name="q${i}" class="oq" inputmode="numeric" value="${x.qty}" aria-label="Count"></li>`).join("")}</ul>
    ${placeField("")}${buttons("Add to drawer")}</form>`;
  if (!dlg.open) dlg.showModal();
  dlg.querySelector("form").onsubmit = async e => {
    e.preventDefault(); const f = new FormData(e.target);
    const items = rows.map((_, i) => f.get("u" + i) ? {desc:f.get("d" + i), qty:f.get("q" + i).replace(/\D/g, "")} : null).filter(Boolean);
    if (await act("POST", "/api/parts/batch", {items, location:f.get("location")}, j => `${plural(j.added.length, "part")} added${j.merged ? `, ${j.merged} counted up` : ""}`)) dlg.close();
  };
}
const placeField = v => `<label class="f">Place<span class="inrow"><input name="location" list="plist" value="${esc(v)}" autocomplete="off"><button type="button" class="btn" data-do="scanplace">Scan</button></span></label><datalist id="plist">${S.places.map(p => `<option value="${esc(p.name)}">`).join("")}</datalist>`;

/* ---- datasheets ---- */
function sheetBlock(p) {
  if (p.sheet) return `<div class="f">Datasheet<div class="bar tight"><a class="main btn" href="${esc(p.sheet.url)}" target="_blank" rel="noopener">Open datasheet</a><button type="button" class="btn danger" data-do="sheetdel">Remove</button></div><p class="hint">Saved on your server. From: ${esc(p.sheet.source)}</p></div>`;
  const web = `https://duckduckgo.com/?q=${encodeURIComponent((p.number || p.desc) + " datasheet pdf")}`;
  return `<div class="f">Datasheet<div class="bar tight">${p.number ? `<button type="button" class="btn" data-do="sheetfind">Find it</button>` : ""}<a class="btn" href="${esc(web)}" target="_blank" rel="noopener noreferrer">Search the web</a><label class="btn">Upload PDF<input type="file" accept="application/pdf,.pdf" data-sheet="${p.id}"></label></div>
    <span class="inrow"><input id="slink" type="url" inputmode="url" placeholder="Or paste a link to a PDF" aria-label="Link to a PDF"><button type="button" class="btn" data-do="sheetlink">Get</button></span></div>`;
}
async function getSheet(send, wait) {
  const p = cur, keep = new FormData(dlg.querySelector("form"));
  toast(wait);
  const j = await act("POST", `/api/parts/${p.id}/datasheet`, send, "Datasheet saved");
  if (!j || !dlg.open || cur !== p) return;
  partDialog(S.parts.find(x => x.id === p.id));
  for (const [k, v] of keep) { const el = dlg.querySelector(`[name="${k}"]`); if (el && el.type !== "file") el.value = v; }   // unsaved typing stays
}

/* ---- picking a type ---- */
const pickBox = $("#pick");
let onPick = null;
function pickType({title, list, now = "", count, first}, done) {
  onPick = done;
  pickBox.innerHTML = `<h2>${title}</h2><input id="tq" type="search" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go" placeholder="fuse, switch, potentiometer" aria-label="Search types"><div id="tl"></div><div class="bar"><button class="btn" data-do="unpick">Cancel</button></div>`;
  const show = () => {
    const q = bare($("#tq").value).trim(), words = q.split(/\s+/).filter(Boolean);
    const rank = t => { const n = bare(t.name); return n.startsWith(q) ? 0 : n.includes(q) ? 1 : 2; };
    let hit = list.filter(t => words.every(w => t.find.includes(w)));
    if (!hit.length) hit = list.filter(t => words.every(w => bare(KIND[t.kind]).includes(w)));
    const row = t => `<button class="typerow" data-do="picked" data-t="${t.id}"${t.id === now ? ' aria-current="true"' : ""}>${esc(t.name)}${count ? `<span class="count">${count[t.id]}</span>` : ""}</button>`;
    let h = first && !q ? `<button class="typerow" data-do="picked" data-t="">${first}</button>` : "";
    if (q) h += hit.sort((a, b) => rank(a) - rank(b)).map(row).join("");
    else for (const k of Object.keys(KIND)) { const g = hit.filter(t => t.kind === k); if (g.length) h += `<h3>${KIND[k]}</h3>${g.map(row).join("")}`; }
    $("#tl").innerHTML = h || `<p class="meta">No type like that. Try another word, or use “Other part”.</p>`;
    $("#tl").scrollTop = 0;
  };
  $("#tq").oninput = show;
  $("#tq").onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); if ($("#tq").value.trim()) $("#tl .typerow")?.click(); } };
  show(); pickBox.showModal(); $("#tq").focus();
}

/* ---- photos and files ---- */
async function shrink(file) {
  let im;
  try { im = await createImageBitmap(file, {imageOrientation:"from-image"}); } catch { throw new Error("This photo format cannot be read here. Use JPG or PNG."); }
  const k = Math.min(1, 1600 / Math.max(im.width, im.height)), c = document.createElement("canvas");
  c.width = im.width * k; c.height = im.height * k;
  c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
  return new Promise(r => c.toBlob(r, "image/jpeg", .86));
}
/* Marking reader: the photo stays on the phone at full size and only the
   boxed part is sent, which is what makes small print readable. */
let shot = null;
async function photoDialog(file) {
  let im;
  try { im = await createImageBitmap(file, {imageOrientation:"from-image"}); } catch { throw new Error("This photo format cannot be read here. Use JPG or PNG."); }
  dlg.innerHTML = `<h2>Read the marking</h2><p class="hint">Drag a box around the text on the part. It reads much better than the whole photo.</p>
    <canvas id="shot"></canvas><div id="reads" role="status"></div>
    <div class="bar"><button class="main" data-do="readbox">Read marking</button><label class="btn">New photo<input type="file" accept="image/*" capture="environment" id="recam"></label><button class="btn" data-do="close">Cancel</button></div>`;
  if (!dlg.open) dlg.showModal();
  const c = $("#shot"), k = Math.min(1, 1400 / Math.max(im.width, im.height));
  c.width = Math.round(im.width * k); c.height = Math.round(im.height * k);
  shot = {im, c, k, box:null};
  let from = null;
  const at = e => { const r = c.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * c.width, (e.clientY - r.top) / r.height * c.height].map((v, i) => Math.max(0, Math.min(v, i ? c.height : c.width))); };
  const paint = () => {
    const g = c.getContext("2d"), b = shot.box;
    g.drawImage(im, 0, 0, c.width, c.height);
    if (!b) return;
    g.fillStyle = "rgba(8,16,26,.55)"; g.fillRect(0, 0, c.width, c.height);
    if (b[2] > 1 && b[3] > 1) g.drawImage(im, b[0] / k, b[1] / k, b[2] / k, b[3] / k, ...b);
    g.strokeStyle = "#f2b544"; g.lineWidth = Math.max(3, c.width / 220); g.strokeRect(...b);
  };
  c.onpointerdown = e => { from = at(e); c.setPointerCapture(e.pointerId); e.preventDefault(); };
  c.onpointermove = e => { if (!from) return; const p = at(e); shot.box = [Math.min(from[0], p[0]), Math.min(from[1], p[1]), Math.abs(from[0] - p[0]), Math.abs(from[1] - p[1])]; paint(); };
  c.onpointerup = c.onpointercancel = () => { from = null; const b = shot.box; if (b && (b[2] < c.width * .02 || b[3] < c.height * .01)) { shot.box = null; paint(); } };
  paint();
}
async function readBox() {
  const {im, k, box} = shot, out = $("#reads"), go = dlg.querySelector("[data-do=readbox]"), mine = shot;
  let [x, y, w, h] = box ? box.map(v => v / k) : [0, 0, im.width, im.height];
  if (box) { const p = Math.max(w, h) * .05; const x2 = Math.min(im.width, x + w + p), y2 = Math.min(im.height, y + h + p); x = Math.max(0, x - p); y = Math.max(0, y - p); w = x2 - x; h = y2 - y; }
  const z = Math.min(1, 2000 / Math.max(w, h)), c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w * z)); c.height = Math.max(1, Math.round(h * z));
  c.getContext("2d").drawImage(im, x, y, w, h, 0, 0, c.width, c.height);
  go.disabled = true; out.innerHTML = `<p class="meta">Reading. This can take up to 15 seconds.</p>`;
  try {
    const {found} = await api("POST", "/api/read-marking", await new Promise(r => c.toBlob(r, "image/jpeg", .93)));
    if (shot !== mine || !dlg.open) return;
    const row = l => `<div class="guesses">${l.map(g => `<button class="btn" data-do="guess" data-t="${esc(g.text)}">${esc(g.text)}</button>`).join("")}</div>`;
    const yes = found.filter(g => g.sure), maybe = found.filter(g => !g.sure);
    out.innerHTML = found.length ? (yes.length ? `<h3>Known part number</h3>${row(yes)}` : "") + (maybe.length ? `<h3>${yes.length ? "Other text it saw" : "Not sure, compare with the part"}</h3>${row(maybe)}` : "")
      : `<p class="missing">No text found. ${box ? "Try a new photo with light from the side." : "Draw a tight box around the text and read again."}</p>`;
  } catch (e) { if (shot === mine) out.innerHTML = `<p class="missing">${esc(e.message)}</p>`; }
  go.disabled = false;
}
async function files(input) {
  const fs = await Promise.all([...input.files].map(async f => ({name:f.name, text:await f.text()})));
  return {files:fs, name:(fs.find(f => f.name.endsWith(".kicad_sch")) || fs[0]).name.replace(/\.[^.]+$/, "")};
}

/* ---- events ---- */
const actions = {
  add: addTyped,
  guess: b => { dlg.close(); location.hash = "parts"; $("#q").value = b.dataset.t; preview(); draw(); scrollTo(0, 0); },
  readbox: () => readBox(),
  kind: b => { kindFilter = b.dataset.k; typeFilter = ""; draw(); },
  order: orderDialog,
  labels: labelDialog,
  newplace: () => ask(`<h2>Add a place</h2><label class="f">Name<input name="name" required placeholder="drawer 3"></label>${area("notes", "Notes", "", 2)}${buttons("Add place")}`, async d => { const j = await act("POST", "/api/places", d, "Place added"); if (j) location.hash = `places/${j.place}`; return j; }),
  shortname: b => dlg.querySelector("[name=name]").value = boxName(S.parts.filter(p => p.place_id === +b.dataset.id && !p.board_id).map(p => p.id), +b.dataset.id),
  placeedit: el => { const b = cur = S.places.find(x => x.id === +el.dataset.id); ask(`<h2>Edit place</h2><label class="f">Name<input name="name" required value="${esc(b.name)}"><p class="hint">A printed label keeps working after a new name.</p></label>${b.name.length > 24 && S.parts.some(p => p.place_id === b.id && !p.board_id) ? `<button type="button" class="btn small" data-do="shortname" data-id="${b.id}">Use a short name</button>` : ""}${area("notes", "Notes", b.notes, 2)}${buttons("Save", "delplace")}`, d => act("PATCH", `/api/places/${b.id}`, d, "Saved")); },
  delplace: async () => { if (confirm(`Delete ${cur.name}? Its parts stay, without a place.`) && await act("DELETE", `/api/places/${cur.id}`, null, "Deleted")) { dlg.close(); location.hash = "places"; } },
  placenew: b => ask(`<h2>Add new parts to ${esc(placeName(+b.dataset.id))}</h2>${area("text", "Parts", "", 9, "One part per line, <code>x5</code> for the count.")}${buttons("Add parts")}`, d => act("POST", "/api/parts", {...d, location:placeName(+b.dataset.id)}, "Parts added")),
  putpart: b => { const id = +b.dataset.id; pickParts(`Add to ${esc(placeName(id))}`, S.parts.filter(p => !p.board_id && p.place_id !== id), ids => act("PATCH", `/api/places/${id}`, {add:ids}, `${plural(ids.length, "part")} added to ${placeName(id)}`)); },
  qr: () => qrStart(byId(cur.id), cur.board_id ? null : cur.place_id || null),
  qrplace: b => qrStart(null, +b.dataset.id),
  qradd: () => pickParts("Add to this box", S.parts.filter(p => !p.board_id && !qrJob.ids.includes(p.id)), ids => { qrJob.ids.push(...ids); qrDraw(); }),
  qrdrop: b => { qrJob.ids = qrJob.ids.filter(i => i !== +b.dataset.id); qrDraw(); },
  putscan: b => startScan({place:+b.dataset.id}),
  scanplace: () => startScan({field:true}),
  sheetfind: () => getSheet({}, "Looking for the datasheet. This can take up to 40 seconds"),
  sheetlink: () => { const url = $("#slink").value.trim(); if (!url) return toast("Paste a link first"); getSheet({url}, "Downloading the datasheet"); },
  sheetdel: async () => { const p = cur; if (confirm("Remove this datasheet?") && await act("DELETE", `/api/parts/${p.id}/datasheet`, null, "Removed")) partDialog(S.parts.find(x => x.id === p.id)); },
  untype: () => { typeFilter = ""; draw(); },
  findtype: () => {
    const count = {}; S.parts.forEach(p => count[p.type] = (count[p.type] || 0) + 1);
    pickType({title:"Show one type", list:TYPES.filter(t => count[t.id]), count, now:typeFilter}, t => { typeFilter = t; kindFilter = ""; $("#q").value = ""; preview(); draw(); scrollTo(0, 0); });
  },
  addtype: () => pickType({title:"Type of part", list:TYPES, now:hint?.type, first:"Work it out from the text"}, t => { addType = t; preview(); }),
  edittype: () => pickType({title:"Type of part", list:TYPES, now:dlg.querySelector("[name=type]").value || cur.type, first:"Work it out from the text"}, t => {
    dlg.querySelector("[name=type]").value = t; $("#ptype").textContent = t ? T[t].name : "Worked out from the text"; }),
  picked: b => { pickBox.close(); onPick(b.dataset.t); },
  unpick: () => pickBox.close(),
  more: b => stepCount(b, 1),
  less: b => stepCount(b, -1),
  part: b => partDialog(S.parts.find(p => p.id === +b.dataset.id)),
  close: () => dlg.close(),
  delpart: async () => { if (confirm(`Delete ${cur.name}?`) && await act("DELETE", `/api/parts/${cur.id}`, null, "Deleted")) dlg.close(); },
  loose: async () => { if (await act("PATCH", `/api/parts/${cur.id}`, {loose:true}, "Moved to drawer")) dlg.close(); },
  bulk: () => ask(`<h2>Add a whole list</h2>${area("text", "Parts", "", 12, LISTHINT)}${buttons("Add to drawer")}`, d => act("POST", "/api/parts", d, j => `${plural(j.added.length, "line")} added to drawer`)),
  out: async () => { await fetch("/logout", {method:"POST"}); location.href = "/login"; },
  newboard: () => ask(`<h2>Add a board</h2><label class="f">What is it<input name="name" required placeholder="Beko TV colour decoder, 50S 187"></label>${area("parts", "Parts worth saving", "", 7, "One part per line, for example <code>TDA4555</code> or <code>8.867238 MHz crystal</code>.")}${area("notes", "Notes", "", 2)}${buttons("Add board")}`,
    async d => { const j = await act("POST", "/api/boards", d, "Board added"); if (j) location.hash = `boards/${j.board}`; return j; }),
  boardparts: b => ask(`<h2>Add parts from this board</h2>${area("text", "Parts", "", 8, "One part per line, <code>x2</code> if there are two.")}${buttons("Add parts")}`, d => act("POST", "/api/parts", {...d, board_id:+b.dataset.id}, "Parts added")),
  boardedit: el => { const b = cur = S.boards.find(x => x.id === +el.dataset.id); ask(`<h2>Edit board</h2><label class="f">What is it<input name="name" required value="${esc(b.name)}"></label>${area("notes", "Notes", b.notes, 3)}${buttons("Save", "delboard")}`, d => act("PATCH", `/api/boards/${b.id}`, d, "Saved")); },
  delboard: async () => { if (confirm(`Delete ${cur.name} and the parts still on it?`) && await act("DELETE", `/api/boards/${cur.id}`, null, "Deleted")) { dlg.close(); location.hash = "boards"; } },
  projedit: el => { const p = cur = S.projects.find(x => x.id === +el.dataset.id); ask(`<h2>Edit project</h2><label class="f">Name<input name="name" required value="${esc(p.name)}"></label>${p.built ? "" : `<label class="f">How many boards to build<input name="copies" type="number" min="1" max="1000" required value="${p.copies}"></label>`}${buttons("Save", "delproj")}`, d => act("PATCH", `/api/projects/${p.id}`, d, "Saved")); },
  delproj: async () => { if (confirm(`Delete ${cur.name}?`) && await act("DELETE", `/api/projects/${cur.id}`, null, "Deleted")) { dlg.close(); location.hash = "projects"; } },
  built: b => { const p = S.projects.find(x => x.id === +b.dataset.id), left = p.lines.some(l => !good(l));
    if (confirm(`Take the parts for ${p.name} out of the drawer, substitutes included?${left ? " Some parts are still missing." : ""}`)) act("POST", `/api/projects/${p.id}/built`, {}, "Marked as built"); },
  unbuilt: b => act("POST", `/api/projects/${b.dataset.id}/unbuilt`, {}, "Parts put back"),
  line: b => act("PATCH", `/api/lines/${b.dataset.id}`, {override:b.dataset.o || null}),
  copy: async () => {
    const text = toBuy().map(s => `${s.n}x ${s.label}${s.footprint ? " (" + s.footprint + ")" : ""}`).join("\n");
    let done = false;
    try { await navigator.clipboard.writeText(text); done = true; } catch { /* needs HTTPS, so use the old way at home */
      const a = document.createElement("textarea"); a.value = text; document.body.append(a); a.select(); done = document.execCommand("copy"); a.remove(); }
    if (done) toast("List copied");
    else { ask(`<h2>Shopping list</h2>${area("t", "Copy this text", text, 12)}<div class="bar"><button class="btn">Close</button></div>`, () => true); dlg.querySelector("textarea").select(); }
  },
  bought: b => { const s = toBuy().find(x => x.i === +b.dataset.i);
    const what = [s.label, s.kind === "capacitor" && s.polar ? "electrolytic" : "", s.smd ? "SMD" : ""].filter(Boolean).join(" ");
    ask(`<h2>Bought ${esc(s.label)}</h2><label class="f">Part<input name="what" required value="${esc(what)}"></label><div class="two"><label class="f">Count<input name="n" type="number" min="1" required value="${s.n}"></label><label class="f">Place<input name="loc"></label></div>${buttons("Add to drawer")}`,
      d => act("POST", "/api/parts", {text:`${d.what} x${d.n}${d.loc.trim() ? " @" + d.loc.trim() : ""}`}, "Added to drawer")); },
};
document.addEventListener("click", e => { const b = e.target.closest("[data-do]"); if (b) actions[b.dataset.do](b); });
document.addEventListener("change", async e => {
  const t = e.target;
  if (t.id === "subs") { alsoSubs = t.checked; store.set("subs", alsoSubs ? "1" : "0"); return draw(); }
  if (t.type !== "file" || !t.files.length) return;
  try {
    if (t.id === "qrcam") {
      const im = await createImageBitmap(t.files[0], {imageOrientation:"from-image"}).catch(() => null);
      onScan(im ? readCode(im, im.width, im.height) : "");
    } else if (t.id === "orderpdf") {
      toast("Reading the invoice");
      const j = await api("POST", "/api/orders", new Blob([t.files[0]], {type:"application/pdf"}));
      orderReview(j.rows);
    } else if (t.dataset.sheet) {
      if (t.files[0].size > 30 * 1024 * 1024) throw new Error("That PDF is over 30 MB.");
      await getSheet(new Blob([t.files[0]], {type:"application/pdf"}), "Saving the datasheet");
    } else if (t.id === "cam" || t.id === "recam") {
      await photoDialog(t.files[0]);
    } else if (t.dataset.photo) {
      const j = await act("POST", `/api/${t.dataset.photo}/photo`, await shrink(t.files[0]), "Photo saved");
      if (j && t.dataset.photo.startsWith("parts/") && dlg.open) dlg.close();
    } else if (t.dataset.update) {
      const {files:f} = await files(t); await act("PATCH", `/api/projects/${t.dataset.update}`, {files:f}, "Project updated");
    } else if ("new" in t.dataset) {
      const j = await act("POST", "/api/projects", await files(t), "Project added"); if (j) location.hash = `projects/${j.project}`;
    }
  } catch (x) { toast(x.message); }
  t.value = "";
});
$("#scanbtn").addEventListener("click", e => { if (e.target.id !== "qrcam" || inApp >= 2 || isSecureContext) { e.preventDefault(); startScan(null); } else scanFor = null; });
$("#entry").addEventListener("submit", e => { e.preventDefault(); addTyped(); });
$("#q").addEventListener("input", () => { if (tab() !== "parts") location.hash = "parts"; hint = null; preview(); draw(); });

/* ---- drawing the page ---- */
const tab = () => ["places", "boards", "projects", "shopping"].find(t => location.hash.slice(1).split("/")[0] === t) || "parts";
function draw() {
  const t = tab(), id = +location.hash.split("/")[1] || 0;
  $("#view").innerHTML = {parts:viewParts, places:viewPlaces, boards:viewBoards, projects:viewProjects, shopping:viewShopping}[t](id);
  $("#preview").hidden = t !== "parts";
  $("#waiting").hidden = !S.labels; $("#waiting").textContent = S.labels || "";
  document.querySelectorAll("nav a").forEach(a => a.dataset.tab === t ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
}
addEventListener("hashchange", () => { draw(); scrollTo(0, 0); });
document.addEventListener("visibilitychange", () => { if (!document.hidden && !dlg.open && !pickBox.open && !document.activeElement.matches(".qty")) act("GET", "/api/state"); });
(async () => {
  try { TYPES = await api("GET", "/api/types"); T = Object.fromEntries(TYPES.map(t => [t.id, t])); } catch (e) { return toast(e.message); }
  act("GET", "/api/state");
})();
