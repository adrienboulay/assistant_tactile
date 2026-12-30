// Navigation entre onglets. Émet l'événement « view:shown » (detail = nom de la vue).
import { $, toast } from "./ui.js";

function show(name) {
  document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== `view-${name}`; });
  document.querySelectorAll(".tab[data-view]").forEach((t) => {
    const active = t.dataset.view === name;
    t.classList.toggle("active", active);
    t.setAttribute("aria-selected", String(active));
  });
  try { localStorage.setItem("at.tab", name); } catch (_) {}
  document.dispatchEvent(new CustomEvent("view:shown", { detail: name }));
}

export function initTabs() {
  document.querySelectorAll(".tab").forEach((tab) =>
    tab.addEventListener("click", () => {
      if (tab.classList.contains("soon")) toast("Disponible dans une prochaine étape");
      else show(tab.dataset.view);
    })
  );
  let initial = "pad";
  try { initial = localStorage.getItem("at.tab") || "pad"; } catch (_) {}
  show($(`#view-${initial}`) ? initial : "pad");
}
