// Onglet « Maths » : symboles et structures (fraction, système, exposant…) écrits au curseur du PC.
//
// Trois modes :
//  - Texte    : symboles Unicode collés ; Exposant/Indice = bascule de mise en forme du logiciel.
//  - Équation : pour l'éditeur d'équations de Word/OneNote ou Google Docs. Le texte est TAPÉ
//               (pas collé) pour que le logiciel construise la formule (fraction verticale…).
//  - LaTeX    : code LaTeX collé.
// Les structures fonctionnent « comme une calculatrice » : on ouvre (Fraction), on écrit,
// on passe à la partie suivante (Dénominateur ▸), puis ✓ Terminer. Elles s'imbriquent.
import { getBaseUrl, getToken, isConnected, on, send } from "./connection.js";
import { addCustomTemplate, clearCustomTemplates, customCount, recognize } from "./recognizer.js";
import { $, el, haptic, toast } from "./ui.js";

// [glyphe Unicode, code LaTeX]
const SYMBOLS = {
  greek: [
    ["α", "\\alpha"], ["β", "\\beta"], ["γ", "\\gamma"], ["δ", "\\delta"], ["ε", "\\varepsilon"],
    ["ζ", "\\zeta"], ["η", "\\eta"], ["θ", "\\theta"], ["λ", "\\lambda"], ["μ", "\\mu"],
    ["ν", "\\nu"], ["ξ", "\\xi"], ["π", "\\pi"], ["ρ", "\\rho"], ["σ", "\\sigma"],
    ["τ", "\\tau"], ["φ", "\\varphi"], ["χ", "\\chi"], ["ψ", "\\psi"], ["ω", "\\omega"],
    ["Γ", "\\Gamma"], ["Δ", "\\Delta"], ["Θ", "\\Theta"], ["Λ", "\\Lambda"], ["Ξ", "\\Xi"],
    ["Π", "\\Pi"], ["Σ", "\\Sigma"], ["Φ", "\\Phi"], ["Ψ", "\\Psi"], ["Ω", "\\Omega"],
  ],
  ops: [
    ["±", "\\pm"], ["×", "\\times"], ["÷", "\\div"], ["·", "\\cdot"], ["∘", "\\circ"],
    ["≠", "\\neq"], ["≈", "\\approx"], ["≤", "\\le"], ["≥", "\\ge"], ["≡", "\\equiv"],
    ["∝", "\\propto"], ["∞", "\\infty"], ["∑", "\\sum"], ["∏", "\\prod"], ["∫", "\\int"],
    ["∮", "\\oint"], ["∂", "\\partial"], ["∇", "\\nabla"], ["°", "^\\circ"], ["′", "'"],
  ],
  sets: [
    ["∈", "\\in"], ["∉", "\\notin"], ["⊂", "\\subset"], ["⊆", "\\subseteq"], ["⊄", "\\not\\subset"],
    ["∪", "\\cup"], ["∩", "\\cap"], ["∖", "\\setminus"], ["∅", "\\emptyset"], ["ℕ", "\\mathbb{N}"],
    ["ℤ", "\\mathbb{Z}"], ["ℚ", "\\mathbb{Q}"], ["ℝ", "\\mathbb{R}"], ["ℂ", "\\mathbb{C}"], ["∀", "\\forall"],
    ["∃", "\\exists"], ["∄", "\\nexists"], ["¬", "\\neg"], ["∧", "\\land"], ["∨", "\\lor"],
  ],
  arrows: [
    ["→", "\\to"], ["←", "\\leftarrow"], ["↔", "\\leftrightarrow"], ["⇒", "\\Rightarrow"],
    ["⇐", "\\Leftarrow"], ["⇔", "\\Leftrightarrow"], ["↦", "\\mapsto"], ["⟶", "\\longrightarrow"],
    ["↑", "\\uparrow"], ["↓", "\\downarrow"], ["⇑", "\\Uparrow"], ["⇓", "\\Downarrow"],
  ],
};

