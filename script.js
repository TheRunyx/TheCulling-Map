"use strict";
// ---------------------------------------------------------------------------------------------------------------
// Data formats accepted (see README.md):
//   simple : [{"name":"Foo","class":"Bar","x":123,"y":456,"z":0,"color":"#f00"?}, ...]   (also {"points":[...]}, X/Y/Z upper case ok)
//   FModel : the raw level/actor export (array of objects with Properties.RelativeLocation) – root components only
// ---------------------------------------------------------------------------------------------------------------
const css = getComputedStyle(document.documentElement), tok = n => css.getPropertyValue(n).trim();
const PALETTE = Array.from({ length: 12 }, (_, i) => tok(`--color-data-${i + 1}`));
const C_LINE = tok("--color-line"), C_LIGHT = tok("--color-line-light"), C_DATA = tok("--color-data-default");
// HTML-escape every data / file-name string before it goes into innerHTML or a tooltip
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// "#rgb" / "#rrggbb" -> "#rrggbb", anything else -> null
const PRODUCTION = document.documentElement.dataset.build === "production";
const hex = c => { const m = typeof c === "string" && /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(c.trim()); return !m ? null : "#" + (m[1].length === 3 ? [...m[1]].map(x => x + x).join("") : m[1]).toLowerCase(); };
// layers the user switched off, by name (so the Normal and Lightning entries of one layer share it); kept across map/mode switches and reloads (fixed and imported layers are not tracked)
const hiddenLayers = new Set(JSON.parse(localStorage.getItem("culling-hidden") || "[]"));
// layers with "off": true in index.json start switched off; the ones the user switched on are remembered here instead
const shownLayers = new Set(JSON.parse(localStorage.getItem("culling-shown") || "[]"));
const rememberHidden = l => { if (l.user || l.fixed) return;
                              if (l.offByDefault) { l.on ? shownLayers.add(l.name) : shownLayers.delete(l.name); localStorage.setItem("culling-shown", JSON.stringify([...shownLayers])); return; }
                              l.on ? hiddenLayers.delete(l.name) : hiddenLayers.add(l.name);
                              localStorage.setItem("culling-hidden", JSON.stringify([...hiddenLayers])); };
let mapLimit = null, CFG, map, toLL, fromLL, nextColor = 0, tileLayer = null, userMode = false, MAPS, state = { map: null, mode: null };
let iconStyle = localStorage.getItem("culling-icons") === "color" ? "color" : "white";   // ICONS selector: white outline icons or coloured ones (layers with an "iconColor")
const layers = [];                       // {id, name, color, points, group, on}
// Pictures of an object in its popup: small previews; a click opens the picture over the whole page (see lightbox below).
const SHOT_OK = /^shots\/[\w.-]+\.webp$/;
// the pictures are the point's own "shots" field in the data file: ["shots/x.webp", ...] relative to maps/<map>/ (tools/build_shots.py)
const shotsFor = (opts, p) => (p.extra && Array.isArray(p.extra.shots) ? p.extra.shots : []).filter(s => typeof s === "string" && SHOT_OK.test(s));
const shotsHtml = shots => shots.length
  ? `<div class="tt-shots n${Math.min(shots.length, 2)}">${shots.map(s => `<a class="tt-shot" href="maps/${esc(state.map)}/${esc(s)}" target="_blank" rel="noopener" title="Click to enlarge"><img src="maps/${esc(state.map)}/${esc(s)}" loading="lazy" alt="Screenshot of the object"></a>`).join("")}</div>` : "";
// Info banner: opens when a marker is clicked (not on hover) and closes with its x, Esc or a click on the map.
const bindInfo = (mk, html, extraClass) => {
  mk.bindPopup(html, { className: "info" + (extraClass ? " " + extraClass : ""), maxWidth: 340, minWidth: 300, autoPan: false, closeButton: true });
  mk.on("popupopen", e => { const el = e.popup.getElement(); if (el && !el._shots) { el._shots = true; el.addEventListener("click", onShotClick); } });
};
// Keep an opened banner inside the free part of the map (not under the menu column / the bottom sheet); Leaflet's own autoPan only knows the whole map box.
const AIR = 16;
const panIntoView = e => {
  const el = e.popup.getElement(); if (!el || !map) return;
  const r = el.getBoundingClientRect(), m = map.getContainer().getBoundingClientRect(), p = document.getElementById("panel").getBoundingClientRect();
  const side = p.width < m.width * 0.6;                                         // menu column beside the map (desktop) or sheet below it (phone)
  const left = (side ? Math.max(m.left, p.right) : m.left) + AIR, right = m.right - AIR, top = m.top + AIR, bottom = (side ? m.bottom : Math.min(m.bottom, p.top)) - AIR;
  const dx = r.left < left ? r.left - left : r.right > right ? r.right - right : 0, dy = r.top < top ? r.top - top : r.bottom > bottom ? r.bottom - bottom : 0;
  if (!dx && !dy) return;
  // the map keeps its centre over the image (moveend handler in main); that would push a banner near the map edge straight back
  // out of view, so the keep-inside check is skipped for this one move
  map._keepingInside = true; map.once("moveend", () => { map._keepingInside = false; });
  map.panBy([dx, dy]);
};

