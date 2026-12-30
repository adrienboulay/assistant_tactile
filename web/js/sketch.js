// Onglet « Croquis ».
//  - Mode Image  : dessin sur le téléphone, envoyé au PC comme image (copie ou collage).
//  - Mode Direct : le téléphone devient un stylet pour l'app du PC (Word, OneNote, Paint…) :
//    chaque trait est envoyé en continu dans la « zone de dessin » placée au curseur du PC.
//    Outils : Stylo, Surligneur (Word/OneNote : surligne le texte), Entourer (efface).
//    Bouton Dessin ↔ Navigation : la toile devient un trackpad pour se déplacer dans le document.
// Dans les deux modes, « Entourer » efface les traits entourés.
import { getBaseUrl, getToken, isConnected, on, send } from "./connection.js";
import { attachScrollStrip, attachTrackpad } from "./pad.js";
import { $, el, haptic, toast } from "./ui.js";

const COLORS = ["#111111", "#1f5fd6", "#d62828", "#2a9d4b"];
const WIDTHS = [2, 5, 10];
const EXPORT_SCALE = 2;   // résolution de l'image envoyée (×2 = net sur écran HiDPI)
const EXPORT_MARGIN = 16; // px autour du dessin
const ZONE_SIZES = [["s", "P"], ["m", "M"], ["l", "G"]]; // petite, moyenne, grande
const MAX_BATCH = 64;
const MAX_ERASE_POINTS = 2000;

let canvas, ctx;
let cacheCanvas, cacheCtx, cacheDirty = true;
const BG_MODES = [["blank", "Uni"], ["lined", "Lignes"], ["grid", "Grille"]];
let bgMode = "blank";
// Un calque par mode : on retrouve son dessin en revenant au mode.
const layers = { image: { strokes: [], undo: [] }, direct: { strokes: [], undo: [] } };
let mode = "image";
let color = COLORS[0];
let width = WIDTHS[1];
let eraser = false;          // gomme blanche (mode Image)
let imageTool = "draw";      // "draw" | "lasso"
let directTool = "pen";      // "pen" | "highlight" | "lasso"
let navigating = false;      // mode Direct : la toile sert de trackpad
let zoneSize = "m";
let zoneReady = false;       // zone de dessin placée sur le PC ?
let current = null;          // trait en cours { id, stroke }
let lasso = null;            // boucle « Entourer » en cours { id, points }
let penSeen = false;         // dès qu'un stylet est utilisé, le doigt/la paume ne dessinent plus
let pending = [];            // points du trait direct en attente d'envoi
let flushScheduled = false;

try {
  mode = localStorage.getItem("at.sketch.mode") || "image";
  zoneSize = localStorage.getItem("at.sketch.zone") || "m";
  bgMode = localStorage.getItem("at.sketch.bg") || "blank";
} catch (_) {}
const layer = () => layers[mode];
const activeTool = () => (mode === "image" ? imageTool : directTool);
function persist() {
  try {
    localStorage.setItem("at.sketch.mode", mode);
    localStorage.setItem("at.sketch.zone", zoneSize);
    localStorage.setItem("at.sketch.bg", bgMode);
  } catch (_) {}
}

/* ---------- Rendu ---------- */
function segmentWidth(stroke, p) {
  if (stroke.kind === "highlight") return 18;
  const base = stroke.eraser ? stroke.width * 3 : stroke.width;
  return base * (0.4 + p * 1.2); // pression 0..1 (0.5 pour un doigt)
}

function strokeColor(stroke) {
  if (stroke.kind === "highlight") return "rgba(255, 214, 0, 0.45)";
  return stroke.eraser ? "#ffffff" : stroke.color;
}

function drawSegment(c, stroke, a, b, scale = 1, ox = 0, oy = 0) {
  c.strokeStyle = strokeColor(stroke);
  c.lineCap = stroke.kind === "highlight" ? "butt" : "round";
  c.lineJoin = "round";
  c.lineWidth = segmentWidth(stroke, b.p) * scale;
  c.beginPath();
  c.moveTo((a.x - ox) * scale, (a.y - oy) * scale);
  c.lineTo((b.x - ox) * scale, (b.y - oy) * scale);
  c.stroke();
}