// Caractères exposant/indice Unicode (catégorie « Structures » en mode Texte/Équation).
const UNICODE_SCRIPTS = [
  ..."⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ".split("").map((c) => ({ label: c, text: c, hint: "exposant" })),
  ..."₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ᵢⱼₖₙ".split("").map((c) => ({ label: c, text: c, hint: "indice" })),
  ..."½⅓⅔¼¾⁄√∛∜".split("").map((c) => ({ label: c, text: c })),
];
const LATEX_TEMPLATES = [
  { label: "( )", text: "\\left(  \\right)", left: 8, hint: "\\left(" },
  { label: "|x|", text: "\\lvert  \\rvert", left: 7, hint: "\\lvert" },
  { label: "x⃗", text: "\\vec{}", left: 1, hint: "\\vec" },
  { label: "x̄", text: "\\overline{}", left: 1, hint: "\\overline" },
  { label: "lim", text: "\\lim_{x \\to } ", left: 2, hint: "\\lim" },
  { label: "(ⁿₖ)", text: "\\binom{}{}", left: 3, hint: "\\binom" },
  { label: "$ $", text: "$$", left: 1, hint: "en ligne" },
];

/* ---------- Structures « calculatrice » ---------- */
// Une étape = { text } (écrit), { key } (touche d'édition) ou { shortcut } (raccourci).
// steps : boutons pour passer à la partie suivante (once = utilisable une seule fois).
const FLOWS = [
  ["sup", "x²", "Exposant"], ["sub", "x₂", "Indice"], ["frac", "a⁄b", "Fraction"],
  ["sqrt", "√", "Racine"], ["nroot", "ⁿ√", "Racine n-ième"], ["cases", "{", "Système"],
  ["matrix", "( )", "Matrice"], ["sum", "∑", "Somme"], ["int", "∫", "Intégrale"],
];