const lightbox = (() => {
  let el, img, cap, cnt, prev, next, close, list = [], i = 0, title = "", opener = null;
  const build = () => {
    el = document.createElement("div"); el.id = "lightbox"; el.hidden = true;
    el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", "Screenshot preview");
    el.innerHTML = '<img alt=""><div class="lb-bar"><span class="lb-cap"></span><span class="lb-cnt"></span>' +
      '<button type="button" class="key lb-prev" aria-label="Previous picture">❮</button><button type="button" class="key lb-next" aria-label="Next picture">❯</button>' +
      '<button type="button" class="key lb-close" aria-label="Close preview">✕ CLOSE</button></div>';
    document.body.appendChild(el);
    img = el.querySelector("img"); cap = el.querySelector(".lb-cap"); cnt = el.querySelector(".lb-cnt");
    prev = el.querySelector(".lb-prev"); next = el.querySelector(".lb-next"); close = el.querySelector(".lb-close");
    el.onclick = e => { if (!e.target.closest(".lb-bar")) api.close(); };              // a click on the picture or the backdrop closes it
    close.onclick = () => api.close();
    prev.onclick = () => go(-1); next.onclick = () => go(1);
    document.addEventListener("keydown", e => {
      if (el.hidden) return;
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); api.close(); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); e.stopPropagation(); go(-1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); e.stopPropagation(); go(1); }
      else if (e.key === "Tab") { e.preventDefault(); const bs = [prev, next, close].filter(b => !b.hidden); const k = bs.indexOf(document.activeElement); bs[(k + (e.shiftKey ? bs.length - 1 : 1)) % bs.length].focus(); }
    }, true);
  };
  const go = d => { if (list.length > 1) show((i + d + list.length) % list.length); };
  const show = n => {
    i = n; img.src = list[i]; img.alt = `${title} (${i + 1} of ${list.length})`;
    cap.textContent = title; cnt.textContent = list.length > 1 ? `${i + 1} / ${list.length}` : "";
    prev.hidden = next.hidden = list.length < 2;
  };
  const api = {
    open(urls, n, name, from) {
      if (!el) build();
      list = urls; title = name || ""; opener = from || null;
      show(n); el.hidden = false; document.documentElement.classList.add("lb-open"); close.focus();
    },
    close() { if (!el || el.hidden) return; el.hidden = true; img.removeAttribute("src"); document.documentElement.classList.remove("lb-open"); if (opener && opener.isConnected) opener.focus(); },
  };
  return api;
})();
// Leaflet stops click events at the popup, so the handler is put on the popup itself (bindInfo)
const onShotClick = e => {
  const a = e.target.closest && e.target.closest(".tt-shot"); if (!a) return;
  e.preventDefault();
  const all = [...a.parentNode.querySelectorAll(".tt-shot")], pop = a.closest(".leaflet-popup-content");
  const nm = pop && pop.querySelector(".tt-name"), ac = pop && pop.querySelector(".tt-actor");
  lightbox.open(all.map(x => x.href), all.indexOf(a), [nm && nm.textContent, ac && ac.textContent].filter(Boolean).join(" · "), a);
};

function pickNum(o, ...ks) { for (const k of ks) if (o[k] !== undefined && o[k] !== null && !isNaN(+o[k])) return +o[k]; return undefined; }

function parseAny(json, fileName) {
  if (json && !Array.isArray(json) && Array.isArray(json.points)) json = json.points;
  if (!Array.isArray(json)) throw new Error("expected a JSON array");
  const pts = [];
  // FModel export?
  if (json.some(o => o && o.Properties && o.Properties.RelativeLocation)) {
    for (const o of json) {
      const rl = o && o.Properties && o.Properties.RelativeLocation; if (!rl || !o.Outer) continue;
      const m = /^(\w+)'(.+)'$/.exec(o.Outer.ObjectName || ""); if (!m) continue;
      const actorCls = m[1], actorPath = m[2];
      const ap = o.Properties.AttachParent && o.Properties.AttachParent.ObjectName;
      if (ap) { const pm = /'(.+)'$/.exec(ap); if (pm && pm[1].replace(/\.[^.]+$/, "") === actorPath) continue; } // child component of the same actor
      pts.push({ name: actorPath.split(".").pop(), cls: actorCls, x: rl.X || 0, y: rl.Y || 0, z: rl.Z || 0, src: o.Name });
    }
    return pts;
  }
  for (const o of json) {
    if (!o) continue;
    const l = o.location || o.Location || o.RelativeLocation || o;
    const x = pickNum(l, "x", "X"), y = pickNum(l, "y", "Y"); if (x === undefined || y === undefined) continue;
    pts.push({ name: o.name ?? o.Name ?? "", cls: o.class ?? o.Class ?? o.type ?? o.Type ?? fileName ?? "points",
               x, y, z: pickNum(l, "z", "Z") ?? 0, color: o.color, info: o.info, extra: o });
  }
  return pts;
}

function addPoints(pts, baseName, opts) {
  const byCls = new Map();
  for (const p of pts) { if (!byCls.has(p.cls)) byCls.set(p.cls, []); byCls.get(p.cls).push(p); }
  for (const [cls, list] of byCls) addLayer(byCls.size > 1 || cls !== baseName ? `${baseName} / ${cls}` : baseName, list, undefined, opts);
}