function drawStroke(c, stroke, scale = 1, ox = 0, oy = 0) {
  const pts = stroke.points;
  if (stroke.kind === "highlight" && pts.length > 1) {
    // Un seul tracé : pas de surépaisseur aux jonctions du surligneur translucide.
    c.strokeStyle = strokeColor(stroke);
    c.lineWidth = segmentWidth(stroke) * scale;
    c.lineCap = "butt";
    c.lineJoin = "round";
    c.beginPath();
    pts.forEach((p, i) => (i ? c.lineTo : c.moveTo).call(c, (p.x - ox) * scale, (p.y - oy) * scale));
    c.stroke();
    return;
  }
  if (pts.length === 1) {
    drawSegment(c, stroke, pts[0], { ...pts[0], x: pts[0].x + 0.01 }, scale, ox, oy);
    return;
  }
  for (let i = 1; i < pts.length; i++) drawSegment(c, stroke, pts[i - 1], pts[i], scale, ox, oy);
}

function drawLasso() {
  if (!lasso || lasso.points.length < 2) return;
  ctx.save();
  ctx.setLineDash([6, 5]);
  ctx.strokeStyle = "#2f6fe4";
  ctx.lineWidth = 2;
  ctx.fillStyle = "rgba(47, 111, 228, 0.08)";
  ctx.beginPath();
  lasso.points.forEach((p, i) => (i ? ctx.lineTo(p.x, p.y) : ctx.moveTo(p.x, p.y)));
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
  ctx.restore();
}

function drawBackground(c, cssW, cssH) {
  c.fillStyle = "#ffffff";
  c.fillRect(0, 0, cssW, cssH);
  if (bgMode === "blank") return;
  c.save();
  c.strokeStyle = "rgba(47, 111, 228, 0.14)";
  c.lineWidth = 1;
  const step = 28;
  c.beginPath();
  for (let y = step; y < cssH; y += step) { c.moveTo(0, y + 0.5); c.lineTo(cssW, y + 0.5); }
  if (bgMode === "grid") {
    for (let x = step; x < cssW; x += step) { c.moveTo(x + 0.5, 0); c.lineTo(x + 0.5, cssH); }
  }
  c.stroke();
  c.restore();
}

function rebuildCache() {
  if (!cacheCanvas) { cacheCanvas = document.createElement("canvas"); cacheCtx = cacheCanvas.getContext("2d"); }
  if (cacheCanvas.width !== canvas.width || cacheCanvas.height !== canvas.height) {
    cacheCanvas.width = canvas.width;
    cacheCanvas.height = canvas.height;
  }
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.width / dpr, cssH = canvas.height / dpr;
  cacheCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
  drawBackground(cacheCtx, cssW, cssH);
  const committed = current ? layer().strokes.slice(0, -1) : layer().strokes;
  for (const s of committed) drawStroke(cacheCtx, s);
  cacheDirty = false;
}

function redraw() {
  if (!canvas.width || !canvas.height) return;
  const dpr = window.devicePixelRatio || 1;
  if (cacheDirty) rebuildCache();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(cacheCanvas, 0, 0);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  if (current) drawStroke(ctx, current.stroke);
  drawLasso();
  $("#sketch-hint").hidden = layer().strokes.length > 0 || !!lasso;
}

function resize() {
  const rect = canvas.getBoundingClientRect();
  if (!rect.width || !rect.height) return; // onglet masqué
  const dpr = window.devicePixelRatio || 1;
  const w = Math.round(rect.width * dpr), h = Math.round(rect.height * dpr);
  if (w === canvas.width && h === canvas.height) { redraw(); return; }
  canvas.width = w;
  canvas.height = h;
  cacheDirty = true;
  zoneReady = false; // proportions changées : la zone du PC sera recalculée au prochain trait
  redraw();
}