function flowSpec(id) {
  const T = (text) => ({ text });
  if (mode === "text") {
    // Le PC choisit le raccourci selon le logiciel au premier plan (et n'envoie rien s'il
    // ne le reconnaît pas : évite par ex. le zoom d'un navigateur avec Ctrl+=).
    if (id === "sup" || id === "sub") {
      const s = { script: id };
      return { open: [s], close: [s], part: id === "sup" ? "en exposant" : "en indice" };
    }
    return null;
  }
  if (mode === "latex") {
    return {
      sup: { open: [T("^{")], close: [T("}")], part: "exposant" },
      sub: { open: [T("_{")], close: [T("}")], part: "indice" },
      frac: { open: [T("\\frac{")], steps: [{ label: "Dénominateur ▸", do: [T("}{")], once: true, part: "dénominateur" }], close: [T("}")], part: "numérateur" },
      sqrt: { open: [T("\\sqrt{")], close: [T("}")], part: "sous la racine" },
      nroot: { open: [T("\\sqrt[")], steps: [{ label: "Radicande ▸", do: [T("]{")], once: true, part: "radicande" }], close: [T("}")], part: "indice de la racine" },
      cases: { open: [T("\\begin{cases} ")], steps: [{ label: "Ligne suivante ↵", do: [T(" \\\\ ")], part: "ligne suivante" }], close: [T(" \\end{cases}")], part: "1ʳᵉ ligne" },
      matrix: { open: [T("\\begin{pmatrix} ")], steps: [{ label: "Colonne ▸", do: [T(" & ")], part: "colonne suivante" }, { label: "Ligne ↵", do: [T(" \\\\ ")], part: "ligne suivante" }], close: [T(" \\end{pmatrix}")], part: "1ᵉʳ coefficient" },
      sum: { open: [T("\\sum_{")], steps: [{ label: "Borne haute ▸", do: [T("}^{")], once: true, part: "borne haute" }], close: [T("} ")], part: "borne basse" },
      int: { open: [T("\\int_{")], steps: [{ label: "Borne haute ▸", do: [T("}^{")], once: true, part: "borne haute" }], close: [T("} ")], part: "borne basse" },
    }[id];
  }
  // mode === "equation"
  if (app === "office") {
    // Format linéaire de l'éditeur d'équations Word/OneNote : l'espace final construit la formule.
    return {
      sup: { open: [T("^(")], close: [T(") ")], part: "exposant" },
      sub: { open: [T("_(")], close: [T(") ")], part: "indice" },
      frac: { open: [T("(")], steps: [{ label: "Dénominateur ▸", do: [T(")/(")], once: true, part: "dénominateur" }], close: [T(") ")], part: "numérateur" },
      sqrt: { open: [T("√(")], close: [T(") ")], part: "sous la racine" },
      nroot: { open: [T("√(")], steps: [{ label: "Radicande ▸", do: [T("&")], once: true, part: "radicande" }], close: [T(") ")], part: "indice de la racine" },
      cases: { open: [T("{█(")], steps: [{ label: "Ligne suivante ↵", do: [T("@")], part: "ligne suivante" }], close: [T(")┤ ")], part: "1ʳᵉ ligne" },
      matrix: { open: [T("(■(")], steps: [{ label: "Colonne ▸", do: [T("&")], part: "colonne suivante" }, { label: "Ligne ↵", do: [T("@")], part: "ligne suivante" }], close: [T(")) ")], part: "1ᵉʳ coefficient" },
      sum: { open: [T("∑_(")], steps: [{ label: "Borne haute ▸", do: [T(")^(")], once: true, part: "borne haute" }], close: [T(") ")], part: "borne basse" },
      int: { open: [T("∫_(")], steps: [{ label: "Borne haute ▸", do: [T(")^(")], once: true, part: "borne haute" }], close: [T(") ")], part: "borne basse" },
    }[id];
  }
  // Google Docs : l'éditeur d'équations reconnaît \frac, \sqrt, ^, _ ; la flèche → sort d'une case.
  const R = { key: "right" };
  return {
    sup: { open: [T("^")], close: [R], part: "exposant" },
    sub: { open: [T("_")], close: [R], part: "indice" },
    frac: { open: [T("\\frac ")], steps: [{ label: "Dénominateur ▸", do: [R], once: true, part: "dénominateur" }], close: [R], part: "numérateur" },
    sqrt: { open: [T("\\sqrt ")], close: [R], part: "sous la racine" },
  }[id] || null;
}

const CATEGORIES = [
  ["mine", "★ Mes raccourcis"], ["greek", "Grec"], ["ops", "Opérateurs"],
  ["sets", "Ensembles"], ["arrows", "Flèches"], ["struct", "Extras"],
];
const MAX_RECENT = 24;
const LONG_PRESS_MS = 500;

let mode = "text";
let app = "office";
let category = "mine";
// Éléments mémorisés indépendamment du mode : un α reste un α (Texte/Équation) ou \alpha (LaTeX).
//   { kind: "sym", u, l } | { kind: "flow", id } | { kind: "extra", group, label, text, left, hint }
let recent = [];
let favorites = [];
const stack = []; // structures ouvertes : { id, name, spec, used:Set, part }
try {
  mode = localStorage.getItem("at.math.mode") || "text";
  if (mode === "unicode") mode = "text";
  app = localStorage.getItem("at.math.app") || "office";
  category = localStorage.getItem("at.math.cat") || "mine";
  if (category === "recent") category = "mine";
  recent = JSON.parse(localStorage.getItem("at.math.recent2") || "[]");
  favorites = JSON.parse(localStorage.getItem("at.math.fav") || "[]");
} catch (_) {}

function persist() {
  try {
    localStorage.setItem("at.math.mode", mode);
    localStorage.setItem("at.math.app", app);
    localStorage.setItem("at.math.cat", category);
    localStorage.setItem("at.math.recent2", JSON.stringify(recent));
    localStorage.setItem("at.math.fav", JSON.stringify(favorites));
  } catch (_) {}
}

const itemId = (it) => (it.kind === "sym" ? `sym:${it.u}` : it.kind === "flow" ? `flow:${it.id}` : `extra:${it.group}:${it.text}`);

