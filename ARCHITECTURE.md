# ARCHITECTURE.md — Compagnon Tactile PC ↔ Téléphone / Tablette

## 1. Vision & Positionnement Produit
Application compagnon permettant d'utiliser l'écran tactile d'un téléphone ou d'une tablette comme extension ergonomique d'un PC portable lorsque l'on travaille **sans souris, sans écran tactile sur PC et sans tablette graphique dédiée** (cours, bibliothèque, déplacements, petit bureau).

**Principe directeur :** Éliminer les frictions spécifiques au clavier/trackpad d'un laptop en s'appuyant sur un hub tactile unique, réactif et à coût quasi nul (~0 € au démarrage).

---

## 2. Périmètre V1 (À construire) vs Hors Périmètre V1 (À reporter)

### Inclus dans la V1 (priorité haute)
1. **Pad & Scroll tactile** :
   - Trackpad (déplacement relatif du curseur + clic gauche/droit).
   - Zone de défilement (scroll) tactile fluide avec inertie.
   - Boutons d'action rapides : Copier, Coller, Annuler (`Ctrl+Z`), Capture d'écran.
2. **Maths & Symboles** :
   - Clavier tactile de symboles fréquents : lettres grecques ($\alpha, \beta, \gamma, \Delta, \Theta, \lambda, \mu, \pi, \Sigma, \Omega$), opérateurs ($\in, \notin, \subset, \cup, \cap, \forall, \exists, \infty, \neq, \approx, \le, \ge, \pm, \times$), flèches ($\to, \Rightarrow, \Leftrightarrow$), fractions/exposants/indices.
   - Zone d'écriture manuscrite au doigt/stylet → transcription IA vers texte propre / LaTeX / Unicode et insertion directe au curseur du PC.