/* ---------- Mode Direct : envoi des traits au PC ---------- */
function norm(p) {
  const r = canvas.getBoundingClientRect();
  return [Math.min(1, Math.max(0, p.x / r.width)), Math.min(1, Math.max(0, p.y / r.height))];
}
const round4 = (v) => Math.round(v * 10000) / 10000;

function placeZone() {
  const r = canvas.getBoundingClientRect();
  if (!r.width || !r.height) return;
  send({ t: "ink_zone", size: zoneSize, aspect: r.width / r.height });
  zoneReady = true;
}

function flushPoints() {
  flushScheduled = false;
  while (pending.length) {
    send({ t: "ink_move", pts: pending.splice(0, MAX_BATCH) });
  }
}

function queuePoint(p) {
  const [x, y] = norm(p);
  pending.push([round4(x), round4(y), Math.round(p.p * 100) / 100]);
  if (!flushScheduled) { flushScheduled = true; requestAnimationFrame(flushPoints); }
}

function directDown(p) {
  if (!isConnected()) { toast("Pas connecté au PC"); return false; }
  if (!zoneReady) placeZone();
  send({ t: "ink_tool", tool: directTool === "highlight" ? "highlight" : "pen" });
  const [x, y] = norm(p);
  send({ t: "ink_down", x: round4(x), y: round4(y), p: p.p });
  return true;
}

function directUp() {
  flushPoints();
  send({ t: "ink_up" });
}

/* ---------- Saisie ---------- */
function point(e) {
  const rect = canvas.getBoundingClientRect();
  const p = e.pointerType === "pen" && e.pressure > 0 ? e.pressure : 0.5;
  return { x: e.clientX - rect.left, y: e.clientY - rect.top, p };
}

function initDrawing() {
  canvas.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    if (e.pointerType === "pen") penSeen = true;
    if (current || lasso || (penSeen && e.pointerType === "touch")) return;
    try { canvas.setPointerCapture(e.pointerId); } catch (_) { /* capture facultative */ }
    const pt = point(e);
    if (activeTool() === "lasso") {
      lasso = { id: e.pointerId, points: [pt] };
      redraw();
      return;
    }
    let stroke;
    if (mode === "direct") {
      if (!directDown(pt)) return;
      stroke = { kind: directTool, color: "#1f5fd6", width: 4, points: [pt] };
    } else {
      stroke = { kind: "pen", color, width, eraser, points: [pt] };
    }
    current = { id: e.pointerId, stroke };
    layer().strokes.push(stroke);
    drawStroke(ctx, stroke);
    $("#sketch-hint").hidden = true;
  });

  canvas.addEventListener("pointermove", (e) => {
    const target = current || lasso;
    if (!target || e.pointerId !== target.id) return;
    e.preventDefault();
    const events = e.getCoalescedEvents ? e.getCoalescedEvents() : [e];
    for (const ev of events.length ? events : [e]) {
      const pt = point(ev);
      if (lasso) {
        lasso.points.push(pt);
        continue;
      }
      const pts = current.stroke.points;
      const last = pts[pts.length - 1];
      if (Math.hypot(pt.x - last.x, pt.y - last.y) < 0.8) continue;
      pts.push(pt);
      if (current.stroke.kind === "highlight") redraw();
      else drawSegment(ctx, current.stroke, last, pt);
      if (mode === "direct") queuePoint(pt);
    }
    if (lasso) redraw();
  });

  const end = (e) => {
    if (lasso && e.pointerId === lasso.id) { finishLasso(); return; }
    if (!current || e.pointerId !== current.id) return;
    if (mode === "direct") directUp();
    // Fige le trait terminé dans le tampon hors-écran (évite de tout redessiner).
    if (!cacheDirty && cacheCtx) {
      const dpr = window.devicePixelRatio || 1;
      cacheCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
      drawStroke(cacheCtx, current.stroke);
    } else {
      cacheDirty = true;
    }
    layer().undo.push({ type: "stroke" });
    current = null;
  };
  canvas.addEventListener("pointerup", end);
  canvas.addEventListener("pointercancel", end);
}

