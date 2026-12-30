// Réglages mémorisés sur le téléphone (localStorage, protégé : l'app marche sans).
const DEFAULTS = { sens: 1.2, scroll: 1.0, natural: true, haptic: true };
export const settings = { ...DEFAULTS };
try {
  Object.assign(settings, JSON.parse(localStorage.getItem("at.settings") || "{}"));
} catch (_) { /* stockage indisponible : valeurs par défaut */ }

export function saveSettings() {
  try { localStorage.setItem("at.settings", JSON.stringify(settings)); } catch (_) {}
}

export function initSettingsDialog() {
  const $ = (s) => document.querySelector(s);
  const dlg = $("#settings");
  const inSens = $("#set-sens"), inScroll = $("#set-scroll");
  const inNatural = $("#set-natural"), inHaptic = $("#set-haptic");

  function render() {
    inSens.value = settings.sens; $("#out-sens").textContent = `×${(+settings.sens).toFixed(1)}`;
    inScroll.value = settings.scroll; $("#out-scroll").textContent = `×${(+settings.scroll).toFixed(1)}`;
    inNatural.checked = settings.natural;
    inHaptic.checked = settings.haptic;
  }
  inSens.addEventListener("input", () => { settings.sens = +inSens.value; render(); saveSettings(); });
  inScroll.addEventListener("input", () => { settings.scroll = +inScroll.value; render(); saveSettings(); });
  inNatural.addEventListener("change", () => { settings.natural = inNatural.checked; saveSettings(); });
  inHaptic.addEventListener("change", () => { settings.haptic = inHaptic.checked; saveSettings(); });
  $("#btn-settings").addEventListener("click", () => { render(); dlg.showModal(); });
  render();
}
