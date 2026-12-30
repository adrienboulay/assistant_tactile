// Connexion au PC : envoi, réception par type de message, reconnexion automatique.
//
// Le téléphone garde le PC en mémoire : le jeton et les adresses connues du PC (nom fixe
// « …-tactile.local » + IP des réseaux vus) sont enregistrés. Si l'adresse actuelle ne
// répond plus (changement de réseau), les autres sont essayées automatiquement.
import { setStatus } from "./ui.js";

const store = {
  get(key, fallback) {
    try { const v = localStorage.getItem(key); return v === null ? fallback : JSON.parse(v); } catch (_) { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) {}
  },
};

const urlToken = new URLSearchParams(location.search).get("k");
let token = urlToken || store.get("at.token", "");
const handlers = new Map();
let ws = null;
let retryDelay = 500;
let retryTimer = 0;
let unauthorized = false;
let pingId = 0;
const pingSent = new Map();

// Adresses à essayer : celle de la page d'abord, puis celles mémorisées.
let hosts = [location.host, ...store.get("at.hosts", []).filter((h) => h !== location.host)];
let hostIndex = 0;
let currentHost = location.host;
let failures = 0;

/** Abonnement aux messages du serveur : on("clips", (msg) => …). */
export function on(type, fn) {
  if (!handlers.has(type)) handlers.set(type, []);
  handlers.get(type).push(fn);
}

function emit(type, msg) {
  for (const fn of handlers.get(type) || []) {
    try { fn(msg); } catch (err) { console.error(err); }
  }
}

export function send(obj) {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj));
}

export const isConnected = () => !!ws && ws.readyState === WebSocket.OPEN;
export const getToken = () => token;
export const getCurrentHost = () => currentHost;
/** Adresse HTTP du PC actuellement joint (peut différer de celle de la page). */
export const getBaseUrl = () => `${location.protocol}//${currentHost}`;
export function resetHosts() {
  try { localStorage.removeItem("at.hosts"); } catch (_) {}
  hosts = [location.host];
  hostIndex = 0;
  currentHost = location.host;
}

function sendPing() {
  const id = ++pingId;
  pingSent.set(id, performance.now());
  if (pingSent.size > 10) pingSent.delete(pingSent.keys().next().value);
  send({ t: "ping", id });
}

/** Diagnostic : envoie un message au journal du PC (par HTTP, même si le WebSocket échoue). */
let reported = 0;
export function report(text) {
  if (reported++ > 30 || !token) return;
  try {
    fetch("/api/clientlog", {
      method: "POST",
      headers: { "Content-Type": "text/plain", "X-Token": token },
      body: `${text} | page=${location.host} | app=${navigator.standalone ? "icône" : "Safari"} | ${navigator.userAgent.slice(0, 120)}`,
    }).catch(() => {});
  } catch (_) {}
}
window.addEventListener("error", (e) => report(`Erreur JS : ${e.message} (${(e.filename || "").split("/").pop()}:${e.lineno})`));
window.addEventListener("unhandledrejection", (e) => report(`Erreur JS (promesse) : ${e.reason}`));

function rememberAddresses(items) {
  const known = [];
  for (const item of items || []) {
    try { known.push(new URL(item.url).host); } catch (_) {}
  }
  if (!known.length) return;
  store.set("at.hosts", known);
  hosts = [location.host, ...known.filter((h) => h !== location.host)];
  hostIndex = Math.max(0, hosts.indexOf(currentHost));
}

function showOffline(show) {
  const el = document.querySelector("#offline-hint");
  if (el) el.hidden = !show;
}

