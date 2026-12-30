// Clavier de l'iPhone → PC, caractère par caractère.
//
// Principe : un champ contient en permanence quelques caractères invisibles (« tampon »).
// À chaque saisie, on compare avec le tampon : ce qui a été ajouté est tapé sur le PC, ce
// qui a été effacé devient des ⌫. Puis le champ est remis au tampon. Ainsi :
//  - ⌫ marche même « dans le vide » (il efface un caractère du tampon) ;
//  - la correction automatique de l'iPhone n'a jamais de mot à corriger ;
//  - le curseur du PC reçoit exactement ce qui est tapé, quelle que soit sa disposition clavier.
import { isConnected, send } from "./connection.js";
import { $, haptic, toast } from "./ui.js";

const SENTINEL = "​".repeat(8); // espaces de largeur nulle
const MAX_TYPE = 500;
const MAX_REPEAT = 20;

let input, bar, composing = false;

function reset() {
  input.value = SENTINEL;
  const end = SENTINEL.length;
  try { input.setSelectionRange(end, end); } catch (_) {}
}

function sendBackspaces(n) {
  while (n > 0) {
    const k = Math.min(n, MAX_REPEAT);
    send({ t: "key", name: "backspace", n: k });
    n -= k;
  }
}

function sendText(text) {
  for (let i = 0; i < text.length; i += MAX_TYPE) send({ t: "type", text: text.slice(i, i + MAX_TYPE) });
}

/** Différence entre le tampon et la nouvelle valeur : [nb de caractères effacés, texte ajouté]. */
export function diff(before, after) {
  let p = 0;
  while (p < before.length && p < after.length && before[p] === after[p]) p++;
  let s = 0;
  while (s < before.length - p && s < after.length - p &&
         before[before.length - 1 - s] === after[after.length - 1 - s]) s++;
  return [before.length - p - s, after.slice(p, after.length - s)];
}

function onInput() {
  if (composing) return; // saisie composée (dictée, claviers asiatiques) : on attend la fin
  const [removed, added] = diff(SENTINEL, input.value);
  const text = added.replace(/​/g, "");
  if (isConnected()) {
    if (removed) sendBackspaces(removed);
    if (text) sendText(text);
  }
  reset();
}

function open() {
  if (!isConnected()) toast("Pas connecté au PC");
  bar.hidden = false;
  $("#btn-keyboard").classList.add("active");
  reset();
  input.focus({ preventScroll: true });
}

function close() {
  bar.hidden = true;
  $("#btn-keyboard").classList.remove("active");
  input.blur();
}

/** La zone visible se réduit quand le clavier de l'iPhone est ouvert : la page s'y adapte. */
function trackViewport() {
  const vv = window.visualViewport;
  if (!vv) return;
  const apply = () => {
    document.documentElement.style.setProperty("--app-height", `${Math.round(vv.height)}px`);
    window.scrollTo(0, 0);
  };
  vv.addEventListener("resize", apply);
  vv.addEventListener("scroll", apply);
  apply();
}

export function initKeyboard() {
  input = $("#kbd-input");
  bar = $("#kbd-bar");
  input.addEventListener("input", onInput);
  input.addEventListener("compositionstart", () => { composing = true; });
  input.addEventListener("compositionend", () => { composing = false; onInput(); });
  // Le curseur doit rester à la fin du tampon (sinon ⌫ effacerait au mauvais endroit).
  input.addEventListener("click", reset);
  input.addEventListener("focus", reset);

  $("#btn-keyboard").addEventListener("click", () => (bar.hidden ? open() : close()));
  $("#kbd-close").addEventListener("click", close);
  document.querySelectorAll("[data-kbd-open]").forEach((b) => b.addEventListener("click", open));

  // Touches absentes du clavier de l'iPhone. pointerdown + preventDefault : le champ garde le
  // focus, donc le clavier de l'iPhone ne se ferme pas.
  bar.querySelectorAll("[data-kbd-key]").forEach((b) => {
    b.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      send({ t: "key", name: b.dataset.kbdKey });
      haptic(8);
    });
  });
  trackViewport();
}
