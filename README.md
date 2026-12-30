# Assistant tactile

Utilise ton téléphone ou ta tablette comme extension tactile de ton PC : **trackpad**, **zone de défilement avec inertie**, **télécommande Copier / Coller / Annuler / Capture**, **clavier de maths** (Texte / Équation / LaTeX), **clavier mobile en direct**, **croquis & stylet natif Windows**, **historique du presse-papiers** et **sélecteur de fenêtres / lanceurs**.

Zéro cloud, zéro compte, zéro abonnement, aucune application à télécharger sur le téléphone (interface web / PWA servie localement).

---

## Compatibilité OS

| Fonctionnalité | Windows 10/11 | macOS | Linux |
| --- | :---: | :---: | :---: |
| Serveur local + Tailscale / mDNS (`.local`) + QR | ✅ Complet | ✅ Complet | ✅ Complet |
| Pad & Scroll, clics, raccourcis, mode Présentation | ✅ Complet | ✅ Complet* | ✅ Complet* |
| Clavier mobile en direct & onglet Maths | ✅ Complet | ✅ Complet (`NSWorkspace`) | ✅ Partiel |
| Croquis mode **Image** + Photo téléphone → PC | ✅ Complet | ✅ Complet (`NSPasteboard`) | ❌ Stub |
| Croquis mode **En direct** (stylet virtuel & surligneur Word) | ✅ Complet | ❌ Windows uniquement | ❌ Windows uniquement |
| Historique du presse-papiers (texte + confidentialité) | ✅ Complet | ✅ Complet (`NSPasteboard`) | ❌ Stub |
| Transcription IA (BYOK : Gemini / OpenAI / Ollama / Anthropic) | ✅ Complet | ✅ Complet | ✅ Complet |
| Sélecteur de fenêtres actives | ✅ Complet | ❌ Stub | ❌ Stub |
| Lanceurs (URL, app, dossier) | ✅ Complet | ✅ Via `open` | ✅ Via `xdg-open` |
| Icône System Tray (`--background`) | ✅ (`pystray`) | — | — |

\* Sous macOS, autorise le terminal / Python dans *Réglages Système › Confidentialité et sécurité › Accessibilité* pour l'injection souris/clavier.

---

## Installation rapide

### Windows (installation complète, une seule fois)

