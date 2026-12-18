// okfreq HTML report: History, search, Play on the use case map and the use case diagram.
// Every page reads without this file. Every control is optional: a page without one of them has no
// error, only no History, no search or no Play. The script sets no inline style; it sets classes.
"use strict";
(() => {
  const history = document.getElementById("history");
  const KEY = "okfreq-history";
  const keep = v => { try { localStorage.setItem(KEY, v); } catch (e) { /* the browser refuses storage: History still works */ } };
  const box = document.getElementById("search"), q = document.getElementById("q"), res = document.getElementById("results");
  // Search needs its box, its field and its results; with one missing there is no search and "/" is the host's.
  const search = box && q && res;
  if (history) {
    try { history.checked = localStorage.getItem(KEY) === "1"; } catch (e) { /* no storage: History starts off */ }
    history.addEventListener("change", () => { keep(history.checked ? "1" : "0"); if (search && !box.hidden) draw(); });
  }

  // ---- search; the links of the index are relative to the folder of this script
  const here = document.currentScript;
  const base = here && here.src ? here.src.replace(/[^/]*$/, "") : "";
  let hits = [], sel = 0;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const open = () => { box.hidden = false; q.value = ""; draw(); q.focus(); };
  const close = () => { box.hidden = true; };
  // An ID match is a match between the query and the full ID `i` of an entry, by one of two rules: the ID parts (at
  // least two dash-separated parts equal to the last parts of the ID, in any case, the last one compared as a number,
  // so `block-14` finds BLOCK-014 and not BLOCK-140), or a bare number (digits only, the number of the ID's last part).
  function idMatch(t, id) {
    if (!id) return false;
    const have = id.toLowerCase().split("-");
    if (/^\d+$/.test(t)) return +have[have.length - 1] === +t;
    const want = t.split("-");
    if (want.length < 2 || want.length > have.length || !/^\d+$/.test(want[want.length - 1])) return false;
    const skip = have.length - want.length;
    return want.every((part, k) => k === want.length - 1 ? +have[skip + k] === +part : have[skip + k] === part);
  }
  // The two texts the script writes are the host's to replace: data-okfreq-hint and data-okfreq-nothing on the search box.
  // A missing or empty attribute gives the English default; {q} in the second one is the query, escaped.
  const hintText = () => box.getAttribute("data-okfreq-hint") || "Type a word, an ID or the end of one (such as 12), or a file name.";
  const nothingText = () => box.getAttribute("data-okfreq-nothing") || "Nothing matches “{q}”.";
  function draw() {
    const t = q.value.trim().toLowerCase();
    if (t.length < 2) { res.innerHTML = `<p>${esc(hintText())}</p>`; hits = []; return; }
    const shown = (window.SEARCH || []).filter(x => !history || history.checked || !x.r);
    const byId = shown.filter(x => idMatch(t, x.i));
    // The ID matches come first, then the text hits, each entry once; the cap counts the ID matches first.
    hits = byId.concat(shown.filter(x => !byId.includes(x) && (x.t + " " + x.s + " " + (x.m || "")).toLowerCase().includes(t))).slice(0, 30);
    let html = "", last = "";
    hits.forEach((x, i) => {
      if (x.k !== last) { html += `<h3>${esc(x.k === "File" ? "Files" : x.k + "s")}</h3>`; last = x.k; }
      const sub = x.k === "File" ? `${x.s} · ${x.n} behaviour${x.n > 1 ? "s" : ""}` : x.s;
      html += `<a href="${esc(base + x.h)}" data-i="${i}"><small>${esc(sub)}${x.r ? " · retired" : ""}</small>${esc(x.t)}</a>`;
    });
    res.innerHTML = html || `<p>${esc(nothingText()).split("{q}").join(esc(q.value))}</p>`;
    sel = 0; mark();
  }
  const mark = () => res.querySelectorAll("a").forEach(a => a.classList.toggle("sel", +a.dataset.i === sel));
  if (search) {
    const opener = document.getElementById("search-open");
    if (opener) opener.addEventListener("click", open);
    const closer = document.getElementById("search-close");
    if (closer) closer.addEventListener("click", close);
    box.addEventListener("click", e => { if (e.target === box) close(); });
    q.addEventListener("input", draw);
    q.addEventListener("keydown", e => {
      if (e.key === "ArrowDown") sel = Math.min(hits.length - 1, sel + 1);
      else if (e.key === "ArrowUp") sel = Math.max(0, sel - 1);
      else if (e.key === "Enter" && hits[sel]) { location.href = base + hits[sel].h; return; }
      else if (e.key === "Escape") { close(); return; }
      else return;
      e.preventDefault(); mark();
    });
    addEventListener("keydown", e => {
      if (e.key === "Escape" && !box.hidden) { close(); return; }
      if (!box.hidden || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) || e.target.isContentEditable) return;
      // data-okfreq-slash="off" on the search box leaves "/" to the host; the button and Escape still work.
      if (e.key === "/" && box.getAttribute("data-okfreq-slash") !== "off") { e.preventDefault(); open(); }
    });
  }

  // ---- Play a path on the map: a dot walks the path, step by step
  const svg = document.querySelector("svg.metro");
  if (!svg) return;
  document.querySelectorAll("[data-play]").forEach(b => { b.removeAttribute("hidden"); });
  const NS = "http://www.w3.org/2000/svg";
  const tok = document.createElementNS(NS, "circle");
  tok.setAttribute("r", "8"); tok.setAttribute("class", "tok"); svg.appendChild(tok);
  let run = 0;
  // The token colour is the colour of the path: the class path-1, path-2 or path-3 (the third for every later path).
  async function play(pi) {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const me = ++run;
    const steps = [...svg.querySelectorAll(`.tr[data-paths~="${pi}"]`)].sort((a, b) => a.getAttribute(`data-step-${pi}`) - b.getAttribute(`data-step-${pi}`));
    svg.classList.add("playing"); svg.querySelectorAll(".on").forEach(x => x.classList.remove("on"));
    tok.setAttribute("class", `tok show path-${Math.min(pi, 2) + 1}`);
    for (const tr of steps) {
      if (me !== run) return;
      tr.classList.add("on");
      const p = tr.querySelector(".hit"), L = p.getTotalLength(), t0 = performance.now();
      const ends = [p.getPointAtLength(0), p.getPointAtLength(L)];
      svg.querySelectorAll(".st").forEach(st => { const c = st.querySelector("circle"); if (ends.some(pt => Math.abs(pt.x - c.cx.baseVal.value) < 1 && Math.abs(pt.y - c.cy.baseVal.value) < 1)) st.classList.add("on"); });
      await new Promise(done => {
        const f = now => {
          if (me !== run) return done();
          const k = Math.min(1, (now - t0) / 900), e = k < .5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2, pt = p.getPointAtLength(L * e);
          tok.setAttribute("cx", pt.x); tok.setAttribute("cy", pt.y);
          k < 1 ? requestAnimationFrame(f) : setTimeout(done, 350);
        };
        requestAnimationFrame(f);
      });
    }
    setTimeout(() => { if (me === run) { svg.classList.remove("playing"); tok.classList.remove("show"); } }, 1200);
  }
  document.querySelectorAll("[data-play]").forEach(b => b.addEventListener("click", () => play(+b.dataset.play)));
})();
