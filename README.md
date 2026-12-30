<div align="center">

# Assistant tactile

**Transforme ton téléphone ou ta tablette en extension tactile locale de ton PC.**  
Trackpad avec inertie, clavier de maths intelligent avec reconnaissance manuscrite hors-ligne, croquis & stylet virtuel natif Windows, presse-papiers bidirectionnel et télécommande de présentation — **sans cloud, sans compte, sans abonnement et sans app à télécharger**.

[![Tests](https://github.com/adrienboulay/assistant_tactile/actions/workflows/tests.yml/badge.svg)](https://github.com/adrienboulay/assistant_tactile/actions/workflows/tests.yml)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-WebSocket-009688?logo=fastapi&logoColor=white)
![PWA](https://img.shields.io/badge/Client-PWA%20Mobile-2459C2)
![Coût 0 €](https://img.shields.io/badge/Cloud%20%2F%20Coût-0%20€-187a42)

</div>

---

## Pourquoi Assistant tactile ?

En cours, en bibliothèque, en déplacement ou dans le train, travailler sur un PC portable sans souris ni tablette graphique crée des frictions permanentes : saisir des symboles mathématiques, annoter un document Word, faire un schéma rapide, transférer une photo du tableau ou naviguer entre ses fenêtres.

**Assistant tactile** transforme l'écran que tu as déjà dans ta poche en un compagnon réactif servi directement en local par ton PC :

- **Zéro infrastructure payante** : le serveur tourne sur ton PC, rien ne passe par un serveur tiers.
- **Zéro store** : une simple PWA ajoutée à l'écran d'accueil de ton iPhone ou Android.
- **Connexion fiable partout** : support natif de **Tailscale** (Wi-Fi, Eduroam, 4G/5G), repli **mDNS `.local`** et partage de connexion iPhone.
- **Pensé pour la confidentialité** : jeton par défaut, anti-brute-force, anti-CSRF/DNS-rebinding, filtrage des mots de passe du presse-papiers et IA en mode **BYOK** (ta propre clé API ou Ollama en local).

---

## Fonctionnalités principales

### 1. Pad, Scroll & Mode Présentation
- Trackpad réactif avec accélération, tap (clic G), tap 2 doigts (clic D), double-tap maintenu (glisser-déposer), feedback visuel discret (*ripple*).
- Défilement 2 doigts et bande dédiée `⇕` avec **inertie type iOS**.
- **Raccourcis rapides personnalisables** (jusqu'à 12 boutons choisis depuis la console locale `/connexion` : Copier, Coller, Annuler, Rétablir, Sauver, Chercher, Onglets, Volume, Médias, Capture…).
- **Mode Présentation** intégré : grands boutons *Précédent / Suivant*, `F5 Diaporama`, `Écran noir`, `Échap` et **chronomètre**.

### 2. Onglet Maths & Reconnaissance manuscrite hors-ligne
- **3 modes intelligents** : **Texte** (Unicode + raccourcis exposant/indice adaptés au logiciel actif), **Équation** (format linéaire Word / OneNote / Google Docs tapé directement sans écraser le presse-papiers) et **LaTeX**.
- **Structures « calculatrice » imbricables** : exposant, indice, fraction, racine, racine n-ième, système, matrice, somme, intégrale.
- **Reconnaissance manuscrite locale (`✍`)** : gribouille un symbole maladroitement, l'algorithme **`$P` Point-Cloud** (pur JS, **< 2 ms**, 100 % hors-ligne, ~60 symboles intégrés) propose instantanément le **top-5**. Un bouton **`+ Apprendre`** mémorise *ton* écriture en `localStorage`.
- **Support ONNX optionnel** : charge automatiquement `models/symbols.onnx` si présent (script d'entraînement HASYv2 fourni dans [`outils/train_symbols_onnx.py`](outils/train_symbols_onnx.py)).
- **Favoris & récents** (`★ Mes raccourcis`) + rangée d'édition `← → ⌫ ␣ ↵ ⌨` avec répétition continue au maintien.

### 3. Clavier du téléphone en direct
Disponible sur tous les onglets via l'icône `⌨` : chaque caractère tapé part immédiatement au curseur du PC (correction automatique neutralisée), avec une barre dédiée pour **Tab**, les **flèches** et **Échap**.

### 4. Croquis, Stylet natif Windows & IA BYOK
- **Mode Image** : dessin au doigt ou au stylet (pression gérée, rejet de paume, canvas tampon hors-écran fluide), fond d'aperçu **Uni / Lignes / Grille** (non exporté), 4 couleurs, 3 épaisseurs, gomme, lasso **◌ Entourer**, export PNG recadré (**Copier** ou **Coller**).
- **Mode En direct sur le PC (Windows 10 1809+ / 11)** : stylet virtuel natif (`Synthetic Pointer`) avec pression, **surligneur intelligent dans Word** (COM exécuté hors boucle asyncio), gomme lasso, zone flashée à l'écran et mode **✋ Navigation** (la toile devient trackpad).
- **Transcription & schémas IA (`✨ IA`, BYOK)** : convertit un croquis en **LaTeX / Unicode / texte** ou un schéma en **Mermaid / SVG** via **Gemini**, **OpenAI** (ou tout endpoint compatible type **Ollama** local / OpenRouter / Groq) ou **Anthropic**.

### 5. Presse-papiers bidirectionnel & Switcher
- **PC → Téléphone** : historique des 50 derniers textes copiés (entrées confidentielles des gestionnaires de mots de passe filtrées sous Windows et macOS), recherche, épinglage persistant, pause, collage sans écraser ton presse-papiers actuel.
- **Téléphone → PC** : envoi direct de texte (**Coller / Copier**) et de **photos** (PNG/JPEG/WEBP, ex. tableau d'amphi, redimensionnement automatique).
- **Fenêtres & Lanceurs** : `Alt+Tab`, `Vue tâches`, `Bureau`, sélecteur de fenêtres ouvertes (Windows) et lanceurs personnalisés (le téléphone ne voit que les libellés).

### 6. Console locale `/connexion`, UX mobile & System Tray
- **Console locale (`http://127.0.0.1:8765/connexion`)** en 3 onglets : **Connexion** (QR, statut Tailscale, clients connectés, déconnexion globale, régénération du jeton), **Lanceurs & Raccourcis**, **IA (BYOK)**.
- **Wake Lock** (empêche l'écran du téléphone de s'éteindre), **thèmes Clair / Sombre / Auto**, **icônes SVG** et layout adapté aux **tablettes en paysage**.
- **Icône System Tray Windows** en mode arrière-plan (`pystray`).

---

## Compatibilité OS

| Fonctionnalité | Windows 10/11 | macOS | Linux |
| --- | :---: | :---: | :---: |
| Serveur local + Tailscale / mDNS (`.local`) + QR | ✅ Complet | ✅ Complet | ✅ Complet |
| Pad & Scroll, clics, raccourcis, mode Présentation | ✅ Complet | ✅ Complet\* | ✅ Complet\* |
| Clavier mobile en direct & onglet Maths | ✅ Complet | ✅ Complet (`NSWorkspace`) | ✅ Partiel |
| Reconnaissance manuscrite `$P` (pur JS) & ONNX optionnel | ✅ Complet | ✅ Complet | ✅ Complet |
| Croquis mode **Image** + Photo téléphone → PC | ✅ Complet | ✅ Complet (`NSPasteboard`) | ❌ Stub |
| Croquis mode **En direct** (stylet virtuel & surligneur Word) | ✅ Complet | ❌ Windows uniquement | ❌ Windows uniquement |
| Historique du presse-papiers (texte + confidentialité) | ✅ Complet | ✅ Complet (`NSPasteboard`) | ❌ Stub |
| Transcription IA (BYOK : Gemini / OpenAI / Ollama / Anthropic) | ✅ Complet | ✅ Complet | ✅ Complet |
| Sélecteur de fenêtres actives | ✅ Complet | ❌ Stub | ❌ Stub |
| Lanceurs (URL, app, dossier) | ✅ Complet | ✅ Via `open` | ✅ Via `xdg-open` |
| Icône System Tray (`--background`) | ✅ (`pystray`) | — | — |

\* Sous macOS, autorise ton terminal / Python dans *Réglages Système › Confidentialité et sécurité › Accessibilité* pour l'injection souris/clavier.

---

## Démarrage rapide

### Windows (installation en un clic)

Prérequis : Python 3.10+ ([python.org](https://www.python.org/downloads/)).

1. Double-clic sur **`installer.bat`** (crée `.venv`, installe les dépendances, configure le pare-feu Windows pour le réseau local et Tailscale uniquement, ajoute le démarrage automatique et crée l'icône Bureau).
2. Scanne le QR code sur **`http://127.0.0.1:8765/connexion`**, puis dans Safari / Chrome : **« Sur l'écran d'accueil »**.
3. Touche ensuite l'icône **Assistant** : elle retrouve ton PC toute seule.

Pour désinstaller : `installer.bat /retirer`.

### macOS / Linux

```bash
chmod +x lancer.sh
./lancer.sh
```

Le script crée `.venv` automatiquement (via `uv` si disponible, sinon `python3 -m venv`), installe `requirements.txt` et démarre le serveur.

### Options CLI

```bash
# Windows
.\.venv\Scripts\python.exe -m server.main [--port 8765] [--open] [--background]

# macOS / Linux
.venv/bin/python -m server.main [--port 8765] [--open]
```

| Option | Effet |
| --- | --- |
| `--port 9000` | Change le port d'écoute (défaut : `8765`) |
| `--host 0.0.0.0` | Interface d'écoute (défaut : toutes) |
| `--token monjeton` | Force un jeton (sinon celui de `config.local.json`) |
| `--open` | Ouvre automatiquement la console locale `/connexion` |
| `--background` | Lancement sans console, journal dans `assistant_tactile.log` |
| `--no-announce` | Désactive l'annonce mDNS `.local` |
| `--no-tray` | Désactive l'icône de la zone de notification Windows |

---

## Connexion partout avec Tailscale (Recommandé)

1. Installe **[Tailscale](https://tailscale.com/download)** (gratuit) sur ton PC et sur ton téléphone avec le même compte.
2. Active Tailscale sur les deux appareils et lance Assistant tactile.
3. Le serveur **détecte automatiquement** ton nom MagicDNS (`<pc>.<tailnet>.ts.net`) ou ton IP Tailscale (`100.x.y.z`) et l'affiche en **QR prioritaire** dans le terminal et sur `/connexion`.
4. Ajoute cette URL **une seule fois** à l'écran d'accueil :
   - PC sur **Eduroam / Wi-Fi public** + iPhone en **4G/5G** ? Connexion directe et chiffrée (WireGuard).
   - Même **Wi-Fi à la maison** ? Tailscale passe en direct P2P.
   - Si une adresse tombe, le client bascule immédiatement entre Tailscale et LAN.

Sans Tailscale, le serveur fonctionne aussi sur le **même Wi-Fi** (via `<nom-du-pc>-tactile.local` / mDNS) ou via le **partage de connexion iPhone** (Wi-Fi ou USB avec l'app gratuite Apple Devices sous Windows).

---

## Sécurité par conception

- **Authentification** : jeton aléatoire de 12 caractères généré localement et vérifié en temps constant (`secrets.compare_digest`) sur toutes les routes sensibles (`/ws`, `/api/image`, `/api/clientlog`, `/api/where`, `/api/ai/*`, `/api/symbols/*`).
- **Protection réseau & navigateur** :
  - **Rate-limiter par IP** borné en mémoire (`429` / `4429` après 10 échecs).
  - **Anti-CSRF & anti-DNS-rebinding** : les routes d'administration locales (`/connexion`, `/api/pairing`, `/api/settings`, `/api/launchers`, `/api/shortcuts`, `/api/ai/config`, `/api/token/regenerate`) rejettent tout header `Host` ou `Origin` externe et n'exposent jamais `Access-Control-Allow-Origin: *`.
  - **Lectures bornées** sur HTTP (anti-chunked DoS) et WebSocket (`ws_max_size=262144`).
  - **Schémas d'URL filtrés** (`http://` / `https://` uniquement pour les lanceurs et `ai.base_url`).
  - **Nettoyage de `?k=`** dans la barre d'adresse en mode PWA installée.
- **Pare-feu Windows** limité à `LocalSubnet` et `100.64.0.0/10` (Tailscale) — rien n'est exposé sur Internet.
- **Presse-papiers** : les copies marquées confidentielles par les gestionnaires de mots de passe (Bitwarden, 1Password, KeePass…) sont ignorées sous Windows et macOS.
- **BYOK** : ta clé API reste dans `config.local.json` (ignoré par git) et n'est jamais envoyée au téléphone.

---

## Architecture

```mermaid
flowchart LR
    Phone["Téléphone / Tablette (PWA)"]
    Phone -- "WebSocket /ws (Tailscale ou LAN)" --> App["FastAPI (server/app.py)"]
    Phone -- "HTTP POST (images, IA, symboles)" --> App
    Phone -. "Pur JS < 2 ms ($P)" .-> Rec["recognizer.js"]
    App --> Hub["Hub découplé (server/hub.py)"]
    Hub --> Proto["Liste blanche (protocol.py)"]
    Hub --> Input["InputBackend (pynput)"]
    Hub --> OS["os_backend (Win32 / macOS / stubs)"]
    Hub --> Clips["ClipService & Paste"]
    Hub --> Ink["InkSession (stylet + COM async)"]
    App --> AI["ai.py (BYOK / Ollama)"]
    App --> ONNX["symbol_ocr.py (optionnel)"]
    PC["Navigateur PC (127.0.0.1)"] -- "/connexion" --> App
```

```text
server/
  main.py               # Point d'entrée CLI, DPI awareness, ws_max_size, tray
  app.py                # FastAPI, WebSocket, APIs auth/locales, assets versionnés /v/<hash>/
  hub.py                # Cœur métier indépendant du transport (prêt pour Bluetooth LE)
  transport.py          # Abstraction Connection / WebSocketConnection
  protocol.py           # Validation stricte en liste blanche
  security.py           # RateLimiter borné, read_body_limited, is_weak_token
  config.py             # Config personnelle (config.local.json, modèle dans config.example.json)
  clips.py, paste.py    # Historique presse-papiers + Clipboard Swap & Paste
  images.py             # Validation et conversion PNG/JPEG/WEBP → DIB + PNG
  ink.py                # Dessin en direct, zone, gomme, surligneur async
  ai.py                 # Transcription IA BYOK (Gemini / OpenAI / Ollama / Anthropic)
  symbol_ocr.py         # Inférence ONNX optionnelle pour symboles manuscrits
  network.py            # Détection LAN, partage iPhone et Tailscale (MagicDNS / 100.x)
  discovery.py          # Annonce Bonjour/mDNS via zeroconf
  tray.py               # Icône zone de notification Windows (pystray)
  pages/connexion.html  # Console locale (QR, Tailscale, lanceurs, raccourcis, IA)
  input_backend/        # Abstraction clavier/souris (pynput)
  os_backend/           # Win32 complet + NSPasteboard / NSWorkspace macOS + stubs Linux
web/                    # Client PWA vanilla JS/CSS (Pad, Maths + $P, Croquis, Clips, Clavier)
outils/                 # Scripts PowerShell Windows + entraînement ONNX HASYv2
tests/                  # Suite pytest (62 tests, CI Ubuntu & Windows)
```

Voir [`ARCHITECTURE.md`](ARCHITECTURE.md) pour la vision produit et [`config.example.json`](config.example.json) pour le modèle de configuration.

---

## Tests & CI

```bash
# macOS / Linux
.venv/bin/python -m pytest -v

# Windows
.\.venv\Scripts\python.exe -m pytest -v
```

La suite comprend **62 tests** Python (exécutés automatiquement sur `ubuntu-latest` et `windows-latest` via [`.github/workflows/tests.yml`](.github/workflows/tests.yml)) ainsi que la validation syntaxique et fonctionnelle des modules JS.

---

## Feuille de route

- [x] **Étape 1** — Socle réseau, mDNS `.local`, QR, WebSocket, Pad & Scroll à inertie.
- [x] **Étape 2** — Presse-papiers multi-éléments, épingles, lanceurs & switcher de fenêtres.
- [x] **Étape 3** — Maths 3 modes, clavier mobile en direct, croquis image & stylet virtuel Windows.
- [x] **Étape 4** — Transcription manuscrite & schémas par IA (BYOK + Ollama local).
- [x] **Connectivité & Finitions** — Tailscale natif, console locale `/connexion`, System Tray Windows, sécurité renforcée, reconnaissance manuscrite **`$P` hors-ligne** (+ support ONNX optionnel).
- [ ] **Prochaine étape possible** — Transport **Bluetooth LE** (100 % hors-ligne sans réseau commun, en s'appuyant sur `server/transport.py`).

---

<details>
<summary><strong>Dépannage</strong></summary>

- **« Non autorisé »** : le jeton a changé → rouvre `http://127.0.0.1:8765/connexion` sur le PC et rescanne le QR.
- **La page ne charge pas** : vérifie que Tailscale est actif sur les deux appareils (ou qu'ils partagent le même Wi-Fi), que le pare-feu Windows est configuré (`installer.bat`), ou essaie une adresse IP de secours.
- **Le curseur ne bouge pas dans une fenêtre administrateur (Windows)** : blocage UIPI ; lance le serveur depuis un terminal administrateur si nécessaire.
- **Rien ne se passe quand je bouge le pad (macOS)** : active l'autorisation *Accessibilité* pour ton terminal / Python.
- **Jeton faible signalé** : clique sur **« Régénérer le jeton »** dans `/connexion`.
- **Débogage** : consulte `assistant_tactile.log` (mode `--background`).

</details>