function remember(item) {
  const id = itemId(item);
  recent = [item, ...recent.filter((r) => itemId(r) !== id)].slice(0, MAX_RECENT);
  persist();
}

function toggleFavorite(item) {
  const id = itemId(item);
  const was = favorites.some((f) => itemId(f) === id);
  favorites = was ? favorites.filter((f) => itemId(f) !== id) : [...favorites, item];
  persist();
  toast(was ? "Retiré des favoris" : "★ Ajouté à « Mes raccourcis »", 1300);
  renderGrid();
}

/* ---------- Envoi au PC ---------- */
function ready() {
  if (isConnected()) return true;
  toast("Pas connecté au PC");
  return false;
}

/** Écrit du texte au curseur : tapé (équations, mise en forme active) ou collé (sinon). */
function writeText(text, left = 0) {
  const typed = mode === "equation" || (mode === "text" && stack.length > 0);
  if (typed) {
    send({ t: "type", text });
    if (left) send({ t: "key", name: "left", n: left });
  } else {
    send({ t: "insert", text, left });
  }
}

function run(pieces) {
  for (const p of pieces) {
    if (p.text) writeText(p.text);
    else if (p.key) send({ t: "key", name: p.key });
    else if (p.shortcut) send({ t: "shortcut", name: p.shortcut });
    else if (p.script) send({ t: "script", kind: p.script });
  }
}

/* ---------- Structures ---------- */
function openFlow(id, name) {
  const spec = flowSpec(id);
  if (!spec) {
    toast(mode === "text" ? "Passe en mode Équation pour cette structure" : "Non disponible dans Google Docs", 2200);
    return;
  }
  if (!ready()) return;
  run(spec.open);
  remember({ kind: "flow", id });
  stack.push({ id, name, spec, used: new Set(), part: spec.part });
  haptic();
  renderFlow();
}

function stepFlow(index) {
  const top = stack[stack.length - 1];
  const step = top.spec.steps[index];
  if (!ready()) return;
  run(step.do);
  if (step.once) top.used.add(index);
  top.part = step.part;
  haptic();
  renderFlow();
}

function closeFlow() {
  const top = stack.pop();
  if (!top) return;
  if (isConnected()) run(top.spec.close);
  haptic();
  renderFlow();
}

/** Ferme proprement toutes les structures (changement de mode ou de logiciel). */
function closeAll() {
  while (stack.length) closeFlow();
}

function renderCalc() {
  const bar = $("#math-calc");
  const buttons = FLOWS.filter(([id]) => flowSpec(id)).map(([id, label, name]) => {
    const b = el("button", "calc-btn");
    b.append(el("span", "calc-glyph", label), el("span", "calc-name", name));
    b.addEventListener("click", () => openFlow(id, name));
    return b;
  });
  if (mode === "equation") {
    const b = el("button", "calc-btn accent");
    b.append(el("span", "calc-glyph", "＋"), el("span", "calc-name", "Équation"));
    b.addEventListener("click", () => {
      // Le PC vérifie le logiciel au premier plan avant d'envoyer Alt+= (Word/OneNote).
      if (ready()) { send({ t: "equation_new" }); haptic(); }
    });
    buttons.unshift(b);
  }
  bar.replaceChildren(...buttons);
  $("#math-calc-hint").textContent = {
    text: "Exposant/Indice : tout ce que tu écris ensuite est en exposant/indice jusqu'à ✓ Terminer (Word, OneNote, Google Docs, LibreOffice).",
    equation: app === "office"
      ? "Place le curseur dans une équation Word/OneNote (bouton ＋ ou Alt+=), puis compose."
      : "Place le curseur dans une équation Google Docs (Insertion › Équation), puis compose.",
    latex: "Les structures s'écrivent en code LaTeX, curseur placé au bon endroit.",
  }[mode];
}