// The info banner (click on a marker) shows the name, the info lines, the position and, when the point has a "shots" field, the pictures of the object.
// opts.linkBy = "group": while hovering a point, a striped line is drawn to every other point of the layer with the same value of that field
// info banner lines: "a | b | c" (a pipe or a line break starts a new section of its own, set apart by a blank line; empty parts, e.g. after a trailing pipe, are skipped); a line equal to the layer name and the internal "Group: ..." lines (the build tools still read them) are dropped.
// "{chance}" is filled from the point's per-mode "chance" field ({"normal": .., "lightning": ..}); no value = line dropped
// banner header: the layer name as h2 with the layer's icon on its right (same height), then the header stripe; the actor name follows below
const infoHead = (name, icon) => `<div class="tt-head"><h2 class="tt-name">${esc(name)}</h2>${icon}</div><div class="tt-stripe"></div>`;
function infoHtml(p, name) {
  if (!p.info || typeof p.info !== "string") return "";
  const ch = p.extra && p.extra.chance;
  return p.info.split(/\s*\|\s*|\s*\r?\n\s*/).filter(t => t && t.toLowerCase() !== name.toLowerCase() && !/^Group:/.test(t))
    .map(t => t.includes("{chance}") ? (ch && ch[state.mode] ? t.replace("{chance}", ch[state.mode]) : null) : t)
    .filter(t => t !== null).map(t => `<span class="tt-sec">${esc(t)}</span>`).join("");
}
function addLayer(name, points, forceColor, opts) {
  const color = hex(forceColor) || hex(points[0].color) || PALETTE[nextColor++ % PALETTE.length];
  const group = L.layerGroup();
  // opts.icon = image URL (relative to the page): drawn as a round marker instead of a dot; opts.iconSize = px (default 26)
  // opts.iconHover = second image shown while the pointer is over a marker (the game's "_h" highlight icons)
  // opts.iconColor = coloured twin of opts.icon, used instead of it while the ICONS selector is on COLOR
  const iconSrc = opts && (iconStyle === "color" && opts.iconColor ? opts.iconColor : opts.icon) || null;
  // a point with "never": true (a crate that can never spawn) gets a red X over its icon
  const X_MARK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path class="o" d="M4 4L20 20M20 4L4 20"/><path class="x" d="M4 4L20 20M20 4L4 20"/></svg>';
  const sz = (opts && opts.iconSize) || 26, mkIcon = (u, z = sz, never = false) => never
    ? L.divIcon({ className: "icon-never", html: `<img src="${esc(u)}" alt="">${X_MARK}`, iconSize: [z, z], iconAnchor: [z / 2, z / 2], popupAnchor: [0, -z / 2] })
    : L.icon({ iconUrl: u, iconSize: [z, z], iconAnchor: [z / 2, z / 2], popupAnchor: [0, -z / 2] });
  const icon = iconSrc ? mkIcon(iconSrc) : null, iconH = icon && opts.iconHover && iconSrc === opts.icon ? mkIcon(opts.iconHover) : null;
  const iconBig = icon ? mkIcon(iconSrc, Math.round(sz * 1.4)) : null;
  if (iconH) new Image().src = opts.iconHover;                                     // preload so the swap does not flicker
  for (const p of points) {
    const never = !!(icon && p.extra && p.extra.never);
    const pIcon = never ? mkIcon(iconSrc, sz, true) : icon, pBig = iconBig;
    const mk = icon ? L.marker(toLL(p.x, p.y), { icon: pIcon, riseOnHover: true, keyboard: false })
                    : L.circleMarker(toLL(p.x, p.y), { radius: 5, color: C_LINE, weight: 1, fillColor: p.color || color, fillOpacity: .95 });
    const logo = p.extra && typeof p.extra.logo === "string" && /^[\w\/.-]+\.(png|svg|webp)$/.test(p.extra.logo) ? `<img class="tt-logo" src="${esc(p.extra.logo)}" alt="">` : "";   // optional image (event logos)
    const ttIcon = iconSrc && /^[\w\/.-]+\.(png|svg|webp)$/.test(iconSrc) ? `<img class="tt-icon" src="${esc(iconSrc)}" alt="">` : "";   // the layer's icon, upper right
    bindInfo(mk, `${infoHead(name, ttIcon)}${p.name || p.cls ? `<span class="tt-actor">${esc(p.name || p.cls)}</span>` : ""}${logo}${infoHtml(p, name)}<span class="tt-xyz">X ${p.x.toFixed(0)} · Y ${p.y.toFixed(0)} · Z ${p.z.toFixed(0)}</span>${shotsHtml(shotsFor(opts, p))}`, ttIcon ? "tt-has-icon" : "");
    mk._p = p; mk._base = p.color; group.addLayer(mk);
    if (icon && !never) mk.on("mouseover", () => mk.setIcon(iconH || pBig)).on("mouseout", () => mk.setIcon(pIcon));   // "never" markers are enlarged by CSS (a setIcon would rebuild their HTML and swallow the click)   // hover: own "_h" image if given, else 1.4× larger
    const key = opts && opts.linkBy, val = key ? (p[key] ?? (p.extra && p.extra[key])) : undefined;
    if (val !== undefined && val !== null) {
      const partners = points.filter(q => q !== p && (q[key] ?? (q.extra && q.extra[key])) === val);
      let links = null;
      const clear = () => { if (links) { map.removeLayer(links); links = null; } if (mk.setStyle) mk.setStyle({ weight: 1, radius: 5 }); partners.forEach(q => q._mk && q._mk.setStyle && q._mk.setStyle({ weight: 1, radius: 5 })); };
      mk.on("mouseover", () => {
        if (!partners.length) return;
        links = L.layerGroup();
        for (const q of partners) {
          const ll = [toLL(p.x, p.y), toLL(q.x, q.y)];
          links.addLayer(L.polyline(ll, { color: C_LINE, weight: 6, opacity: .75, interactive: false }));                       // dark base ...
          links.addLayer(L.polyline(ll, { color: C_LIGHT, weight: 3, opacity: 1, dashArray: "10 10", interactive: false }));   // ... with bright dashes on top = stripes
          if (q._mk && q._mk.setStyle) q._mk.setStyle({ weight: 3, radius: 7 });
        }
        if (mk.setStyle) mk.setStyle({ weight: 3, radius: 7 }); links.addTo(map); if (mk.bringToFront) mk.bringToFront(); partners.forEach(q => q._mk && q._mk.bringToFront && q._mk.bringToFront());
      });
      mk.on("mouseout", clear); group.on("remove", clear);
    }
    const box = p.extra && p.extra.box;
    if (Array.isArray(box) && box.length === 2) {              // optional "box": [width, height] in map units: area outline, only while the pointer is over the marker
      let rect = null;
      const hide = () => { if (rect) { map.removeLayer(rect); rect = null; } };
      mk.on("mouseover", () => {
        hide(); const hx = box[0] / 2, hy = box[1] / 2;
        rect = L.polygon([[-hx, -hy], [hx, -hy], [hx, hy], [-hx, hy]].map(([a, b]) => toLL(p.x + a, p.y + b)),
          { color: C_LIGHT, weight: 2, dashArray: "6 4", fillColor: p.color || color, fillOpacity: .3, interactive: false }).addTo(map);
      });
      mk.on("mouseout", hide); group.on("remove", hide);
    }
    p._mk = mk;
  }
  const L_ = { id: layers.length, name, color, points, group, on: true, user: userMode, icon: iconSrc, category: (opts && opts.category) || (userMode ? "Imported" : "Other") }; layers.push(L_); group.addTo(map); renderPanel();
}

