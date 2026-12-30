// Onglet « Clips » : historique du presse-papiers du PC + envoi texte/photo + fenêtres et lanceurs.
import { getBaseUrl, getToken, isConnected, on, send } from "./connection.js";
import { $, el, haptic, toast } from "./ui.js";

const LONG_PRESS_MS = 500;
let clips = [];
let paused = false;
let actionClip = null;

/* ---------- Sous-onglets ---------- */
function showSub(name) {
  document.querySelectorAll("[data-sub]").forEach((b) => b.classList.toggle("active", b.dataset.sub === name));
  $("#sub-clipboard").hidden = name !== "clipboard";
  $("#sub-switch").hidden = name !== "switch";
  if (name === "switch") send({ t: "windows_get" });
}

/* ---------- Presse-papiers ---------- */
function formatTime(ts) {
  if (!ts) return "";
  return new Date(ts * 1000).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

function renderClips() {
  const list = $("#clip-list");
  const query = $("#clip-search").value.trim().toLowerCase();
  const shown = query ? clips.filter((c) => c.text.toLowerCase().includes(query)) : clips;
  list.replaceChildren(
    ...shown.map((c) => {
      const li = el("li", c.pinned ? "item pinned" : "item");
      li.dataset.id = c.id;
      li.append(el("div", "item-text", c.text + (c.more ? " …" : "")));
      li.append(el("div", "item-meta", (c.pinned ? "📌 Épinglé" : formatTime(c.ts))));
      return li;
    })
  );
  $("#clip-empty").hidden = shown.length > 0;
  $("#clip-empty").textContent = query ? "Aucun résultat." : "Copie du texte sur le PC : il apparaîtra ici.";
  const pauseBtn = $("#clip-pause");
  pauseBtn.textContent = paused ? "Reprendre" : "Pause";
  pauseBtn.classList.toggle("warn", paused);
  $("#clip-paused-banner").hidden = !paused;
}

function initClipList() {
  const list = $("#clip-list");
  let timer = 0, start = null, longPressed = false;

  list.addEventListener("pointerdown", (e) => {
    const li = e.target.closest("li[data-id]");
    if (!li) return;
    longPressed = false;
    start = { x: e.clientX, y: e.clientY };
    timer = setTimeout(() => {
      longPressed = true;
      haptic(25);
      openActions(+li.dataset.id);
    }, LONG_PRESS_MS);
  });
  list.addEventListener("pointermove", (e) => {
    if (start && Math.hypot(e.clientX - start.x, e.clientY - start.y) > 10) clearTimeout(timer);
  });
  const stop = () => { clearTimeout(timer); start = null; };
  list.addEventListener("pointerup", stop);
  list.addEventListener("pointercancel", stop); // le navigateur a pris la main pour défiler

  list.addEventListener("click", (e) => {
    const li = e.target.closest("li[data-id]");
    if (!li) return;
    if (longPressed) { longPressed = false; return; }
    if (!isConnected()) { toast("Pas connecté au PC"); return; }
    send({ t: "clip_paste", id: +li.dataset.id });
    haptic();
    li.classList.add("flash");
    setTimeout(() => li.classList.remove("flash"), 400);
    toast("Collé au curseur du PC", 900);
  });

  $("#clip-search").addEventListener("input", renderClips);
  $("#clip-pause").addEventListener("click", () => send({ t: "clips_pause", on: !paused }));
}

function openActions(id) {
  actionClip = clips.find((c) => c.id === id);
  if (!actionClip) return;
  $("#clip-act-preview").textContent = actionClip.text.slice(0, 120);
  $("#clip-act-pin").textContent = actionClip.pinned ? "Désépingler" : "Épingler";
  const dlg = $("#clip-actions");
  dlg.returnValue = ""; // Échap / clic hors du menu = aucune action
  dlg.showModal();
}

function initActions() {
  const dlg = $("#clip-actions");
  dlg.addEventListener("close", () => {
    if (!actionClip) return;
    if (dlg.returnValue === "pin") send({ t: "clip_pin", id: actionClip.id, on: !actionClip.pinned });
    else if (dlg.returnValue === "paste") send({ t: "clip_paste", id: actionClip.id });
    else if (dlg.returnValue === "delete") send({ t: "clip_delete", id: actionClip.id });
    actionClip = null;
  });
}

/* ---------- Fenêtres & lanceurs ---------- */
function renderWindows(items) {
  const list = $("#win-list");
  list.replaceChildren(
    ...items.map((w) => {
      const li = el("li", "item");
      li.dataset.hwnd = w.hwnd;
      li.append(el("div", "item-text one-line", w.title));
      li.append(el("div", "item-meta", w.app));
      return li;
    })
  );
  $("#win-empty").hidden = items.length > 0;
}

function renderLaunchers(items) {
  const icons = { app: "▣", folder: "📁", url: "🌐" };
  $("#launchers").replaceChildren(
    ...items.map((l) => {
      const b = el("button", "btn launcher");
      b.dataset.id = l.id;
      b.append(el("span", "launcher-icon", icons[l.kind] || "▣"), el("span", "", l.label));
      return b;
    })
  );
  $("#launchers-empty").hidden = items.length > 0;
}

function initSwitch() {
  $("#win-list").addEventListener("click", (e) => {
    const li = e.target.closest("li[data-hwnd]");
    if (!li) return;
    send({ t: "window_focus", hwnd: +li.dataset.hwnd });
    haptic();
    toast("Fenêtre au premier plan", 900);
  });
  $("#launchers").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-id]");
    if (!b) return;
    send({ t: "launch", id: b.dataset.id });
    haptic();
    toast(`Ouverture : ${b.textContent.trim()}`, 1200);
  });
  $("#win-refresh").addEventListener("click", () => send({ t: "windows_get" }));
}

