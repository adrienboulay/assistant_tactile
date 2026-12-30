// Réglages mémorisés sur le téléphone (localStorage, protégé : l'app marche sans).
import { getCurrentHost, resetHosts } from "./connection.js";

const DEFAULTS = { sens: 1.2, scroll: 1.0, natural: true, haptic: true, wakeLock: true, theme: "auto" };
export const settings = { ...DEFAULTS };
try {
  Object.assign(settings, JSON.parse(localStorage.getItem("at.settings") || "{}"));
} catch (_) { /* stockage indisponible : valeurs par défaut */ }

export function saveSettings() {
  try { localStorage.setItem("at.settings", JSON.stringify(settings)); } catch (_) {}
}

export function applyTheme() {
  const mode = settings.theme === "light" || settings.theme === "dark" ? settings.theme : "auto";
  document.documentElement.dataset.theme = mode;
}

export function initSettingsDialog({ onWakeLockChange, onToast } = {}) {
  const $ = (s) => document.querySelector(s);
  const dlg = $("#settings");
  const inSens = $("#set-sens"), inScroll = $("#set-scroll");
  const inNatural = $("#set-natural"), inHaptic = $("#set-haptic");
  const inWake = $("#set-wakelock"), inTheme = $("#set-theme");
  const outHost = $("#set-host");

  function render() {
    inSens.value = settings.sens; $("#out-sens").textContent = `×${(+settings.sens).toFixed(1)}`;
    inScroll.value = settings.scroll; $("#out-scroll").textContent = `×${(+settings.scroll).toFixed(1)}`;
    inNatural.checked = settings.natural;
    inHaptic.checked = settings.haptic;
    if (inWake) inWake.checked = settings.wakeLock !== false;
    if (inTheme) inTheme.value = settings.theme || "auto";
    if (outHost) outHost.textContent = getCurrentHost() || location.host;
  }
  inSens.addEventListener("input", () => { settings.sens = +inSens.value; render(); saveSettings(); });
  inScroll.addEventListener("input", () => { settings.scroll = +inScroll.value; render(); saveSettings(); });
  inNatural.addEventListener("change", () => { settings.natural = inNatural.checked; saveSettings(); });
  inHaptic.addEventListener("change", () => { settings.haptic = inHaptic.checked; saveSettings(); });
  if (inWake) {
    inWake.addEventListener("change", () => {
      settings.wakeLock = inWake.checked;
      saveSettings();
      onWakeLockChange?.();
    });
  }
  if (inTheme) {
    inTheme.addEventListener("change", () => {
      settings.theme = inTheme.value;
      saveSettings();
      applyTheme();
    });
  }
  const btnReset = $("#btn-reset-hosts");
  if (btnReset) {
    btnReset.addEventListener("click", () => {
      resetHosts();
      render();
      onToast?.("Adresses mémorisées réinitialisées", 1600);
    });
  }
  $("#btn-settings").addEventListener("click", () => { render(); dlg.showModal(); });
  applyTheme();
  render();
}