// A chain of points drawn as a line (points are connected in file order; the chain is cut where two neighbours are further
// apart than maxGap uu, i.e. where the fence has an opening).  Dots only on points whose class matches `dots`.
// data/index.json entry: {"file":"boundary.json","name":"Boundary","type":"line","closed":true,"maxGap":9000,"dots":"Junction","color":"#2979ff"}
function addLineLayer(name, points, o) {
  const color = hex(o.color) || C_DATA, maxGap = o.maxGap ?? Infinity, dots = o.dots ? new RegExp(o.dots) : null;
  const group = L.layerGroup(), lines = [], dotMk = [];
  const n = points.length;
  let seg = [];
  const flush = () => { if (seg.length > 1) { const pl = L.polyline(seg.map(p => toLL(p.x, p.y)), { color, weight: 3, opacity: .95 }); lines.push(pl); group.addLayer(pl); } seg = []; };
  for (let i = 0; i < n; i++) {
    seg.push(points[i]);
    if (i < n - 1 && Math.hypot(points[i].x - points[i + 1].x, points[i].y - points[i + 1].y) > maxGap) flush();
  }
  flush();
  // a closed ring whose seam is not a gap: the last point connects to the first
  if (o.closed && n > 1) { const a = points[n - 1], b = points[0];
    if (Math.hypot(a.x - b.x, a.y - b.y) <= maxGap) { const pl = L.polyline([toLL(a.x, a.y), toLL(b.x, b.y)], { color, weight: 3, opacity: .95 }); lines.push(pl); group.addLayer(pl); } }
  // "dotIcon": SVG drawn instead of the dot, in the layer colour (fill="currentColor"), turned by the point's yaw
  // (UE yaw = clockwise on this north-up map). The SVG text is fetched by loadData into o._svg.
  const isz = o.dotIconSize || 22;
  const dotIcon = (p, c) => L.divIcon({ className: "rot-icon", iconSize: [isz, isz], iconAnchor: [isz / 2, isz / 2], popupAnchor: [0, -isz / 2],
    html: `<div style="width:${isz}px;height:${isz}px;color:${esc(c)};transform:rotate(${+(p.extra && p.extra.yaw) || 0}deg)">${o._svg}</div>` });
  for (const p of points) {
    if (dots && !dots.test(p.cls)) continue;
    const mk = o._svg ? L.marker(toLL(p.x, p.y), { riseOnHover: true, keyboard: false, icon: dotIcon(p, color) })
                      : L.circleMarker(toLL(p.x, p.y), { radius: 6, color: C_LIGHT, weight: 1.5, fillColor: color, fillOpacity: 1 });
    mk._p = p;
    bindInfo(mk, `${infoHead(name, "")}<span class="tt-actor">${esc(p.name)}</span><span class="tt-xyz">X ${p.x.toFixed(0)} · Y ${p.y.toFixed(0)} · Z ${p.z.toFixed(0)}</span>${shotsHtml(shotsFor(o, p))}`); dotMk.push(mk); group.addLayer(mk);
  }
  const l = { id: layers.length, name, color, points: dotMk.length ? dotMk : points, group, on: true, user: userMode, category: o.category || (userMode ? "Imported" : "Other"),
              svg: o._svg,
              recolor: c => { lines.forEach(x => x.setStyle({ color: c })); dotMk.forEach(x => x.setStyle ? x.setStyle({ fillColor: c }) : x.setIcon(dotIcon(x._p, c))); } };
  layers.push(l); group.addTo(map); renderPanel();
}

// Place names: text on the map ("type":"label" in data/index.json). Drawn in their own pane below the markers, not clickable.
function addLabelLayer(name, points, o) {
  const group = L.layerGroup();
  let color = hex(o.color) || C_LIGHT;
  const icon = p => L.divIcon({ className: "place", html: `<span style="color:${esc(color)}">${esc(p.name)}</span>`, iconSize: [0, 0] });
  const mks = points.map(p => L.marker(toLL(p.x, p.y), { pane: "labels", interactive: false, keyboard: false, icon: icon(p) }));
  mks.forEach(m => group.addLayer(m));
  // Declutter on screen only: after every zoom, each label (in file order) takes the first vertical shift whose box does not
  // overlap an already placed label; one that still overlaps is hidden. "labelOffset": [dx, dy] px in the data is the starting point. Positions stay exact.
  const STEPS = [0, -1, 1, -2, 2, -3, 3, -4, 4];
  const declutter = () => {
    if (!map.hasLayer(group)) return;
    const placed = [];
    mks.forEach((m, i) => {
      const el = m.getElement(), sp = el && el.firstChild; if (!sp) return;
      const [bx, by] = (points[i].extra && points[i].extra.labelOffset) || [0, 0];
      sp.style.margin = `${by}px 0 0 ${bx}px`;
      const r0 = sp.getBoundingClientRect(), h = r0.height + 2;
      let best = 0, bestHit = Infinity;
      for (const k of STEPS) {
        const r = { l: r0.left - 2, r: r0.right + 2, t: r0.top + k * h, b: r0.bottom + k * h };
        const hit = placed.reduce((s, q) => s + Math.max(0, Math.min(r.r, q.r) - Math.max(r.l, q.l)) * Math.max(0, Math.min(r.b, q.b) - Math.max(r.t, q.t)), 0);
        if (hit < bestHit) { best = k; bestHit = hit; } if (hit === 0) break;
      }
      sp.style.margin = `${by + best * h}px 0 0 ${bx}px`;
      sp.style.visibility = bestHit > 0 ? "hidden" : "";                  // still overlapping a label placed before it (file order wins): hide until zoomed in
      if (bestHit > 0) return;
      placed.push({ l: r0.left - 2, r: r0.right + 2, t: r0.top + best * h, b: r0.bottom + best * h });
    });
  };
  map.on("zoomend", declutter); group.on("add", () => setTimeout(declutter));
  const l = { id: layers.length, name, color, points, group, on: true, user: userMode, category: o.category || "Other",
              recolor: c => { color = c; mks.forEach((m, i) => m.setIcon(icon(points[i]))); declutter(); } };
  layers.push(l); group.addTo(map); renderPanel();
  if (document.fonts) document.fonts.ready.then(declutter);              // widths are only right once the display font has loaded
}