/** Relève le stylet du PC si un trait direct est en cours (changement d'outil, d'onglet…). */
function abortStroke() {
  if (current && mode === "direct") directUp();
  current = null;
  lasso = null;
}

/* ---------- Entourer pour effacer ---------- */
function insidePolygon(pt, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const a = poly[i], b = poly[j];
    if ((a.y > pt.y) !== (b.y > pt.y) && pt.x < ((b.x - a.x) * (pt.y - a.y)) / (b.y - a.y) + a.x) inside = !inside;
  }
  return inside;
}

/** Traits dont au moins la moitié des points sont dans la boucle. */
export function strokesInside(strokes, poly) {
  return strokes.filter((s) => {
    const n = s.points.filter((p) => insidePolygon(p, poly)).length;
    return n > 0 && n >= s.points.length / 2;
  });
}

function sample(points, max) {
  if (points.length <= max) return points;
  const step = points.length / max;
  return Array.from({ length: max }, (_, i) => points[Math.floor(i * step)]);
}

function finishLasso() {
  const poly = lasso.points;
  lasso = null;
  if (poly.length < 3) { redraw(); return; }
  const lay = layer();
  const hit = strokesInside(lay.strokes, poly);
  if (!hit.length) { toast("Aucun trait entouré", 1000); redraw(); return; }

  if (mode === "direct") {
    const inks = hit.filter((s) => s.kind !== "highlight");
    if (hit.length > inks.length) toast("Surlignage : utilise Annuler pour l'enlever", 2200);
    if (inks.length && isConnected()) {
      for (let i = 0; i < inks.length; i += 50) {
        send({ t: "ink_erase", strokes: inks.slice(i, i + 50).map((s) => sample(s.points, MAX_ERASE_POINTS).map((p) => norm(p).map(round4))) });
      }
    }
    const gone = new Set(inks);
    lay.strokes = lay.strokes.filter((s) => !gone.has(s));
  } else {
    lay.undo.push({ type: "clear", prev: lay.strokes });
    const gone = new Set(hit);
    lay.strokes = lay.strokes.filter((s) => !gone.has(s));
  }
  haptic(20);
  cacheDirty = true;
  redraw();
}

/* ---------- Outils ---------- */
function renderTools() {
  const direct = mode === "direct";
  document.querySelectorAll("[data-sketch-mode]").forEach((b) => b.classList.toggle("active", b.dataset.sketchMode === mode));
  $("#sketch-tools-image").hidden = direct;
  $("#sketch-actions-image").hidden = direct;
  $("#sketch-tools-direct").hidden = !direct;
  $("#sketch-actions-direct").hidden = !direct;
  document.querySelectorAll("[data-color]").forEach((b) =>
    b.classList.toggle("active", !eraser && imageTool === "draw" && b.dataset.color === color));
  document.querySelectorAll("[data-width]").forEach((b) => b.classList.toggle("active", +b.dataset.width === width));
  $("#sketch-eraser").classList.toggle("active", eraser && imageTool === "draw");
  $("#sketch-lasso-img").classList.toggle("active", imageTool === "lasso");
  document.querySelectorAll("[data-direct-tool]").forEach((b) => b.classList.toggle("active", b.dataset.directTool === directTool));
  $("#sketch-size").textContent = `Taille ${ZONE_SIZES.find(([k]) => k === zoneSize)[1]}`;
  const bgBtn = $("#sketch-bg");
  if (bgBtn) bgBtn.textContent = BG_MODES.find(([k]) => k === bgMode)?.[1] || "Uni";
  const nav = direct && navigating;
  $("#sketch-nav").hidden = !nav;
  $("#sketch-scroll").hidden = !direct;            // barre de défilement du document
  $("#sketch-cursor").hidden = !direct || nav;     // « + » = position du curseur du PC
  $("#sketch-area").classList.toggle("direct", direct);
  const toggle = $("#sketch-nav-toggle");
  toggle.textContent = navigating ? "✍ Revenir au dessin" : "✋ Navigation";
  toggle.classList.toggle("nav-on", navigating);
  $("#sketch-hint").textContent = direct
    ? "Le + au centre = le curseur du PC. Pour déplacer la zone : ✋ Navigation, place le curseur, puis reviens au dessin. Barre de droite : faire défiler. Téléphone à l'horizontale = zone plus large"
    : "Dessine au doigt ou au stylet";
}