function initSendToPc() {
  const input = $("#clip-send-text");
  const btnPaste = $("#clip-send-paste");
  const btnCopy = $("#clip-send-copy");
  const photoInput = $("#clip-photo-input");
  if (!input || !btnPaste || !btnCopy || !photoInput) return;

  function sendText(mode) {
    const text = input.value;
    if (!text) { toast("Écris d'abord du texte", 1200); return; }
    if (!isConnected()) { toast("Pas connecté au PC"); return; }
    send(mode === "paste" ? { t: "insert", text, left: 0 } : { t: "clip_copy", text });
    input.value = "";
    haptic();
    toast(mode === "paste" ? "Texte collé sur le PC" : "Texte copié sur le PC", 1200);
  }

  btnPaste.addEventListener("click", () => sendText("paste"));
  btnCopy.addEventListener("click", () => sendText("copy"));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); sendText("paste"); }
  });

  photoInput.addEventListener("change", async () => {
    const file = photoInput.files?.[0];
    photoInput.value = "";
    if (!file) return;
    if (!isConnected()) { toast("Pas connecté au PC"); return; }
    toast("Envoi de la photo…", 1800);
    try {
      const res = await fetch(`${getBaseUrl()}/api/image?mode=paste&any=1`, {
        method: "POST",
        headers: { "Content-Type": file.type || "application/octet-stream", "X-Token": getToken() },
        body: file,
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.ok) { haptic(); toast("Photo collée au curseur du PC", 1800); }
      else toast(data.error || `Échec (${res.status})`, 2500);
    } catch (_) {
      toast("PC injoignable", 2000);
    }
  });
}

export function initClips() {
  document.querySelectorAll("[data-sub]").forEach((b) => b.addEventListener("click", () => showSub(b.dataset.sub)));
  initSendToPc();
  initClipList();
  initActions();
  initSwitch();

  on("clips", (msg) => { clips = msg.items || []; paused = !!msg.paused; renderClips(); });
  on("windows", (msg) => renderWindows(msg.items || []));
  on("launchers", (msg) => renderLaunchers(msg.items || []));
  // À l'affichage de l'onglet : rafraîchir les fenêtres si la section est visible.
  document.addEventListener("view:shown", (e) => {
    if (e.detail === "clips" && !$("#sub-switch").hidden) send({ t: "windows_get" });
  });
  on("open", () => { if (!$("#view-clips").hidden && !$("#sub-switch").hidden) send({ t: "windows_get" }); });
  renderClips();
}