function connect() {
  if (unauthorized) return;
  if (retryTimer) { clearTimeout(retryTimer); retryTimer = 0; }
  const host = hosts[hostIndex] || location.host;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const sock = new WebSocket(`${proto}://${host}/ws?k=${encodeURIComponent(token)}`);
  ws = sock;
  setStatus("connecting", failures ? "Recherche du PC…" : "Connexion…");
  // Une adresse d'un autre réseau peut rester « en attente » longtemps : on abandonne pour
  // essayer la suivante. Un nom « .local » peut mettre plusieurs secondes à être trouvé par
  // l'iPhone : on lui laisse plus de temps.
  const limit = host.includes(".local") ? 10000 : 4000;
  setTimeout(() => { if (sock === ws && sock.readyState === WebSocket.CONNECTING) sock.close(); }, limit);

  sock.onopen = () => {
    if (sock !== ws) { sock.close(); return; }
    if (failures) report(`WebSocket connecté vers ${host} après ${failures} échec(s)`);
    retryDelay = 500;
    failures = 0;
    currentHost = host;
    store.set("at.token", token); // l'icône de l'écran d'accueil s'en souviendra
    // En mode PWA installée, retirer ?k=... de l'URL visible (inutile une fois mémorisé).
    const isStandalone = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
    if (isStandalone && new URLSearchParams(location.search).has("k")) {
      const clean = new URL(location.href);
      clean.searchParams.delete("k");
      try { history.replaceState(null, "", clean.pathname + clean.search + clean.hash); } catch (_) {}
    }
    showOffline(false);
    setStatus("online", "Connecté");
    sendPing();
    emit("open", {});
  };
  sock.onmessage = (ev) => {
    if (sock !== ws) return;
    let msg;
    try { msg = JSON.parse(ev.data); } catch (_) { return; }
    if (msg.t === "pong" && pingSent.has(msg.id)) {
      const rtt = Math.round(performance.now() - pingSent.get(msg.id));
      pingSent.delete(msg.id);
      setStatus("online", `Connecté · ${rtt} ms`);
      return;
    }
    if (msg.t === "addresses") rememberAddresses(msg.items);
    if (typeof msg.t === "string") emit(msg.t, msg);
  };
  sock.onclose = (ev) => {
    if (sock !== ws) return; // ancien socket déjà remplacé
    ws = null;
    if (ev.code === 4401) {
      unauthorized = true;
      setStatus("unauthorized", "Non autorisé — rouvre le lien depuis la page « Connecter mon téléphone » du PC");
      return;
    }
    failures++;
    if (failures <= 6) report(`WebSocket échoue vers ${host} (code ${ev.code}, essai ${failures}, adresses connues : ${hosts.join(", ")})`);
    // Basculement immédiat vers l'adresse suivante (ex. LAN ↔ Tailscale).
    if (hosts.length > 1) hostIndex = (hostIndex + 1) % hosts.length;
    if (failures >= Math.max(4, hosts.length * 2)) {
      showOffline(true);
      setStatus("offline", "PC introuvable — nouvel essai…");
    } else {
      setStatus("offline", "Déconnecté — reconnexion…");
    }
    retryTimer = setTimeout(() => { retryTimer = 0; connect(); }, retryDelay);
    retryDelay = Math.min(retryDelay * 2, 3000);
  };
}

/** Page ouverte via le nom « .local » : on demande au PC son adresse IP actuelle (par la
 *  connexion HTTP déjà établie) pour s'y connecter directement, sans nouvelle résolution du nom. */
async function preferIpAddress() {
  if (!location.hostname.endsWith(".local")) return;
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 5000);
    const res = await fetch("/api/where", {
      cache: "no-store",
      headers: { "X-Token": token },
      signal: ctrl.signal,
    });
    clearTimeout(timer);
    const data = await res.json();
    const ipHosts = (data.ips || []).map((ip) => `${ip}:${data.port}`);
    if (ipHosts.length) {
      hosts = [...ipHosts, ...hosts.filter((h) => !ipHosts.includes(h))];
      hostIndex = 0;
    }
  } catch (_) { /* on garde le nom .local */ }
}

export async function start() {
  if (!token) {
    unauthorized = true;
    setStatus("unauthorized", "Jeton manquant — ouvre le lien de la page « Connecter mon téléphone » du PC");
    return;
  }
  setStatus("connecting", "Connexion…");
  await preferIpAddress();
  connect();
  setInterval(sendPing, 2000);
  // Reconnexion immédiate au retour sur l'app (écran rallumé, etc.)
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && !ws && !unauthorized) { retryDelay = 500; connect(); }
  });
}