// Layers are grouped under static headlines by "category" (data/index.json: {"category":"Containers"}).
// Imported (dropped) files go to "Imported".
function setAll(on) { for (const l of layers) { if (l.removed || l.fixed) continue; l.on = on; on ? l.group.addTo(map) : map.removeLayer(l.group); rememberHidden(l); } renderPanel(); }
document.getElementById("showAll").onclick = () => setAll(true);
document.getElementById("hideAll").onclick = () => setAll(false);
function renderPanel() {
  const el = document.getElementById("layers"); el.innerHTML = "";
  const cats = new Map();
  for (const l of layers) { if (l.removed) continue; if (!cats.has(l.category)) cats.set(l.category, []); cats.get(l.category).push(l); }
  if (!cats.size && !loadData.busy) { el.innerHTML = '<p class="empty">No layers for this map</p>'; return; }
  for (const [cat, ls] of cats) {
    const head = document.createElement("h3"); head.className = "cat"; head.textContent = cat;
    el.appendChild(head);
    for (const l of ls) {
      const row = document.createElement("label"); row.className = "row" + (l.on ? "" : " off") + (l.user ? " user" : "") + (l.fixed ? " fixed" : "") + (l.pending ? " pending" : "");
      const nm = esc(l.name), hx = esc(l.color);
      row.innerHTML = `<input type="checkbox" ${l.on ? "checked" : ""}${l.fixed ? ' disabled tabindex="-1" aria-hidden="true"' : ""}>${l.icon ? `<img class="sw" src="${esc(l.icon)}" alt="">` : l.svg ? `<span class="sw svgsw" style="color:${hx}">${l.svg}<input type="color" value="${hx}" aria-label="Color of ${nm}"></span>` : `<input class="sw" type="color" value="${hx}" aria-label="Color of ${nm}"${l.pending ? " disabled" : ""}>`}<span class="nm" title="${nm}">${nm}</span><span class="cnt" aria-hidden="true"${l.pending ? "" : ` title="${l.points.length} points"`}>${l.pending ? "" : l.points.length}</span>${l.user ? `<button class="x" type="button" title="Remove layer" aria-label="Remove ${nm}">✕</button>` : ""}`;
      const [cb, col] = row.children;
      const x = row.querySelector(".x");      // imported layers only
      if (x) x.onclick = e => { e.preventDefault(); e.stopPropagation(); map.removeLayer(l.group); l.removed = true; renderPanel(); };
      cb.onchange = () => { l.on = cb.checked; l.on ? l.group.addTo(map) : map.removeLayer(l.group); rememberHidden(l); renderPanel(); };
      if (col.classList.contains("svgsw")) { const ci = col.querySelector("input");
        ci.oninput = () => { l.color = ci.value; col.style.color = ci.value; l.recolor(l.color); }; }
      if (col.tagName === "INPUT") col.oninput = () => { l.color = col.value; if (l.recolor) l.recolor(l.color); else l.group.eachLayer(m => m.setStyle({ fillColor: m._base || l.color })); };
      el.appendChild(row);
    }
  }
}

const NO_TILES = () => `No map tiles for ${MAPS.maps.find(m => m.id === state.map).name} yet`;
function setStatus(t) { const n = document.getElementById("status"); n.textContent = t || ""; clearTimeout(setStatus.t); if (t) setStatus.t = setTimeout(() => { n.textContent = ""; }, 9000); }
async function loadFile(file) {
  if (!CFG) { setStatus(`${NO_TILES()}, so ${file.name} can't be placed.`); return; }
  const base = file.name.replace(/\.json$/i, "");
  let json;
  try { json = JSON.parse(await file.text()); } catch (e) { setStatus(`Couldn't read ${file.name} — it isn't valid JSON`); return; }
  userMode = true;
  try {
    const pts = parseAny(json, base);
    if (!pts.length) setStatus(`Couldn't find any points in ${file.name} — expected x and y values`);
    else { addPoints(pts, base); setStatus(""); }
  }
  catch (e) { setStatus(`Couldn't read ${file.name} — expected a list of points`); }
  finally { userMode = false; }
}

function clearLayers(includeUser) {
  for (const l of layers) if (!l.removed && (includeUser || !l.user)) { map.removeLayer(l.group); l.removed = true; }
  renderPanel();
}

const notice = t => { const n = document.getElementById("notice"); n.textContent = t || ""; n.style.display = t ? "flex" : "none"; };