Prérequis : Python 3.10+ ([python.org](https://www.python.org/downloads/)). L'installateur ouvre la page de téléchargement s'il manque.

1. Double-clic sur **`installer.bat`**, accepte la fenêtre Windows (pare-feu limité au réseau local et à Tailscale uniquement).
   - Crée `.venv`, installe `requirements.txt`, configure le pare-feu (TCP `8765` pour `LocalSubnet` + `100.64.0.0/10`, UDP `5353` mDNS pour `LocalSubnet`), ajoute le démarrage automatique et crée l'icône **Assistant tactile** sur le Bureau.
2. Sur l'iPhone : scanne le QR code de la page **« Connecter mon téléphone »** qui s'ouvre, puis dans Safari : **Partager › « Sur l'écran d'accueil »**.
3. Touche l'icône **Assistant** : elle retrouve ton PC automatiquement.

**Désinstaller (Windows)** : `installer.bat /retirer` (supprime démarrage automatique, icône Bureau et règles de pare-feu), puis supprime le dossier.

### macOS / Linux

```bash
chmod +x lancer.sh
./lancer.sh
```

Le script crée `.venv` automatiquement (via `uv` s'il est installé, sinon `python3 -m venv`), installe les dépendances et démarre le serveur.

---

## Lancement manuel & options CLI

- **Windows** : double-clic sur **`lancer.bat`**
- **Tous OS** :

```bash
# Windows
.\.venv\Scripts\python.exe -m server.main

# macOS / Linux
.venv/bin/python -m server.main
```

| Option | Effet |
| --- | --- |
| `--port 9000` | Change le port d'écoute (défaut : `8765`) |
| `--host 0.0.0.0` | Interface d'écoute (défaut : toutes) |
| `--token monjeton` | Force un jeton (sinon celui de `config.local.json`) |
| `--open` | Ouvre automatiquement la page « Connecter mon téléphone » |
| `--background` | Lancement discret sans console, journal dans `assistant_tactile.log` |
| `--no-announce` | Désactive l'annonce mDNS `.local` (utile pour les tests) |
| `--no-tray` | Désactive l'icône de la zone de notification Windows |

Le terminal affiche le QR code, le nom fixe `.local` et les adresses IP de secours ; il se réactualise automatiquement lors des changements de réseau.

---

## Comment ça se connecte tout seul

### Connexion partout avec Tailscale (Recommandé)

1. Installe l'application gratuite **[Tailscale](https://tailscale.com/download)** sur ton PC et sur ton téléphone (même compte personnel gratuit).
2. Active Tailscale sur les deux appareils et lance Assistant tactile.
3. Le serveur **détecte automatiquement** ton nom MagicDNS (`<pc>.<tailnet>.ts.net`) ou ton IP Tailscale (`100.x.y.z`), l'affiche en **QR prioritaire** dans le terminal et sur `/connexion`, et exclut cette IP de l'annonce mDNS `.local`.
4. Scanne ce QR **une seule fois**, puis ajoute l'app à l'écran d'accueil :
   - PC sur **Eduroam / Wi-Fi public** + iPhone en **4G/5G** ? Ça se connecte en direct, sans partage de connexion.
   - Même **Wi-Fi à la maison** ? Tailscale négocie automatiquement le chemin local (faible latence).
   - Si une adresse tombe (changement de réseau), le téléphone bascule immédiatement vers l'autre (Tailscale ↔ LAN).

### Sans Tailscale (réseau local / partage de connexion)

- Le PC s'annonce sous un **nom fixe** `<nom-du-pc>-tactile.local` (Bonjour / mDNS, natif sur iPhone) et conserve un **jeton fixe** dans `config.local.json`.
- Téléphone et PC doivent partager un réseau : **même Wi-Fi**, ou PC connecté au **partage de connexion de l'iPhone**.
- Si le PC change de réseau, l'iPhone bascule automatiquement sur les autres adresses connues (et la page `/api/where` fournit directement l'IP courante pour éviter les délais de résolution `.local`).
- **Sécurité** : le jeton protège toutes les routes sensibles (`/ws`, `/api/image`, `/api/clientlog`, `/api/where`, `/api/ai/*`), un **rate-limiter par IP** bloque les tentatives répétées (`429` / `4429`), les lectures HTTP/WebSocket sont bornées (protection chunked DoS), le jeton `?k=` est nettoyé de l'URL en mode PWA installée, la console `/connexion` et l'API de configuration ne sont accessibles qu'en local (`127.0.0.1` / `::1`) avec gestion des sessions actives et régénération du jeton, et le pare-feu Windows n'autorise que `LocalSubnet` et Tailscale (`100.64.0.0/10`).

### Partage de connexion iPhone (fac, train, Wi-Fi public…)

- **En Wi-Fi** : iPhone › *Réglages › Partage de connexion* › activer ; connecte le PC au Wi-Fi de l'iPhone.
- **Par câble USB** : sur Windows, installe une fois l'app gratuite **Apple Devices** (Microsoft Store), branche l'iPhone, touche « Faire confiance » et active le partage de connexion.

---

## Fonctionnalités

### 1. Pad & Scroll
| Zone | Geste | Action PC |
| --- | --- | --- |
| Trackpad | glisser 1 doigt | déplacer le curseur (accéléré) |
| Trackpad | tap | clic gauche |
| Trackpad | tap 2 doigts | clic droit |
| Trackpad | double-tap maintenu | glisser-déposer |
| Trackpad | glisser 2 doigts | défilement (avec inertie) |
| Bande `⇕` | glisser | défilement (avec inertie) |
| Clic G | maintenir | bouton gauche maintenu |
| Copier / Coller / Annuler | tap | `Ctrl+C`/`Cmd+C`, `Ctrl+V`/`Cmd+V`, `Ctrl+Z`/`Cmd+Z` |
| Capture | tap | Outil Capture d'écran (`Win+Shift+S` sous Windows) |

Fonctionnalités ajoutées : **raccourcis rapides personnalisables** (depuis `/connexion`), **mode Présentation** (Précédent / Suivant, `F5`, `Échap`, Écran noir, chrono intégré), **feedback tactile visuel** (ripple au tap), **Wake Lock** (empêche l'écran du téléphone de s'éteindre), **thèmes Clair / Sombre / Auto** et **icônes SVG**.

### 2. Onglet Maths
Trois modes : **Texte** (Unicode + raccourci exposant/indice adapté à l'app active), **Équation** (format linéaire Word/OneNote & Google Docs, tapé directement sans toucher au presse-papiers) et **LaTeX** (Overleaf, Markdown…).

- Structures « calculatrice » imbricables : Exposant, Indice, Fraction, Racine, Racine n-ième, Système, Matrice, Somme, Intégrale.
- **★ Mes raccourcis** : favoris (appui long pour épingler) + derniers symboles et structures utilisés.
- **✍ Reconnaissance manuscrite locale** : dessine un symbole maladroitement dans le mini-pad (algorithme **`$P`** en pur JS, **< 2 ms**, 100 % hors-ligne, ~60 symboles maths), choisis parmi le **top-5**, et apprends tes propres tracés (`+ Apprendre`, mémorisés en `localStorage`). Support **ONNX optionnel** si tu places un modèle `models/symbols.onnx` + `models/labels.json` entraîné via `outils/train_symbols_onnx.py`.
- Rangée d'édition `← → ⌫ ␣ ↵ ⌨` avec répétition sur appui maintenu.
- Sur Windows, la détection automatique de la fenêtre active sélectionne le bon raccourci (Word/OneNote/PowerPoint : `Ctrl+Maj+=`, Google Docs : `Ctrl+.`, LibreOffice : `Ctrl+Maj+P`) et bloque l'envoi dans les logiciels non reconnus.

### 3. Clavier du téléphone (tous les onglets)
Le bouton `⌨` ouvre le clavier mobile : chaque caractère part immédiatement au curseur du PC (correction automatique neutralisée), avec une barre dédiée pour **Tab**, les **flèches** et **Échap**.

### 4. Onglet Croquis
- **Mode Image** : dessin au doigt ou au stylet (pression gérée, rejet de paume, canvas tampon hors-écran), fond d'aperçu **Uni / Lignes / Grille** (non exporté), 4 couleurs, 3 épaisseurs, gomme, lasso **◌ Entourer**, annulation, export PNG recadré (**Copier** ou **Coller** au curseur), et **✨ IA (BYOK)** pour transcrire une formule/texte en **LaTeX / Unicode** ou un schéma en **Mermaid / SVG**.
- **Mode En direct sur le PC (Windows 10 1809+ / 11)** : stylet virtuel natif (`Synthetic Pointer`) avec pression, surligneur intelligent dans Word (COM exécuté hors boucle asyncio), gomme lasso, confirmation par `<dialog>` stylisée et mode **✋ Navigation** (la toile devient un trackpad). La zone est centrée sur le curseur et flashée visuellement à l'écran.

### 5. Onglet Clips & Switch
- **Envoyer vers le PC** : envoi direct de texte (Coller / Copier) ou de **photo** (JPEG/PNG/WEBP redimensionnée automatiquement) depuis le téléphone vers le PC.
- **Presse-papiers** : historique des 50 derniers textes copiés (ignorant les entrées confidentielles des gestionnaires de mots de passe sous Windows et macOS), recherche, épinglage persistant, bouton **Pause**, collage sans écraser le presse-papiers courant.
- **Fenêtres & apps** : `Alt+Tab`, `Vue tâches`, `Bureau`, lanceurs personnalisés (libellés seuls exposés au téléphone), liste des fenêtres ouvertes (Windows).

---

## Configuration (`config.local.json`)

Créée automatiquement au premier lancement à la racine du projet (ignorée par git). Un modèle est disponible dans [`config.example.json`](config.example.json).

```json
{
  "token": "change-me-or-remove-to-autogenerate",
  "launchers": [
    { "id": "notepad", "label": "Bloc-notes", "kind": "app", "target": "notepad.exe" },
    { "id": "cours", "label": "Cours", "kind": "folder", "target": "%USERPROFILE%\\Documents\\Cours" },
    { "id": "moodle", "label": "Moodle", "kind": "url", "target": "https://moodle.exemple.fr" }
  ],
  "pinned": []
}
```

- `token` : jeton fixe (généré automatiquement s'il est absent).
- `kind` : `app`, `folder`, ou `url` (`http://` / `https://` uniquement).
- `pinned` : géré automatiquement par l'application.

---

## Architecture résumée

```text
server/
  main.py               # Point d'entrée CLI, DPI awareness, lancement uvicorn
  app.py                # FastAPI, WebSocket /ws, API pairing/image/where/clientlog, assets versionnés /v/<hash>/
  hub.py                # Cœur métier indépendant du transport (prêt pour Bluetooth LE)
  transport.py          # Abstraction Connection / WebSocketConnection
  protocol.py           # Validation stricte en liste blanche des messages entrants
  config.py             # Chargement/sauvegarde sûre de config.local.json
  clips.py              # Surveillance presse-papiers + collage/insertion
  clipboard_history.py  # Historique en mémoire + épingles persistantes
  paste.py              # Stratégie Clipboard Swap & Paste avec verrou & restauration différée
  images.py             # Validation et conversion PNG → DIB + PNG via Pillow
  ink.py                # Session de dessin en direct (zone, stylet, gomme, surligneur)
  targets.py            # Détection de la fenêtre active et des raccourcis sûrs
  launchers.py          # Exécution multi-OS des lanceurs configurés
  network.py            # Détection IPv4 locales et nom fixe mDNS
  discovery.py          # Annonce Bonjour/mDNS via zeroconf
  banner.py             # Affichage QR terminal et adresses téléphone
  pages/connexion.html  # Page locale « Connecter mon téléphone »
  input_backend/        # Abstraction clavier/souris (pynput)
  os_backend/           # Implémentations Win32 complètes + adaptations macOS / stubs Linux
web/                    # Client PWA vanilla JS/CSS (Pad, Maths, Croquis, Clips, Clavier)
outils/                 # Scripts PowerShell Windows (pare-feu, raccourcis, démarrage auto)
tests/                  # Suite pytest (44 tests)
```

Voir [`ARCHITECTURE.md`](ARCHITECTURE.md) pour la vision produit et les contraintes fondatrices.

---

## Tests

```bash
# Windows
.\.venv\Scripts\python.exe -m pytest -v

# macOS / Linux
.venv/bin/python -m pytest -v
```

---

## Feuille de route (cf. `ARCHITECTURE.md`)

- [x] **Étape 1 — Socle Réseau & Pad/Scroll** : serveur local, mDNS `.local`, QR, WebSocket temps réel, trackpad, scroll à inertie, raccourcis.
- [x] **Étape 2 — Presse-papiers Multi-Éléments & Switcher d'Apps** : historique synchronisé, épingles, pause, détection confidentialité (Windows), lanceurs et fenêtres.
- [x] **Étape 3 — Maths, Symboles & Croquis** : clavier maths 3 modes avec structures imbricables, clavier mobile en direct, croquis image et stylet virtuel natif Windows (pression + surligneur Word).
- [x] **Étape 4 — Transcription & Schémas par IA (BYOK)** : envoi d'un tracé manuscrit ou schéma vers Gemini / OpenAI (ou Ollama local) / Anthropic avec la clé API de l'utilisateur (texte propre / LaTeX / Unicode / Mermaid / SVG).

## Tests & CI

La suite comprend **58 tests** (`pytest -v`) exécutés automatiquement via GitHub Actions sur `ubuntu-latest` et `windows-latest` ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)).

---

## Dépannage

- **« Non autorisé »** : le jeton a changé → rouvre la page `/connexion` sur le PC et rescanne le QR.
- **La page ne charge pas** : vérifie que le téléphone et le PC sont sur le même réseau, que le pare-feu Windows est configuré (`installer.bat`), ou essaie une adresse IP de secours affichée dans le terminal.
- **Le curseur ne bouge pas dans une fenêtre administrateur (Windows)** : blocage UIPI de Windows ; lance le serveur depuis un terminal administrateur si nécessaire.
- **Rien ne se passe quand je bouge le pad (macOS)** : active l'autorisation *Accessibilité* pour ton terminal / Python.
- **Débogage** : consulte `assistant_tactile.log` (mode `--background`).