function renderFlow() {
  const bar = $("#math-flow");
  const top = stack[stack.length - 1];
  bar.hidden = !top;
  if (!top) return;
  const path = stack.map((s) => s.name).join(" › ");
  const info = el("div", "flow-info");
  info.append(el("strong", "", path), el("span", "", ` — ${top.part}`));
  const actions = el("div", "flow-actions");
  (top.spec.steps || []).forEach((step, i) => {
    if (top.used.has(i)) return;
    const b = el("button", "btn small", step.label);
    b.addEventListener("click", () => stepFlow(i));
    actions.append(b);
  });
  const done = el("button", "btn small accent", "✓ Terminer");
  done.addEventListener("click", closeFlow);
  actions.append(done);
  bar.replaceChildren(info, actions);
}

/* ---------- Grille de symboles ---------- */
/** Ce qu'affiche et fait une touche dans le mode courant ; available=false si inutilisable ici. */
function resolve(item) {
  if (item.kind === "sym") {
    if (mode !== "latex") return { label: item.u, text: item.u, available: true };
    // Espace après une commande LaTeX alphabétique : évite « \alphax ».
    const text = /\\[a-zA-Z]+$/.test(item.l) ? `${item.l} ` : item.l;
    return { label: item.u, text, hint: item.l, available: true };
  }
  if (item.kind === "flow") {
    const [, label, name] = FLOWS.find(([id]) => id === item.id) || [item.id, "?", item.id];
    return { label, hint: name, flow: item.id, name, available: !!flowSpec(item.id) };
  }
  // Extras : modèles LaTeX (mode LaTeX) ou caractères Unicode (modes Texte/Équation)
  return { ...item, available: (item.group === "latex") === (mode === "latex") };
}

function itemsFor(cat) {
  if (cat === "mine") {
    const favIds = new Set(favorites.map(itemId));
    return { favorites, recent: recent.filter((r) => !favIds.has(itemId(r))) };
  }
  if (cat === "struct") {
    const group = mode === "latex" ? "latex" : "unicode";
    return { items: (group === "latex" ? LATEX_TEMPLATES : UNICODE_SCRIPTS).map((t) => ({ kind: "extra", group, ...t })) };
  }
  return { items: SYMBOLS[cat].map(([u, l]) => ({ kind: "sym", u, l })) };
}

function activate(item) {
  const r = resolve(item);
  if (!r.available) {
    toast(r.flow ? (mode === "text" ? "Passe en mode Équation pour cette structure" : "Non disponible dans ce logiciel")
                 : `Disponible en mode ${item.group === "latex" ? "LaTeX" : "Texte ou Équation"}`, 2000);
    return;
  }
  if (r.flow) { openFlow(r.flow, r.name); return; }
  if (!ready()) return;
  writeText(r.text, r.left || 0);
  haptic();
  remember(item); // pas de ré-affichage immédiat : les touches ne bougent pas sous le doigt
}

function keyButton(item, index) {
  const r = resolve(item);
  const fav = favorites.some((f) => itemId(f) === itemId(item));
  const b = el("button", `math-key${r.flow ? " flow" : ""}${fav ? " fav" : ""}${r.available ? "" : " dim"}`);
  b.dataset.index = index;
  b.append(el("span", "math-glyph", r.label));
  if (r.hint && (mode === "latex" || r.flow || category === "struct")) b.append(el("span", "math-hint", r.hint));
  return b;
}

let shown = []; // éléments affichés, dans l'ordre des data-index

function renderGrid() {
  document.querySelectorAll("[data-math-cat]").forEach((b) => b.classList.toggle("active", b.dataset.mathCat === category));
  const grid = $("#math-grid");
  const data = itemsFor(category);
  const nodes = [];
  shown = [];
  const addAll = (items) => items.forEach((it) => { nodes.push(keyButton(it, shown.length)); shown.push(it); });
  if (category === "mine") {
    if (data.favorites.length) { nodes.push(el("div", "grid-label", "★ Favoris")); addAll(data.favorites); }
    if (data.recent.length) { nodes.push(el("div", "grid-label", "Derniers utilisés")); addAll(data.recent); }
  } else {
    addAll(data.items);
  }
  grid.replaceChildren(...nodes);
  $("#math-empty").hidden = shown.length > 0;
}

