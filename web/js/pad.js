// Onglet « Pad & Scroll » : trackpad, bande de défilement, boutons souris, raccourcis & présentation.
import { on, send } from "./connection.js";
import { settings } from "./settings.js";
import { $, el, haptic, toast } from "./ui.js";

const SHORTCUT_BTN_LABELS = {
  copy: "Copier", paste: "Coller", undo: "Annuler", redo: "Rétablir",
  screenshot: "Capture", save: "Sauver", find: "Chercher",
  close_tab: "Fermer onglet", reopen_tab: "Rouvrir", select_all: "Tout sél.",
  alt_tab: "Alt+Tab", desktop: "Bureau", task_view: "Tâches",
  vol_up: "Vol +", vol_down: "Vol −", vol_mute: "Muet", media_play_pause: "Play/Pause",
};

/* ---------- Envoi groupé par frame (≈60 msg/s max) ---------- */
let pendMoveX = 0, pendMoveY = 0, pendScrollX = 0, pendScrollY = 0;
let flushScheduled = false;
const round2 = (v) => Math.round(v * 100) / 100;

function scheduleFlush() {
  if (flushScheduled) return;
  flushScheduled = true;
  requestAnimationFrame(() => {
    flushScheduled = false;
    if (pendMoveX || pendMoveY) {
      send({ t: "move", dx: round2(pendMoveX), dy: round2(pendMoveY) });
      pendMoveX = pendMoveY = 0;
    }
    if (pendScrollX || pendScrollY) {
      send({ t: "scroll", dx: round2(pendScrollX), dy: round2(pendScrollY) });
      pendScrollX = pendScrollY = 0;
    }
  });
}

function queueMove(dx, dy) { pendMoveX += dx; pendMoveY += dy; scheduleFlush(); }

/** Défilement à partir d'un déplacement du doigt (px écran). */
const PX_PER_NOTCH = 40;
function queueScrollFromFinger(fdx, fdy) {
  const dir = settings.natural ? 1 : -1;
  const k = (settings.scroll * dir) / PX_PER_NOTCH;
  // Molette : dy > 0 = vers le haut ; doigt vers le bas (fdy > 0) en naturel = remonter.
  pendScrollY += fdy * k;
  pendScrollX += -fdx * k;
  scheduleFlush();
}

/* ---------- Inertie du défilement ---------- */
const inertia = {
  vx: 0, vy: 0, raf: 0, last: 0,
  start(vx, vy) {
    this.stop();
    if (Math.hypot(vx, vy) < 0.15) return; // px/ms : trop lent, pas d'élan
    this.vx = vx; this.vy = vy; this.last = performance.now();
    this.raf = requestAnimationFrame(this.step);
  },
  step: (now) => {
    const dt = Math.min(now - inertia.last, 50);
    inertia.last = now;
    const decay = Math.exp(-dt / 325); // constante de temps type iOS
    inertia.vx *= decay; inertia.vy *= decay;
    queueScrollFromFinger(inertia.vx * dt, inertia.vy * dt);
    if (Math.hypot(inertia.vx, inertia.vy) > 0.02) inertia.raf = requestAnimationFrame(inertia.step);
    else inertia.raf = 0;
  },
  stop() { if (this.raf) cancelAnimationFrame(this.raf); this.raf = 0; },
};

/** Suivi de vitesse (moyenne glissante, px/ms) pour lancer l'inertie. */
function makeVelocity() {
  return {
    vx: 0, vy: 0, t: 0,
    reset(t) { this.vx = this.vy = 0; this.t = t; },
    add(dx, dy, t) {
      const dt = Math.max(t - this.t, 1);
      this.t = t;
      const a = 0.35;
      this.vx = (1 - a) * this.vx + a * (dx / dt);
      this.vy = (1 - a) * this.vy + a * (dy / dt);
    },
    // Si le doigt s'est arrêté avant de lâcher, pas d'élan.
    release(t) { return t - this.t > 80 ? [0, 0] : [this.vx, this.vy]; },
  };
}

/* ---------- Trackpad ---------- */
const TAP_MAX_MS = 220;
const TAP_MAX_PX = 8;
const DOUBLE_TAP_MS = 280;

function spawnRipple(pad, clientX, clientY, kind = "left") {
  const rect = pad.getBoundingClientRect();
  const dot = document.createElement("span");
  dot.className = kind === "right" ? "pad-ripple right" : "pad-ripple";
  dot.style.left = `${clientX - rect.left}px`;
  dot.style.top = `${clientY - rect.top}px`;
  pad.append(dot);
  setTimeout(() => dot.remove(), 380);
}