// data/index.json of a map: [{"file":"boundary.json","name":"Boundary","modes":["normal"]?, "type":"line"?, ...}]; no "modes" = every mode
async function loadData() {
  const run = ++loadData.run; loadData.busy = true;
  try { await loadData1(); } finally { if (run === loadData.run) { loadData.busy = false; renderPanel(); } }
}
// The panel lists every layer as soon as index.json is in (a "pending" row per entry, already toggleable); all data files
// are fetched at once and each row is swapped for the real layer as its file arrives, in index order.
async function loadData1() {
  clearLayers(false);
  if (!CFG) return;
  const gen = ++loadData.gen;
  let idx = [], failed = 0;
  try { const r = await fetch(`maps/${state.map}/data/index.json`); if (!r.ok) throw new Error(r.status); idx = await r.json(); } catch (e) { console.info("no data/index.json for", state.map); }
  if (gen !== loadData.gen) return;                         // selection changed meanwhile
  const list = idx.filter(d => !d.modes || d.modes.includes(state.mode));
  const getJson = async u => { const r = await fetch(u); if (!r.ok) throw new Error(r.status); return r.json(); };
  const getSvg = async u => { const r = await fetch(u); if (!r.ok) throw new Error(r.status); return (await r.text()).replace(/<\?xml[^>]*>/, "").replace(/<svg /, '<svg width="100%" height="100%" '); };
  // settled results ({v} or {e}), so a file that fails before its turn is not an unhandled rejection
  const jobs = list.map(d => Promise.all([getJson(`maps/${state.map}/data/${d.file}`), d.dotIcon && /\.svg$/i.test(d.dotIcon) ? getSvg(d.dotIcon) : null])
    .then(v => ({ v }), e => ({ e })));
  const pending = list.map(d => {
    const on = d.fixed ? true : d.off ? shownLayers.has(d.name) : !hiddenLayers.has(d.name);
    const l = { name: d.name, color: hex(d.color) || C_DATA, points: [], group: L.layerGroup(), on, pending: true, fixed: !!d.fixed, offByDefault: !!d.off && !d.fixed,
                icon: d.icon ? (iconStyle === "color" && d.iconColor ? d.iconColor : d.icon) : null, category: d.category || "Other" };
    layers.push(l); return l;
  });
  renderPanel();
  for (let i = 0; i < list.length; i++) {
    const d = list[i], ph = pending[i], res = await jobs[i];
    if (gen !== loadData.gen) return;
    const at = layers.indexOf(ph);
    try {
      if (res.e) throw res.e;
      const [json, svg] = res.v, pts = parseAny(json, d.name);
      if (svg) d._svg = svg;
      const n0 = layers.length;
      d.type === "line" ? addLineLayer(d.name, pts, d) : d.type === "label" ? addLabelLayer(d.name, pts, d) : d.single ? addLayer(d.name, pts, d.color, d) : addPoints(pts, d.name, d);
      const made = layers.splice(n0);
      for (const l of made) {
        if (d.fixed) { l.fixed = true; l.on = true; l.group.addTo(map); continue; }                       // always shown, no toggle
        if (d.off) l.offByDefault = true;                                                                    // "off": true = starts switched off
        // the pending row's state: switched off before / off by default, or toggled by the user while the file was loading
        l.on = l.name === ph.name ? ph.on : d.off ? shownLayers.has(l.name) : !hiddenLayers.has(l.name);
        if (!l.on) map.removeLayer(l.group);
      }
      layers.splice(at, 1, ...made);
    } catch (e) { layers.splice(at, 1); failed++; console.warn(`maps/${state.map}/data/${d.file}`, e); }
    renderPanel();
  }
  if (failed) setStatus(`${failed} layer${failed > 1 ? "s" : ""} couldn't be loaded`);
}
loadData.gen = 0; loadData.run = 0; loadData.busy = false;

async function setMap(id) {
  state.map = id;
  const gen = ++setMap.gen;
  loadData.busy = true; clearLayers(true); loadData.gen++; clearGotoPin();
  if (tileLayer) { map.removeLayer(tileLayer); tileLayer = null; }
  CFG = null; notice("");
  let cfg = null;
  try { const r = await fetch(`maps/${id}/map.json`); if (r.ok) cfg = await r.json(); } catch (e) {}
  if (gen !== setMap.gen) return;
  if (!cfg) { notice(NO_TILES()); map.setView([0, 0], 0); loadData.busy = false; renderPanel(); return; }
  CFG = cfg; const Z = cfg.maxZoom;
  map.setMinZoom(cfg.minZoom - 1); map.setMaxZoom(Z + 2);
  const bounds = L.latLngBounds(map.unproject([0, cfg.imageHeight], Z), map.unproject([cfg.imageWidth, 0], Z));
  tileLayer = L.tileLayer(`maps/${id}/tiles/{z}/{x}/{y}.${cfg.ext}${cfg.tilesVersion ? "?v=" + cfg.tilesVersion : ""}`, { tileSize: cfg.tileSize, minNativeZoom: cfg.minZoom, maxNativeZoom: Z,
    minZoom: cfg.minZoom - 1, maxZoom: Z + 2, noWrap: true, bounds, errorTileUrl: "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7" }).addTo(map);
  map.setMaxBounds(null); mapLimit = null;
  const data = loadData();           // layer list + data files load while the start view is set up
  // start view: fit the playable area (maps/<id>/boundary_polygon.json = [[X, Y], ...]; no file = the whole image) into the
  // compass box (the map area beside the menu column / above the bottom sheet), with a little air round it.
  let area = bounds;
  try {
    const r = await fetch(`maps/${id}/boundary_polygon.json`);
    if (gen !== setMap.gen) return;
    const poly = r.ok ? await r.json() : null, ring = Array.isArray(poly && poly[0] && poly[0][0]) ? poly.flat() : poly;   // tolerate [[[x,y],...]]
    const pts = Array.isArray(ring) ? ring.filter(p => Array.isArray(p) && isFinite(p[0]) && isFinite(p[1])).map(p => toLL(p[0], p[1])) : [];
    if (pts.length > 2) area = L.latLngBounds(pts);
  } catch (e) {}
  map.invalidateSize({ animate: false });
  const mr = map.getContainer().getBoundingClientRect(), cr = document.querySelector(".compass").getBoundingClientRect(), AIR = 16;
  map.fitBounds(area, { paddingTopLeft: [cr.left - mr.left + AIR, cr.top - mr.top + AIR], paddingBottomRight: [mr.right - cr.right + AIR, mr.bottom - cr.bottom + AIR], animate: false });
  mapLimit = bounds;                 // the compass centre must stay over the map image (see the moveend handler)
  await data;
}
setMap.gen = 0;

// Bottom sheet (<=700px): a toggle button at its top edge collapses it to a peek strip; the state is remembered.
// --sheet-h always equals the real sheet height, so the compass letters and the notice stay above the sheet.
(() => {
  const panel = document.getElementById("panel"), mapName = panel.querySelector("#cycMap .val");
  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "sheet-toggle"; btn.setAttribute("aria-controls", "panel");
  btn.innerHTML = '<span class="st-label"></span><span class="st-map"></span><span class="st-chev" aria-hidden="true"></span>';
  panel.insertBefore(btn, panel.firstChild);
  const label = btn.querySelector(".st-label"), mp = btn.querySelector(".st-map");
  const apply = collapsed => {
    panel.classList.toggle("collapsed", collapsed);
    btn.setAttribute("aria-expanded", String(!collapsed));
    label.textContent = collapsed ? "Show controls" : "Hide controls";
  };
  let saved = false; try { saved = localStorage.getItem("culling-sheet") === "collapsed"; } catch (e) {}
  apply(saved);
  btn.onclick = () => {
    const c = !panel.classList.contains("collapsed"); apply(c);
    try { localStorage.setItem("culling-sheet", c ? "collapsed" : "open"); } catch (e) {}
    if (map) map.invalidateSize();
  };
  const syncName = () => { mp.textContent = mapName ? mapName.textContent : ""; };
  syncName(); if (mapName) new MutationObserver(syncName).observe(mapName, { childList: true, characterData: true, subtree: true });
  if (window.ResizeObserver) new ResizeObserver(() => document.documentElement.style.setProperty("--sheet-h", panel.offsetHeight + "px")).observe(panel);
})();