/** Tap = insérer ; appui long = ajouter/retirer des favoris (« ★ Mes raccourcis »). */
function initGridGestures() {
  const grid = $("#math-grid");
  let timer = 0, start = null, longPressed = false;
  grid.addEventListener("pointerdown", (e) => {
    const b = e.target.closest(".math-key");
    if (!b) return;
    longPressed = false;
    start = { x: e.clientX, y: e.clientY };
    timer = setTimeout(() => {
      longPressed = true;
      haptic(25);
      toggleFavorite(shown[+b.dataset.index]);
    }, LONG_PRESS_MS);
  });
  grid.addEventListener("pointermove", (e) => {
    if (start && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 10) clearTimeout(timer);
  });
  const stop = () => { clearTimeout(timer); start = null; };
  grid.addEventListener("pointerup", stop);
  grid.addEventListener("pointercancel", stop);
  grid.addEventListener("click", (e) => {
    const b = e.target.closest(".math-key");
    if (!b) return;
    if (longPressed) { longPressed = false; return; }
    activate(shown[+b.dataset.index]);
  });
}

function render() {
  document.querySelectorAll("[data-math-mode]").forEach((b) => b.classList.toggle("active", b.dataset.mathMode === mode));
  $("#math-app").textContent = app === "office" ? "Word" : "Docs";
  $("#math-app").title = app === "office" ? "Word / OneNote" : "Google Docs";
  renderCalc();
  renderFlow();
  renderGrid();
}

/* ---------- Touches d'édition avec répétition au maintien ---------- */
const REPEAT_DELAY = 400; // ms avant la répétition
const REPEAT_EVERY = 60;  // ms entre deux répétitions

function initRepeatKeys() {
  document.querySelectorAll("[data-key]").forEach((b) => {
    let delay = 0, timer = 0, activeId = null;
    const fire = () => send({ t: "key", name: b.dataset.key });
    const stop = () => {
      clearTimeout(delay); clearInterval(timer);
      activeId = null;
      b.classList.remove("pressed");
    };
    b.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      if (activeId !== null) return;
      activeId = e.pointerId;
      try { b.setPointerCapture(e.pointerId); } catch (_) {}
      b.classList.add("pressed");
      fire();
      haptic(8);
      delay = setTimeout(() => { timer = setInterval(fire, REPEAT_EVERY); }, REPEAT_DELAY);
    });
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
      b.addEventListener(type, (e) => { if (e.pointerId === activeId) stop(); });
    }
    // Sécurités : l'onglet passe en arrière-plan ou la connexion tombe.
    document.addEventListener("visibilitychange", stop);
  });
}

export function initMaths() {
  const chips = $("#math-cats");
  chips.replaceChildren(
    ...CATEGORIES.map(([id, label]) => {
      const b = el("button", "chip", label);
      b.dataset.mathCat = id;
      return b;
    })
  );
  chips.addEventListener("click", (e) => {
    const b = e.target.closest("[data-math-cat]");
    if (!b) return;
    category = b.dataset.mathCat;
    persist();
    renderGrid();
  });
  document.querySelectorAll("[data-math-mode]").forEach((b) =>
    b.addEventListener("click", () => {
      if (b.dataset.mathMode === mode) return;
      closeAll();
      mode = b.dataset.mathMode;
      persist();
      render();
      if (mode === "equation" && isConnected()) send({ t: "detect_app" });
    })
  );
  $("#math-app").addEventListener("click", () => {
    closeAll();
    app = app === "office" ? "gdocs" : "office";
    persist();
    render();
    toast(app === "office" ? "Logiciel : Word / OneNote" : "Logiciel : Google Docs", 1200);
  });
  initRepeatKeys();

  // Exposant/Indice refusé par le PC (logiciel non reconnu) : on referme sans rien envoyer.
  on("script_fail", (msg) => {
    const top = stack[stack.length - 1];
    if (top && top.id === msg.kind && mode === "text") { stack.pop(); renderFlow(); }
  });
  // Détection automatique du logiciel au premier plan sur le PC (Word/OneNote ou Google Docs).
  on("app_detected", (msg) => {
    if (!["office", "gdocs"].includes(msg.family) || msg.family === app || stack.length) return;
    app = msg.family;
    persist();
    render();
    toast(`Logiciel détecté : ${msg.label}`, 1500);
  });
  const detect = () => { if (isConnected()) send({ t: "detect_app" }); };
  document.addEventListener("view:shown", (e) => { if (e.detail === "maths") { detect(); renderGrid(); } });
  on("open", () => { if (!$("#view-maths").hidden) detect(); });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && !$("#view-maths").hidden) detect();
  });

  initGridGestures();
  initSymbolDraw();
  render();
}

