// Point d'entrée du client : initialise les modules puis se connecte au PC.
import { initClips } from "./clips.js";
import { on, send, start } from "./connection.js";
import { initKeyboard } from "./keyboard.js";
import { initMaths } from "./maths.js";
import { initPad } from "./pad.js";
import { initSettingsDialog } from "./settings.js";
import { initSketch } from "./sketch.js";
import { initTabs } from "./tabs.js";
import { $, haptic, toast } from "./ui.js";

const SHORTCUT_LABELS = {
  copy: "Copié", paste: "Collé", undo: "Annulé", screenshot: "Capture d'écran",
  alt_tab: "Alt+Tab", desktop: "Bureau", task_view: "Vue des tâches",
};

// Tous les boutons [data-shortcut], quel que soit l'onglet.
document.querySelectorAll("[data-shortcut]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const name = btn.dataset.shortcut;
    send({ t: "shortcut", name });
    haptic();
    toast(SHORTCUT_LABELS[name] || name, 900);
  });
});

$("#btn-fullscreen").addEventListener("click", () => {
  const root = document.documentElement;
  if (document.fullscreenElement) document.exitFullscreen?.();
  else if (root.requestFullscreen) root.requestFullscreen().catch(() => toast("Plein écran indisponible"));
  else toast("Plein écran non supporté par ce navigateur");
});

// Pas de menu contextuel / sélection lors d'un appui long.
document.addEventListener("contextmenu", (e) => e.preventDefault());

on("notice", (msg) => toast(msg.msg, 2500));

// Invitation (une seule fois) à ajouter l'app à l'écran d'accueil de l'iPhone.
(function installHint() {
  const standalone = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
  let dismissed = false;
  try { dismissed = localStorage.getItem("at.installHint") === "done"; } catch (_) {}
  if (standalone || dismissed) return;
  $("#install-hint").hidden = false;
  $("#install-hint-close").addEventListener("click", () => {
    $("#install-hint").hidden = true;
    try { localStorage.setItem("at.installHint", "done"); } catch (_) {}
  });
})();

initSettingsDialog();
initPad();
initKeyboard();
initMaths();
initSketch();
initClips();
initTabs();
start();