function setMode(m) {
  if (m === mode) return;
  abortStroke();
  mode = m;
  navigating = false;
  cacheDirty = true;
  persist();
  renderTools();
  redraw();
}

function undo() {
  const lay = layer();
  if (mode === "direct") {
    // Annule dans l'app du PC (dernier trait ou surlignage), et retire l'aperçu.
    if (!isConnected()) { toast("Pas connecté au PC"); return; }
    send({ t: "shortcut", name: "undo" });
    lay.strokes.pop();
    cacheDirty = true;
    redraw();
    haptic();
    return;
  }
  const last = lay.undo.pop();
  if (!last) { toast("Rien à annuler", 900); return; }
  if (last.type === "stroke") lay.strokes.pop();
  else if (last.type === "clear") lay.strokes = last.prev;
  cacheDirty = true;
  redraw();
}

function clear() {
  const lay = layer();
  if (!lay.strokes.length) return;
  if (mode === "image") {
    lay.undo.push({ type: "clear", prev: lay.strokes });
    toast("Effacé (Annuler pour revenir)", 1200);
  } else {
    toast("Aperçu vidé (le dessin reste sur le PC)", 1500);
  }
  lay.strokes = [];
  cacheDirty = true;
  redraw();
}

function initTools() {
  const palette = $("#sketch-colors");
  palette.replaceChildren(
    ...COLORS.map((c) => {
      const b = el("button", "swatch");
      b.dataset.color = c;
      b.style.background = c;
      b.setAttribute("aria-label", `Couleur ${c}`);
      return b;
    })
  );
  palette.addEventListener("click", (e) => {
    const b = e.target.closest("[data-color]");
    if (!b) return;
    color = b.dataset.color;
    eraser = false;
    imageTool = "draw";
    renderTools();
  });
  const widths = $("#sketch-widths");
  widths.replaceChildren(
    ...WIDTHS.map((w) => {
      const b = el("button", "width-btn");
      b.dataset.width = w;
      b.setAttribute("aria-label", `Épaisseur ${w}`);
      const dot = el("span", "width-dot");
      dot.style.width = dot.style.height = `${Math.max(4, w * 1.6)}px`;
      b.append(dot);
      return b;
    })
  );
  widths.addEventListener("click", (e) => {
    const b = e.target.closest("[data-width]");
    if (b) { width = +b.dataset.width; imageTool = "draw"; renderTools(); }
  });
  $("#sketch-eraser").addEventListener("click", () => { eraser = !eraser; imageTool = "draw"; renderTools(); });
  $("#sketch-lasso-img").addEventListener("click", () => { imageTool = imageTool === "lasso" ? "draw" : "lasso"; renderTools(); });
  const bgBtn = $("#sketch-bg");
  if (bgBtn) {
    bgBtn.addEventListener("click", () => {
      const i = BG_MODES.findIndex(([k]) => k === bgMode);
      bgMode = BG_MODES[(i + 1) % BG_MODES.length][0];
      persist();
      cacheDirty = true;
      renderTools();
      redraw();
    });
  }
  document.querySelectorAll("[data-sketch-mode]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.sketchMode)));
  document.querySelectorAll("[data-direct-tool]").forEach((b) => b.addEventListener("click", () => {
    abortStroke();
    directTool = b.dataset.directTool;
    navigating = false;
    renderTools();
  }));
  $("#sketch-zone").addEventListener("click", () => {
    if (!isConnected()) { toast("Pas connecté au PC"); return; }
    placeZone();
    haptic();
  });
  $("#sketch-size").addEventListener("click", () => {
    const i = ZONE_SIZES.findIndex(([k]) => k === zoneSize);
    zoneSize = ZONE_SIZES[(i + 1) % ZONE_SIZES.length][0];
    persist();
    renderTools();
    if (isConnected()) placeZone();
  });
  $("#sketch-nav-toggle").addEventListener("click", () => {
    abortStroke();
    navigating = !navigating;
    haptic();
    renderTools();
    // Retour au dessin : la zone se recentre sur le curseur, déplacé pendant la Navigation.
    if (!navigating && isConnected()) placeZone();
  });
  $("#sketch-undo").addEventListener("click", undo);
  $("#sketch-undo-direct").addEventListener("click", undo);
  $("#sketch-clear").addEventListener("click", clear);
  $("#sketch-clear-direct").addEventListener("click", clear);
  $("#sketch-copy").addEventListener("click", () => sendImage("copy"));
  $("#sketch-paste").addEventListener("click", () => sendImage("paste"));
  initAiDialog();
  renderTools();
}

/* ---------- Réponses du PC (mode Direct) ---------- */
function confirmApp(app) {
  const dlg = $("#ink-confirm");
  if (!dlg) return;
  $("#ink-confirm-text").textContent = `« ${app} » n'est pas une application de dessin reconnue. Dessiner quand même dedans ?`;
  dlg.returnValue = "";
  dlg.showModal();
}

function initPcReplies() {
  const dlg = $("#ink-confirm");
  if (dlg) {
    dlg.addEventListener("close", () => {
      if (dlg.returnValue === "allow") {
        send({ t: "ink_allow" });
        toast("Autorisé : redessine ton trait", 1500);
      }
    });
  }
  on("ink_zone", (msg) => {
    toast(`Zone placée au curseur (${msg.app})`, 1300);
    if (!msg.allowed) confirmApp(msg.app);
  });
  on("ink_refused", (msg) => {
    layer().strokes.pop();
    cacheDirty = true;
    redraw();
    confirmApp(msg.app);
  });
  on("ink_need_zone", () => {
    zoneReady = false;
    toast("Touche 📍 Zone ici pour placer la zone de dessin", 2000);
  });
  on("open", () => { zoneReady = false; });
}

/* ---------- Export (mode Image) ---------- */
function bounds(strokes) {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  for (const s of strokes) {
    if (s.eraser) continue;
    for (const p of s.points) {
      const r = segmentWidth(s, p.p) / 2;
      minX = Math.min(minX, p.x - r); minY = Math.min(minY, p.y - r);
      maxX = Math.max(maxX, p.x + r); maxY = Math.max(maxY, p.y + r);
    }
  }
  if (minX === Infinity) return null;
  return {
    x: minX - EXPORT_MARGIN, y: minY - EXPORT_MARGIN,
    w: maxX - minX + 2 * EXPORT_MARGIN, h: maxY - minY + 2 * EXPORT_MARGIN,
  };
}

/** Rendu recadré sur le dessin (mode Image), fond blanc, en PNG. Réutilisable par l'Étape 4 (IA). */
export function exportPng() {
  const strokes = layers.image.strokes;
  const b = bounds(strokes);
  if (!b) return Promise.resolve(null);
  const out = document.createElement("canvas");
  out.width = Math.ceil(b.w * EXPORT_SCALE);
  out.height = Math.ceil(b.h * EXPORT_SCALE);
  const c = out.getContext("2d");
  c.fillStyle = "#ffffff";
  c.fillRect(0, 0, out.width, out.height);
  for (const s of strokes) drawStroke(c, s, EXPORT_SCALE, b.x, b.y);
  return new Promise((resolve) => out.toBlob(resolve, "image/png"));
}

let sending = false;
async function sendImage(sendMode) {
  if (sending) return;
  const blob = await exportPng();
  if (!blob) { toast("Dessine d'abord quelque chose", 1200); return; }
  sending = true;
  haptic();
  try {
    const res = await fetch(`${getBaseUrl()}/api/image?mode=${sendMode}`, {
      method: "POST",
      headers: { "Content-Type": "image/png", "X-Token": getToken() },
      body: blob,
    });
    const data = await res.json().catch(() => ({}));
    if (res.ok && data.ok) toast(sendMode === "paste" ? "Image collée au curseur du PC" : "Image copiée sur le PC (Ctrl+V pour coller)", 1800);
    else toast(data.error || `Échec de l'envoi (${res.status})`, 2500);
  } catch (_) {
    toast("PC injoignable", 2000);
  } finally {
    sending = false;
  }
}

function initAiDialog() {
  const openBtn = $("#sketch-ai");
  const dlg = $("#ai-dialog");
  if (!openBtn || !dlg) return;
  const out = $("#ai-result-text");
  const row = $("#ai-insert-row");
  const btnPrimary = $("#ai-insert-primary");
  const btnAlt = $("#ai-insert-alt");
  const btnCopy = $("#ai-copy-result");
  let primaryText = "", altText = "";

  openBtn.addEventListener("click", () => {
    if (!layers.image.strokes.length) { toast("Dessine d'abord quelque chose", 1200); return; }
    out.textContent = "Choisis un mode pour analyser ton croquis.";
    row.hidden = true;
    dlg.showModal();
  });

  async function run(aiMode) {
    const blob = await exportPng();
    if (!blob) return;
    out.textContent = "Analyse en cours…";
    row.hidden = true;
    try {
      const res = await fetch(`${getBaseUrl()}/api/ai/transcribe?mode=${aiMode}`, {
        method: "POST",
        headers: { "Content-Type": "image/png", "X-Token": getToken() },
        body: blob,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok || !data.ok) {
        out.textContent = data.error || `Erreur (${res.status})`;
        return;
      }
      const r = data.result || {};
      if (aiMode === "diagram") {
        primaryText = r.mermaid || r.svg || r.summary || "";
        altText = r.svg && r.svg !== primaryText ? r.svg : (r.summary || "");
        btnPrimary.textContent = r.mermaid ? "Insérer Mermaid" : "Insérer";
        btnAlt.textContent = r.svg && r.svg !== primaryText ? "Insérer SVG" : "Insérer résumé";
      } else {
        primaryText = r.latex || r.unicode || r.text || "";
        altText = r.unicode && r.unicode !== primaryText ? r.unicode : (r.text || "");
        btnPrimary.textContent = r.latex ? "Insérer LaTeX" : "Insérer";
        btnAlt.textContent = r.unicode && r.unicode !== primaryText ? "Insérer Unicode" : "Insérer texte";
      }
      out.textContent = primaryText || JSON.stringify(r);
      btnAlt.hidden = !altText || altText === primaryText;
      row.hidden = !primaryText;
    } catch (_) {
      out.textContent = "PC injoignable";
    }
  }

  $("#ai-run-math")?.addEventListener("click", () => run("math"));
  $("#ai-run-diagram")?.addEventListener("click", () => run("diagram"));
  btnPrimary?.addEventListener("click", () => {
    if (!primaryText) return;
    send({ t: "insert", text: primaryText, left: 0 });
    haptic();
    toast("Inséré au curseur du PC", 1200);
    dlg.close();
  });
  btnAlt?.addEventListener("click", () => {
    if (!altText) return;
    send({ t: "insert", text: altText, left: 0 });
    haptic();
    toast("Variante insérée", 1200);
    dlg.close();
  });
  btnCopy?.addEventListener("click", () => {
    if (!primaryText) return;
    send({ t: "clip_copy", text: primaryText });
    haptic();
    toast("Copié dans le presse-papiers du PC", 1200);
  });
}

export function initSketch() {
  canvas = $("#sketch-canvas");
  ctx = canvas.getContext("2d");
  initDrawing();
  initTools();
  initPcReplies();
  attachTrackpad($("#sketch-nav")); // mode Navigation : mêmes gestes que le Pad
  attachScrollStrip($("#sketch-scroll")); // barre étroite : faire défiler le document
  new ResizeObserver(resize).observe(canvas);
  document.addEventListener("view:shown", (e) => {
    if (e.detail === "sketch") resize();
    else abortStroke(); // on quitte le Croquis en plein trait : le stylet du PC est relevé
  });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState !== "visible") abortStroke(); });
}