/* ---------- Reconnaissance manuscrite de symboles ($P JS + ONNX optionnel) ---------- */
function allKnownSymbols() {
  const map = new Map();
  for (const cat of Object.values(SYMBOLS)) {
    for (const [u, l] of cat) if (!map.has(u)) map.set(u, l);
  }
  for (const [u, l] of [["+", "+"], ["=", "="], ["<", "<"], [">", ">"], ["√", "\\sqrt"]]) {
    if (!map.has(u)) map.set(u, l);
  }
  return map;
}

function initSymbolDraw() {
  const toggleBtn = $("#math-draw-toggle");
  const panel = $("#math-draw-panel");
  const canvas = $("#math-draw-canvas");
  const resultsEl = $("#math-draw-results");
  const clearBtn = $("#math-draw-clear");
  const learnBtn = $("#math-draw-learn");
  const customInfo = $("#math-draw-custom-info");
  const resetCustomBtn = $("#math-draw-reset-custom");
  const learnDlg = $("#math-learn-dialog");
  const learnGrid = $("#math-learn-grid");
  if (!toggleBtn || !panel || !canvas) return;

  const ctx = canvas.getContext("2d");
  const symMap = allKnownSymbols();
  let strokes = [];
  let active = null;
  let onnxAvailable = false;
  let reqSeq = 0;

  function updateCustomMeta() {
    const n = customCount();
    customInfo.textContent = n === 0 ? "0 tracé perso" : `${n} tracé${n > 1 ? "s" : ""} perso`;
    resetCustomBtn.hidden = n === 0;
  }

  function clearPad() {
    strokes = [];
    active = null;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    resultsEl.replaceChildren(el("span", "hint-line", "Dessine un symbole…"));
  }

  function symbolItem(glyph) {
    return { kind: "sym", u: glyph, l: symMap.get(glyph) || glyph };
  }

  function renderCandidates(items) {
    if (!items.length) {
      resultsEl.replaceChildren(el("span", "hint-line", "Dessine un symbole…"));
      return;
    }
    resultsEl.replaceChildren(
      ...items.slice(0, 5).map((item) => {
        const b = el("button", item.custom ? "math-cand custom" : "math-cand");
        b.type = "button";
        b.append(el("span", "math-glyph", item.glyph));
        const latex = symMap.get(item.glyph);
        if (mode === "latex" && latex) b.append(el("span", "math-hint", latex));
        b.addEventListener("click", () => {
          activate(symbolItem(item.glyph));
          clearPad();
        });
        return b;
      })
    );
  }

  function mergeScores(localItems, onnxItems) {
    const map = new Map();
    for (const it of localItems) {
      map.set(it.glyph, { glyph: it.glyph, score: it.score * (it.custom ? 1.15 : 1.0), custom: it.custom });
    }
    for (const it of onnxItems || []) {
      const prev = map.get(it.glyph);
      const boost = it.score * 1.25;
      if (!prev) map.set(it.glyph, { glyph: it.glyph, score: boost, custom: false });
      else prev.score = Math.max(prev.score, prev.custom ? prev.score : boost);
    }
    return [...map.values()].sort((a, b) => b.score - a.score).slice(0, 5);
  }

  function runRecognize() {
    if (!strokes.length) { renderCandidates([]); return; }
    const localItems = recognize(strokes, 5);
    renderCandidates(localItems);
    if (!onnxAvailable || !isConnected()) return;
    const seq = ++reqSeq;
    canvas.toBlob(async (blob) => {
      if (!blob || seq !== reqSeq) return;
      try {
        const res = await fetch(`${getBaseUrl()}/api/symbols/recognize`, {
          method: "POST",
          headers: { "Content-Type": "image/png", "X-Token": getToken() },
          body: blob,
        });
        const data = await res.json().catch(() => ({}));
        if (seq !== reqSeq || !res.ok || !Array.isArray(data.items)) return;
        renderCandidates(mergeScores(localItems, data.items));
      } catch (_) {}
    }, "image/png");
  }

  async function checkOnnx() {
    if (!isConnected()) return;
    try {
      const res = await fetch(`${getBaseUrl()}/api/symbols/status`, {
        headers: { "X-Token": getToken() },
        cache: "no-store",
      });
      const data = await res.json().catch(() => ({}));
      onnxAvailable = !!data.available;
    } catch (_) {
      onnxAvailable = false;
    }
  }

  function pos(e) {
    const r = canvas.getBoundingClientRect();
    return {
      x: ((e.clientX - r.left) / r.width) * canvas.width,
      y: ((e.clientY - r.top) / r.height) * canvas.height,
    };
  }

  canvas.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    try { canvas.setPointerCapture(e.pointerId); } catch (_) {}
    const p = pos(e);
    active = { id: e.pointerId, pts: [p] };
    strokes.push(active.pts);
    ctx.strokeStyle = "#111827";
    ctx.lineWidth = 8;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.beginPath();
    ctx.moveTo(p.x, p.y);
    ctx.lineTo(p.x + 0.1, p.y);
    ctx.stroke();
  });

  canvas.addEventListener("pointermove", (e) => {
    if (!active || e.pointerId !== active.id) return;
    e.preventDefault();
    const p = pos(e);
    const prev = active.pts[active.pts.length - 1];
    if (Math.hypot(p.x - prev.x, p.y - prev.y) < 1.5) return;
    active.pts.push(p);
    ctx.beginPath();
    ctx.moveTo(prev.x, prev.y);
    ctx.lineTo(p.x, p.y);
    ctx.stroke();
  });

  const endStroke = (e) => {
    if (!active || e.pointerId !== active.id) return;
    active = null;
    runRecognize();
  };
  canvas.addEventListener("pointerup", endStroke);
  canvas.addEventListener("pointercancel", endStroke);

  toggleBtn.addEventListener("click", () => {
    const open = panel.hidden;
    panel.hidden = !open;
    toggleBtn.classList.toggle("active", open);
    if (open) {
      updateCustomMeta();
      clearPad();
      checkOnnx();
    }
  });
  clearBtn.addEventListener("click", clearPad);
  resetCustomBtn.addEventListener("click", () => {
    clearCustomTemplates();
    updateCustomMeta();
    toast("Tracés personnels effacés", 1200);
    if (strokes.length) runRecognize();
  });

  learnBtn.addEventListener("click", () => {
    if (!strokes.length) { toast("Dessine d'abord un symbole", 1200); return; }
    learnGrid.replaceChildren(
      ...[...symMap.keys()].map((glyph) => {
        const b = el("button", "math-key", glyph);
        b.type = "button";
        b.addEventListener("click", () => {
          if (addCustomTemplate(glyph, strokes)) {
            updateCustomMeta();
            haptic();
            toast(`Tracé appris pour « ${glyph} »`, 1400);
          }
          learnDlg.close();
          clearPad();
        });
        return b;
      })
    );
    learnDlg.showModal();
  });

  on("open", () => { if (!panel.hidden) checkOnnx(); });
  clearPad();
  updateCustomMeta();
}