/** Gestes du trackpad (déplacer, taps, glisser, défilement 2 doigts avec inertie) sur un
 *  élément quelconque : le Pad, ou la toile du Croquis en mode Navigation. */
export function attachTrackpad(pad) {
  const pointers = new Map(); // pointerId -> {x, y}
  let gesture = null;         // état du geste en cours
  let lastTap = { t: 0, x: 0, y: 0 };
  const padVel = makeVelocity();

  function centroid() {
    let x = 0, y = 0;
    for (const p of pointers.values()) { x += p.x; y += p.y; }
    return [x / pointers.size, y / pointers.size];
  }

  pad.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    try { pad.setPointerCapture(e.pointerId); } catch (_) {}
    inertia.stop();
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });

    if (pointers.size === 1) {
      const now = performance.now();
      const nearLast = Math.hypot(e.clientX - lastTap.x, e.clientY - lastTap.y) < 40;
      gesture = {
        start: now, maxPointers: 1, moved: false,
        sx: e.clientX, sy: e.clientY,
        dragging: now - lastTap.t < DOUBLE_TAP_MS && nearLast,
        scrolled: false,
      };
      if (gesture.dragging) {
        send({ t: "down", button: "left" });
        pad.classList.add("dragging");
        haptic(20);
      }
    } else if (gesture) {
      gesture.maxPointers = Math.max(gesture.maxPointers, pointers.size);
      padVel.reset(performance.now());
    }
    if (gesture) [gesture.cx, gesture.cy] = centroid();
  });

  pad.addEventListener("pointermove", (e) => {
    const p = pointers.get(e.pointerId);
    if (!p || !gesture) return;
    e.preventDefault();

    if (pointers.size === 1) {
      const dx = e.clientX - p.x, dy = e.clientY - p.y;
      p.x = e.clientX; p.y = e.clientY;
      if (Math.hypot(e.clientX - gesture.sx, e.clientY - gesture.sy) > TAP_MAX_PX) gesture.moved = true;
      if (gesture.maxPointers > 1) return; // fin d'un geste à 2 doigts : ne pas bouger le curseur
      // Accélération : gain croissant avec la vitesse du doigt.
      const dt = Math.max(e.timeStamp - (gesture.lastT || e.timeStamp - 16), 1);
      gesture.lastT = e.timeStamp;
      const speed = Math.hypot(dx, dy) / dt; // px/ms
      const gain = settings.sens * Math.min(1 + speed * 1.5, 4);
      queueMove(dx * gain, dy * gain);
    } else {
      p.x = e.clientX; p.y = e.clientY;
      const [cx, cy] = centroid();
      const dx = cx - gesture.cx, dy = cy - gesture.cy;
      gesture.cx = cx; gesture.cy = cy;
      if (Math.hypot(e.clientX - gesture.sx, e.clientY - gesture.sy) > TAP_MAX_PX) gesture.moved = true;
      if (gesture.moved) {
        gesture.scrolled = true;
        pad.classList.add("scrolling");
        queueScrollFromFinger(dx, dy);
        padVel.add(dx, dy, e.timeStamp);
      }
    }
  });

  function end(e, cancelled) {
    if (!pointers.has(e.pointerId)) return;
    pointers.delete(e.pointerId);
    if (!gesture) return;

    if (pointers.size > 0) {
      // Un doigt reste posé : on recale le centre pour éviter un saut.
      [gesture.cx, gesture.cy] = centroid();
      if (gesture.scrolled) gesture.pendingInertia = padVel.release(e.timeStamp);
      return;
    }

    const now = performance.now();
    const isTap = !cancelled && !gesture.moved && now - gesture.start < TAP_MAX_MS;

    if (gesture.dragging) {
      send({ t: "up", button: "left" });
      pad.classList.remove("dragging");
      lastTap.t = 0; // double-tap sans mouvement = double-clic
    } else if (isTap && gesture.maxPointers === 1) {
      send({ t: "click", button: "left" });
      spawnRipple(pad, e.clientX, e.clientY, "left");
      haptic();
      lastTap = { t: now, x: e.clientX, y: e.clientY };
    } else if (isTap && gesture.maxPointers >= 2) {
      send({ t: "click", button: "right" });
      spawnRipple(pad, e.clientX, e.clientY, "right");
      haptic();
      lastTap.t = 0;
    } else if (gesture.scrolled && !cancelled) {
      const [vx, vy] = gesture.pendingInertia || padVel.release(e.timeStamp);
      inertia.start(vx, vy);
    }
    pad.classList.remove("scrolling");
    gesture = null;
  }
  pad.addEventListener("pointerup", (e) => end(e, false));
  pad.addEventListener("pointercancel", (e) => end(e, true));
}