// GO (X/Y fields, dev build only): a pulsing ring on the spot. It goes away after 10 s, on the next GO, or when the map changes.
let gotoPin = null, gotoPinT = 0;
function clearGotoPin() { clearTimeout(gotoPinT); if (gotoPin) { map.removeLayer(gotoPin); gotoPin = null; } }
function showGotoPin(ll) {
  clearGotoPin();
  gotoPin = L.marker(ll, { interactive: false, keyboard: false, zIndexOffset: 1000,
    icon: L.divIcon({ className: "goto-pin", html: "<i></i><i></i><b></b>", iconSize: [0, 0] }) }).addTo(map);
  gotoPinT = setTimeout(clearGotoPin, 10000);
}

function syncHash() { history.replaceState(null, "", `#${state.map}/${state.mode}`); localStorage.setItem("culling-map", `${state.map}/${state.mode}`); }

(async function main() {
  try { const r = await fetch("maps.json"); if (!r.ok) throw new Error(r.status); MAPS = await r.json(); if (!MAPS.maps.length || !MAPS.modes.length) throw new Error("empty"); }
  catch (e) { notice("Couldn't load the map list (maps.json)"); console.error("maps.json", e); return; }
  const [hm, hmode] = (location.hash.slice(1) || localStorage.getItem("culling-map") || "").split("/");
  state.map = MAPS.maps.some(m => m.id === hm) ? hm : MAPS.maps[0].id;
  state.mode = MAPS.modes.some(m => m.id === hmode) ? hmode : MAPS.modes[0].id;
  const selMap = document.getElementById("selMap"), selMode = document.getElementById("selMode");
  selMap.innerHTML = MAPS.maps.map(m => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join(""); selMap.value = state.map;
  selMode.innerHTML = MAPS.modes.map(m => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join(""); selMode.value = state.mode;
  map = L.map("map", { crs: L.CRS.Simple, minZoom: -1, maxZoom: 9, zoomSnap: 0.25, zoomDelta: 0.5, wheelPxPerZoomLevel: 90,
                       attributionControl: false, preferCanvas: true });
  map.setView([0, 0], 0);
  // The compass box (map area beside the menu / above the phone sheet) is narrower than the map container, so its centre is
  // not the container centre. Zoom buttons, +/- keys and setZoom zoom round the compass centre (mouse wheel / pinch keep their own
  // point), and instead of Leaflet's maxBounds (which centres a small map in the whole container) the point under the
  // compass centre is kept on the map image (mapLimit), bouncing back after a drag.
  const compassPt = () => { const mr = map.getContainer().getBoundingClientRect(), cr = document.querySelector(".compass").getBoundingClientRect();
                            return L.point((cr.left + cr.right) / 2 - mr.left, (cr.top + cr.bottom) / 2 - mr.top); };
  map.setZoom = function (z, o) { return this._loaded ? this.setZoomAround(compassPt(), z, o) : L.Map.prototype.setZoom.call(this, z, o); };  // zoomIn/zoomOut/keys use it
  map.on("moveend", () => {
    if (!mapLimit || map._keepingInside) return;
    const cp = compassPt(), ll = map.containerPointToLatLng(cp);
    const cl = L.latLng(Math.min(Math.max(ll.lat, mapLimit.getSouth()), mapLimit.getNorth()), Math.min(Math.max(ll.lng, mapLimit.getWest()), mapLimit.getEast()));
    if (cl.equals(ll)) return;
    map._keepingInside = true; map.panBy(map.latLngToContainerPoint(cl).subtract(cp)); map.once("moveend", () => { map._keepingInside = false; });
  });
  map.on("popupopen", panIntoView);
  map.createPane("labels").style.zIndex = 625;                 // above markers (600), below tooltips (650); labels ignore the mouse
  map.getPane("labels").style.pointerEvents = "none";
  // world (X, Y) <-> pixel at maxZoom: map.json "affine" [a,b,c,d,e,f]: px = aX + bY + c, py = dX + eY + f
  // (older map.json without it: px = (Y - originY) * k, py = (originX - X) * k)
  const aff = () => CFG.affine || [0, CFG.pixelsPerUnit, -CFG.pixelsPerUnit * CFG.originY, -CFG.pixelsPerUnit, 0, CFG.pixelsPerUnit * CFG.originX];
  toLL = (X, Y) => { const a = aff(); return map.unproject([a[0] * X + a[1] * Y + a[2], a[3] * X + a[4] * Y + a[5]], CFG.maxZoom); };
  fromLL = ll => { const a = aff(), p = map.project(ll, CFG.maxZoom), u = p.x - a[2], v = p.y - a[5], det = a[0] * a[4] - a[1] * a[3];
                   return { x: (a[4] * u - a[1] * v) / det, y: (a[0] * v - a[3] * u) / det }; };
  window.gameToLatLng = toLL; window.latLngToGame = fromLL;      // handy in the console
  // coordinate box: follows the mouse; without a mouse (touch / no mousemove yet) it shows the centre of the visible map area.
  // It is a button: click / tap copies the shown coordinates (right click on the map copies the clicked spot).
  let copyHold = 0, copyT = 0;                    // copyHold keeps the confirmation visible although the mouse moves
  let mouseSeen = false, curG = null;
  const coarse = matchMedia("(pointer: coarse)"), coordsVal = document.getElementById("coordsVal"), coordsStatus = document.getElementById("coordsStatus");
  const showG = g => { curG = g; if (Date.now() < copyHold) return; coordsVal.textContent = `X ${g.x.toFixed(0)} / Y ${g.y.toFixed(0)}`; };
  map.on("mousemove", e => { mouseSeen = true; if (!CFG) return; showG(fromLL(e.latlng)); });
  map.on("move", () => { if (!CFG || (mouseSeen && !coarse.matches)) return; showG(fromLL(map.containerPointToLatLng(compassPt()))); });
  const copyG = g => {
    const txt = `${g.x.toFixed(0)}, ${g.y.toFixed(0)}`;
    const done = ok => { copyHold = Date.now() + 1200; coordsVal.textContent = ok ? `COPIED ${txt}` : `COPY FAILED`; coordsStatus.textContent = ok ? `Copied ${txt}` : "Copy failed";
      clearTimeout(copyT); copyT = setTimeout(() => { copyHold = 0; coordsStatus.textContent = ""; showG(curG || g); }, 1200); };
    if (navigator.clipboard) navigator.clipboard.writeText(txt).then(() => done(true), () => done(false)); else done(false);
  };
  map.on("contextmenu", e => {
    if (e.originalEvent) e.originalEvent.preventDefault();
    if (!CFG) return;
    copyG(fromLL(e.latlng));
  });
  const credits = document.getElementById("credits");                               // credits dialog: Esc closes it (native), so does the close button or a click on the backdrop
  document.getElementById("creditsBtn").onclick = () => credits.showModal();
  document.getElementById("creditsClose").onclick = () => credits.close();
  credits.addEventListener("click", e => { if (e.target === credits) credits.close(); });
  // NEWS dialog: news.json = the commit history, newest first (tools/build_news.py). Opens by itself while the newest entry is
  // unread (localStorage "culling-news-seen" = hash of the newest entry seen); opening it marks everything read.
  // Entries newer than the last seen one get an accent bullet. No news.json (or an empty one) = no button.
  (async () => {
    let news = [];
    try { const r = await fetch("news.json"); if (r.ok) news = await r.json(); } catch (e) {}
    if (!Array.isArray(news) || !news.length) return;
    const dlg = document.getElementById("news"), btn = document.getElementById("newsBtn"), list = dlg.querySelector(".news-list");
    const seen = localStorage.getItem("culling-news-seen"), newest = news[0].hash;
    const nNew = news.findIndex(n => n.hash === seen);                       // entries before the seen one are new; not found = all new
    const byDate = new Map();
    news.forEach((n, i) => { if (!byDate.has(n.date)) byDate.set(n.date, []); byDate.get(n.date).push({ ...n, isNew: nNew < 0 || i < nNew }); });
    const fmt = d => { const t = new Date(d + "T00:00:00"); return isNaN(t) ? d : t.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }).toUpperCase(); };
    list.innerHTML = [...byDate].map(([d, ns]) => `<h3>${esc(fmt(d))}</h3><ul>${ns.map(n => `<li${n.isNew ? ' class="new"' : ""}>${esc(n.text)}</li>`).join("")}</ul>`).join("");
    const open = () => { dlg.showModal(); localStorage.setItem("culling-news-seen", newest); btn.classList.remove("unread"); };
    btn.onclick = open;
    document.getElementById("newsClose").onclick = () => dlg.close();
    dlg.addEventListener("click", e => { if (e.target === dlg) dlg.close(); });
    btn.hidden = false;
    if (seen !== newest) { btn.classList.add("unread"); if (!document.querySelector("dialog[open]")) open(); }
  })();
  document.getElementById("coordsBtn").onclick = () => { if (CFG && curG) copyG(curG); };
  if (!PRODUCTION) document.getElementById("gotoForm").onsubmit = e => { e.preventDefault();
    const x = +gx.value, y = +gy.value, okX = gx.value.trim() !== "" && !isNaN(x), okY = gy.value.trim() !== "" && !isNaN(y), err = document.getElementById("gotoErr");
    gx.setAttribute("aria-invalid", !okX); gy.setAttribute("aria-invalid", !okY);
    err.textContent = !(okX && okY) ? "Enter X and Y as numbers, like -12000" : !CFG ? `${NO_TILES()}, so there's nowhere to go` : "";
    if (CFG && okX && okY) { map.setView(toLL(x, y), CFG.maxZoom); showGotoPin(toLL(x, y)); } };
  const drop = document.getElementById("drop");
  if (PRODUCTION) document.querySelectorAll("[data-dev]").forEach(el => el.remove());
  else {
    document.getElementById("file").onchange = e => { [...e.target.files].forEach(loadFile); e.target.value = ""; };
    addEventListener("dragover", e => { e.preventDefault(); drop.style.display = "flex"; });
    addEventListener("dragleave", e => { if (!e.relatedTarget) drop.style.display = "none"; });
    addEventListener("drop", e => { e.preventDefault(); drop.style.display = "none"; [...e.dataTransfer.files].forEach(loadFile); });
  }
  selMap.onchange = () => { state.map = selMap.value; syncHash(); setMap(selMap.value); };
  selMode.onchange = () => { state.mode = selMode.value; syncHash(); loadData(); };
  const selIcons = document.getElementById("selIcons"); selIcons.value = iconStyle;
  selIcons.onchange = () => { iconStyle = selIcons.value; localStorage.setItem("culling-icons", iconStyle); loadData(); };   // redraw the layers with the other icon set
  // settings-style ❮ value ❯ cyclers drive the (hidden) selects
  for (const [cid, sel] of [["cycMap", selMap], ["cycMode", selMode], ["cycIcons", selIcons]]) {
    const box = document.getElementById(cid), val = box.querySelector(".val");
    const show = () => { val.textContent = sel.options[sel.selectedIndex].text.toUpperCase(); };
    box.querySelectorAll("button").forEach(b => b.onclick = () => {
      const n = sel.options.length; sel.selectedIndex = (sel.selectedIndex + +b.dataset.d + n) % n; show(); sel.dispatchEvent(new Event("change")); });
    show();
  }
  document.querySelectorAll("#panel .val").forEach(v => v.setAttribute("aria-live", "polite"));   // only after the first render, so it is not announced on load
  syncHash(); await setMap(state.map);
})();
