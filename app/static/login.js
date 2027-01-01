const e = new URLSearchParams(location.search).get("e");
document.getElementById("err").textContent =
  e === "wrong" ? "That password is wrong." : e === "wait" ? "Too many tries. Wait 5 minutes and try again." : "";
