// Point d'entrée du client : initialise les modules puis se connecte au PC.
import { initClips } from "./clips.js";
import { on, send, start } from "./connection.js";
import { initKeyboard } from "./keyboard.js";
import { initMaths } from "./maths.js";
import { initPad } from "./pad.js";
import { initSettingsDialog, settings } from "./settings.js";
import { initSketch } from "./sketch.js";
import { initTabs } from "./tabs.js";
import { $, haptic, toast } from "./ui.js";

const SHORTCUT_LABELS = {
  copy: "Copié", paste: "Collé", undo: "Annulé", redo: "Rétabli",
  screenshot: "Capture d'écran", alt_tab: "Alt+Tab", desktop: "Bureau",
  task_view: "Vue des tâches", save: "Enregistré", find: "Rechercher",
  close_tab: "Onglet fermé", reopen_tab: "Onglet rouvert", select_all: "Tout sélectionné",
  present_start: "Diaporama", present_black: "Écran noir",
  vol_up: "Volume +", vol_down: "Volume −", vol_mute: "Muet", media_play_pause: "Lecture / Pause",
};

// Délégation globale pour tous les boutons [data-shortcut], y compris ceux ajoutés dynamiquement.
document.addEventListener("click", (e) => {
  const btn = e.target.closest?.("[data-shortcut]");
  if (!btn) return;
  const name = btn.dataset.shortcut;
  send({ t: "shortcut", name });
  haptic();
  toast(SHORTCUT_LABELS[name] || name, 900);
});

const fsBtn = $("#btn-fullscreen");
if (!document.documentElement.requestFullscreen) {
  fsBtn.hidden = true;
} else {
  fsBtn.addEventListener("click", () => {
    const root = document.documentElement;
    if (document.fullscreenElement) document.exitFullscreen?.();
    else root.requestFullscreen().catch(() => toast("Plein écran indisponible"));
  });
}

// Wake Lock : empêche l'écran du téléphone de s'éteindre pendant l'utilisation.
let wakeLock = null;
async function syncWakeLock() {
  if (!("wakeLock" in navigator)) return;
  if (!settings.wakeLock || document.visibilityState !== "visible") {
    if (wakeLock) {
      try { await wakeLock.release(); } catch (_) {}
      wakeLock = null;
    }
    return;
  }
  if (wakeLock) return;
  try {
    wakeLock = await navigator.wakeLock.request("screen");
    wakeLock.addEventListener("release", () => { wakeLock = null; });
  } catch (_) {
    wakeLock = null;
  }
}
document.addEventListener("visibilitychange", syncWakeLock);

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

initSettingsDialog({ onWakeLockChange: syncWakeLock, onToast: toast });
initPad();
initKeyboard();
initMaths();
initSketch();
initClips();
initTabs();
syncWakeLock();
start();
