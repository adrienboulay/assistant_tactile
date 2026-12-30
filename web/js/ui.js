import { settings } from "./settings.js";

export const $ = (sel) => document.querySelector(sel);

const toastEl = $("#toast");
let toastTimer = 0;
export function toast(msg, ms = 1800) {
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), ms);
}

export function setStatus(state, text) {
  $("#status").dataset.state = state;
  $("#status-text").textContent = text;
}

export function haptic(ms = 12) {
  if (settings.haptic && navigator.vibrate) navigator.vibrate(ms);
}

/** Crée un élément avec du texte (jamais de HTML injecté depuis les données). */
export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
