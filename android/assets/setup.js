"use strict";
var $ = function (id) { return document.getElementById(id); };
var q = new URLSearchParams(location.hash.slice(1));
$("u").value = q.get("url") || "";
function say(text, busy) {
  $("msg").textContent = text; $("msg").className = busy ? "busy" : "";
  $("go").disabled = $("find").disabled = !!busy;
}
if (q.get("lost")) { $("h").textContent = "Drawer did not answer"; $("go").textContent = "Try again"; say("Check that the computer is on and this phone is on the same network."); }
$("f").onsubmit = function (e) { e.preventDefault(); say("Connecting", true); location.href = "drawer://save?u=" + encodeURIComponent($("u").value.trim()); };
$("find").onclick = function () { say("Looking for Drawer. This takes a few seconds.", true); location.href = "drawer://find"; };