3. **Croquis & Annotation rapide** :
   - Canvas tactile simple (tracé au doigt/stylet, couleurs de base, gomme, effacer) → envoi vers le PC (copie dans le presse-papiers image et/ou collage direct à l'emplacement du curseur).
4. **Presse-papiers multiple & Switcher d'apps** :
   - Liste visuelle des derniers éléments copiés (ou extraits épinglés) sur le téléphone pour coller en un tap à l'endroit du curseur du PC.
   - Boutons visuels de raccourcis / lancement ou bascule rapide entre applications et pages fréquentes.

### Exclus de la V1 (ne pas coder dans les premières étapes)
- Émulateur manette de jeux (latence critique, ergonomie limitée sans boutons physiques).
- Fonction DJ / platine tactile (sensible à la latence/jitter et aux drivers audio).
- Modélisation 3D complète / sculpture.
- Intégrations poussées spécifiques à des logiciels tiers lourds (montage vidéo, retouche photo avancée).
- Télécommande PC à distance complète (enjeux de sécurité et d'exposition réseau).
- Prompteur (faible valeur de différenciation et de monétisation en V1).
- Recopie vidéo complète zoomable/déplaçable de l'écran PC (à traiter uniquement en module bonus expérimental après validation du socle).

---

## 3. Contraintes Non-Négociables (Coût ~0 € & Résilience)
- **Zéro infrastructure serveur cloud payante** : le serveur tourne en local sur le PC de l'utilisateur.
- **Zéro compte développeur payant en V1** : interface web locale / PWA accessible via navigateur mobile (pas d'obligation de publication sur l'App Store ou Google Play au démarrage).
- **IA en mode BYOK (Bring Your Own Key)** : l'utilisateur fournit sa propre clé API (incluant des tiers gratuits ou à faible coût) pour la transcription manuscrite et la refonte de schémas ; pas de facturation API à la charge du créateur de l'app en V1.
- **Résilience réseau (Wi-Fi + USB)** : fonctionnement sur réseau local (LAN) avec découverte simple (QR code / IP locale) et prise en charge d'un mode de secours par câble USB (partage de connexion USB / adb / port forwarding) pour contourner l'isolation client des réseaux publics (faculté, coworking, train).
- **Environnement Python isolé** : toujours utiliser un environnement virtuel (`venv`) côté serveur.

---

## 4. Architecture Technique Cible

### Côté PC (Agent / Serveur Local)
- **Langage & Runtime** : Python 3.x dans un environnement virtuel (`venv`).
- **Transport temps réel** : Serveur HTTP local + WebSockets (ex. `FastAPI` / `Flask` + `Socket.IO` ou `websockets`) écoutant sur l'interface réseau locale / loopback.
  - **Transport abstrait** (`server/transport.py`) : la logique (`server/hub.py`) ne dépend pas du WebSocket ; un transport **Bluetooth LE** pourra être ajouté pour la future application mobile (connexion sans aucun réseau commun).
  - **Découverte sans compte** : nom fixe `<nom-du-pc>-tactile.local` annoncé en mDNS/Bonjour + jeton fixe local ; le téléphone garde le PC en mémoire (icône sur l'écran d'accueil).
- **Contrôle entrées & presse-papiers** :
  - Simulation souris/scroll/clavier via une couche dédiée (ex. `pynput` / `pyautogui` selon le besoin, isolée dans un module d'abstraction OS).
  - **Injection de symboles, formules et images** : privilégier la stratégie *Clipboard Swap & Paste* (sauvegarde temporaire du presse-papiers, placement du contenu Unicode/LaTeX/image, déclenchement de `Ctrl+V` / `Cmd+V`, puis restauration du presse-papiers précédent si pertinent) afin d'éviter les problèmes d'encodage clavier selon les dispositions AZERTY/QWERTY/Unicode.
- **Module IA (Tablette/Téléphone → PC)** :
  - Réception d'une image de tracé manuscrit ou de schéma.
  - Appel configurable vers un fournisseur LLM multimodal via la clé API de l'utilisateur :
    - *Texte / Maths* : sortie structurée (texte propre ou LaTeX).
    - *Schémas* : privilégier des formats structurés / vectoriels légers et éditables (ex. SVG propre ou diagramme Mermaid/code) lorsque pertinent, en plus de l'aperçu.

### Côté Téléphone / Tablette (Client Web / PWA)
- Interface web responsive mobile-first servie directement par le serveur local du PC (aucune installation obligatoire depuis un store en V1).
- Navigation par **4 onglets principaux** :
  1. `Pad & Scroll`
  2. `Maths & Symboles`
  3. `Croquis`
  4. `Clips & Switch`
- Gestion tactile (`Pointer Events` / `Touch Events`) avec prévention du scroll accidentel de la page pendant l'utilisation du trackpad ou du canvas.

---

## 5. Plan d'Exécution par Jalons (1 Étape à la Fois)

- **Étape 1 — Socle Réseau & Pad/Scroll** : serveur local Python (`venv`), page web mobile servie sur le LAN, connexion temps réel, trackpad + scroll tactile + raccourcis de base (Copier/Coller/Annuler). *Validation requise sur PC + téléphone avant l'Étape 2.*
- **Étape 2 — Presse-papiers Multi-Éléments & Switcher d'Apps** : historique/liste de clips copiés côté PC synchronisée avec l'onglet mobile + boutons de lancement/bascule d'applications/pages. *Validation requise avant l'Étape 3.*
- **Étape 3 — Maths, Symboles & Croquis** : grille de symboles + canvas de croquis/tracé + injection propre au curseur via presse-papiers (`Clipboard Swap & Paste`). *Validation requise avant l'Étape 4.*
- **Étape 4 — Transcription & Schémas par IA (BYOK)** : envoi du tracé manuscrit/schéma vers l'API configurée par l'utilisateur (`server/ai.py` : Gemini, OpenAI/Ollama, Anthropic), retour structuré (texte/LaTeX/Unicode et schéma Mermaid/SVG) et insertion/récupération côté PC. *Implémentée.*