/* ---------- Bande de défilement ---------- */
/** Bande de défilement (glisser vertical, avec inertie) sur un élément quelconque :
 *  celle du Pad, ou la barre étroite à droite de la toile du Croquis. */
export function attachScrollStrip(strip) {
  const vel = makeVelocity();
  let ptr = null;

  strip.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    if (ptr) return;
    try { strip.setPointerCapture(e.pointerId); } catch (_) {}
    inertia.stop();
    ptr = { id: e.pointerId, y: e.clientY };
    vel.reset(e.timeStamp);
    strip.classList.add("active");
  });
  strip.addEventListener("pointermove", (e) => {
    if (!ptr || e.pointerId !== ptr.id) return;
    e.preventDefault();
    const dy = e.clientY - ptr.y;
    ptr.y = e.clientY;
    queueScrollFromFinger(0, dy);
    vel.add(0, dy, e.timeStamp);
  });
  function end(e, cancelled) {
    if (!ptr || e.pointerId !== ptr.id) return;
    ptr = null;
    strip.classList.remove("active");
    if (!cancelled) inertia.start(...vel.release(e.timeStamp));
  }
  strip.addEventListener("pointerup", (e) => end(e, false));
  strip.addEventListener("pointercancel", (e) => end(e, true));
}

/* ---------- Boutons souris ---------- */
function initMouseButtons() {
  // Clic G : maintenir le bouton = bouton gauche maintenu (glisser avec l'autre doigt).
  const btnLeft = $("#btn-left");
  let held = null;
  btnLeft.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    if (held !== null) return;
    held = e.pointerId;
    btnLeft.setPointerCapture(e.pointerId);
    btnLeft.classList.add("pressed");
    send({ t: "down", button: "left" });
    haptic();
  });
  function end(e) {
    if (e.pointerId !== held) return;
    held = null;
    btnLeft.classList.remove("pressed");
    send({ t: "up", button: "left" });
  }
  btnLeft.addEventListener("pointerup", end);
  btnLeft.addEventListener("pointercancel", end);

  $("#btn-right").addEventListener("click", () => {
    send({ t: "click", button: "right" });
    haptic();
  });
}

function renderPadShortcuts(items) {
  const row = $("#pad-shortcuts");
  if (!row || !Array.isArray(items) || !items.length) return;
  row.replaceChildren(
    ...items.map((name) => {
      const b = el("button", "btn accent", SHORTCUT_BTN_LABELS[name] || name);
      b.dataset.shortcut = name;
      return b;
    })
  );
}

function initPresentation() {
  const btn = $("#btn-present");
  const panel = $("#present-panel");
  const padArea = $("#pad-area");
  const btnLeft = $("#btn-left");
  const btnRight = $("#btn-right");
  const clockEl = $("#present-clock");
  const toggleBtn = $("#present-timer-toggle");
  const resetBtn = $("#present-timer-reset");
  if (!btn || !panel) return;

  let active = false;
  let elapsed = 0;
  let timer = 0;
  const fmt = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

  btn.addEventListener("click", () => {
    active = !active;
    panel.hidden = !active;
    padArea.hidden = active;
    btnLeft.hidden = active;
    btnRight.hidden = active;
    btn.classList.toggle("active", active);
    btn.textContent = active ? "Quitter présentation" : "Présentation";
    haptic();
  });

  panel.addEventListener("click", (e) => {
    const kb = e.target.closest("[data-key-btn]");
    if (!kb) return;
    send({ t: "key", name: kb.dataset.keyBtn });
    haptic();
  });

  toggleBtn.addEventListener("click", () => {
    if (timer) {
      clearInterval(timer);
      timer = 0;
      toggleBtn.textContent = "Reprendre";
    } else {
      timer = setInterval(() => { elapsed++; clockEl.textContent = fmt(elapsed); }, 1000);
      toggleBtn.textContent = "Pause";
    }
  });
  resetBtn.addEventListener("click", () => {
    if (timer) { clearInterval(timer); timer = 0; }
    elapsed = 0;
    clockEl.textContent = "00:00";
    toggleBtn.textContent = "Démarrer";
  });
}

export function initPad() {
  attachTrackpad($("#trackpad"));
  attachScrollStrip($("#scrollstrip"));
  initMouseButtons();
  initPresentation();
  on("shortcuts", (msg) => renderPadShortcuts(msg.items));
}
