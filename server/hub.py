"""Cœur du serveur : traite les messages des téléphones, indépendamment du transport."""

import asyncio
import json
import logging

from . import images, launchers, protocol, targets
from .clips import ClipService
from .config import Config
from .input_backend import InputBackend
from .os_backend import windows
from .transport import Connection

log = logging.getLogger("assistant_tactile")


class Hub:
    """État partagé du serveur : connexions ouvertes et services."""

    def __init__(self, backend: InputBackend, config: Config) -> None:
        self.backend = backend
        self.config = config
        self.connections: set[Connection] = set()
        self.clips = ClipService(backend, config, on_change=self.broadcast_clips)
        self.addresses: list[dict] = []  # [{label, url}] : comment joindre ce PC
        self.ink = self._make_ink()

    def _make_ink(self):
        from .ink import InkSession
        from .os_backend import pen, zone_flash

        return InkSession(
            make_pen=pen.SyntheticPen,
            mouse_pen=pen.MousePen(self.backend),
            cursor_pos=pen.cursor_pos,
            work_area=pen.work_area,
            highlight_begin=self._highlight_begin,
            highlight_end=self._highlight_end,
            family=lambda: targets.draw_family(windows.foreground()),
            flash=lambda z: zone_flash.flash_zone(z.left, z.top, z.width, z.height),
        )

    def _highlight_begin(self, x: int, y: int):
        """Début d'un trait de surligneur : dans Word, mémorise l'encre déjà présente.
        Ailleurs (OneNote…), le trait est dessiné avec l'outil choisi dans l'app."""
        from .os_backend import office

        info = windows.foreground() or {}
        if (info.get("app") or "").lower() != "winword":
            return None
        return office.begin_highlight(info["hwnd"], x, y)

    def _highlight_end(self, stroke) -> None:
        from .os_backend import office

        office.finish_highlight(stroke)

    def _ink_allowed(self) -> tuple[bool, str]:
        """Dessin autorisé dans l'app au premier plan ? (reconnue, ou confirmée sur le téléphone)"""
        info = windows.foreground()
        app = (info or {}).get("app") or "?"
        return targets.draw_family(info) is not None or app.lower() in self.ink.allowed_apps, app

    # ---------- Connexions ----------
    async def connect(self, conn: Connection) -> None:
        log.info("Téléphone connecté : %s", conn.label)
        self.connections.add(conn)
        await conn.send(self.clips.wire())
        await conn.send({"t": "launchers", "items": launchers.public(self.config.launchers)})
        await conn.send({"t": "addresses", "items": self.addresses})
        await conn.send({"t": "shortcuts", "items": self.config.shortcuts})

    def disconnect(self, conn: Connection) -> None:
        self.connections.discard(conn)
        self.ink.cancel()  # relève le stylet s'il était posé
        self.backend.release_all()
        log.info("Téléphone déconnecté : %s", conn.label)

    async def disconnect_all(self, code: int = 1000) -> int:
        conns = list(self.connections)
        for conn in conns:
            self.connections.discard(conn)
            await conn.close(code=code)
        self.ink.cancel()
        self.backend.release_all()
        return len(conns)

    async def broadcast(self, msg: dict) -> None:
        for conn in list(self.connections):
            await conn.send(msg)

    async def broadcast_clips(self) -> None:
        await self.broadcast(self.clips.wire())

    async def broadcast_launchers(self) -> None:
        await self.broadcast({"t": "launchers", "items": launchers.public(self.config.launchers)})

    async def broadcast_shortcuts(self) -> None:
        await self.broadcast({"t": "shortcuts", "items": self.config.shortcuts})

    async def set_addresses(self, addresses: list[dict]) -> None:
        self.addresses = addresses
        await self.broadcast({"t": "addresses", "items": addresses})

    # ---------- Messages ----------
    async def handle_raw(self, conn: Connection, raw: str) -> None:
        try:
            msg = json.loads(raw)
        except ValueError:
            return
        await self.handle_message(conn, msg)

    async def handle_message(self, conn: Connection, msg) -> None:
        if isinstance(msg, dict) and msg.get("t") == "ping":
            await conn.send({"t": "pong", "id": msg.get("id")})
            return
        try:
            action = protocol.parse(msg)
            if action is not None:
                action(self.backend)
                return
            command = protocol.parse_command(msg)
            if command is not None:
                await self.handle_command(conn, *command)
        except Exception:  # une action ratée ne doit pas couper la session
            log.exception("Échec du message %r", msg)

    async def notice(self, conn: Connection, text: str) -> None:
        await conn.send({"t": "notice", "msg": text})

    async def handle_command(self, conn: Connection, name: str, args: dict) -> None:
        if name == "clips_get":
            await conn.send(self.clips.wire())
        elif name == "clip_paste":
            if not await self.clips.paste(args["id"]):
                await self.notice(conn, "Élément introuvable")
        elif name == "clip_pin":
            await self.clips.set_pinned(args["id"], args["on"])
        elif name == "clip_delete":
            await self.clips.delete(args["id"])
        elif name == "clips_pause":
            await self.clips.set_paused(args["on"])
        elif name == "insert":
            await self.clips.insert_text(args["text"], args["left"])
        elif name == "clip_copy":
            await self.clips.copy_text(args["text"])
        elif name == "script":
            info = windows.foreground()
            shortcut = targets.script_shortcut(args["kind"], info)
            if shortcut:
                self.backend.shortcut(shortcut)
            else:
                what = "Exposant" if args["kind"] == "sup" else "Indice"
                app = (info or {}).get("app") or "cette fenêtre"
                await conn.send({"t": "script_fail", "kind": args["kind"]})
                await self.notice(conn, f"{what} non disponible dans « {app} » (Word, OneNote, Google Docs, LibreOffice)")
        elif name == "detect_app":
            info = windows.foreground()
            family = targets.detect(info)
            await conn.send({"t": "app_detected", "family": family,
                             "label": targets.LABELS.get(family), "app": (info or {}).get("app")})
        elif name == "equation_new":
            family = targets.detect(windows.foreground())
            if family == "office":
                self.backend.shortcut("equation_office")
            elif family == "gdocs":
                await self.notice(conn, "Google Docs : menu Insertion › Équation")
            elif family == "libreoffice":
                await self.notice(conn, "LibreOffice : menu Insertion › Objet › Formule")
            else:
                await self.notice(conn, "Place d'abord le curseur dans Word, OneNote ou Google Docs")
        elif name.startswith("ink_"):
            await self.handle_ink(conn, name, args)
        elif name == "windows_get":
            await conn.send({"t": "windows", "items": windows.list_windows()})
        elif name == "window_focus":
            if not windows.focus(args["hwnd"]):
                await self.notice(conn, "Fenêtre introuvable ou bloquée par Windows")
            await asyncio.sleep(0.15)
            await conn.send({"t": "windows", "items": windows.list_windows()})
        elif name == "launchers_get":
            await conn.send({"t": "launchers", "items": launchers.public(self.config.launchers)})
        elif name == "launch":
            launcher = self.config.launcher(args["id"])
            if launcher is None:
                await self.notice(conn, "Lanceur introuvable")
                return
            try:
                launchers.launch(launcher)
            except (OSError, ValueError) as exc:
                log.warning("Lanceur %s en échec : %s", launcher["id"], exc)
                await self.notice(conn, f"Impossible d'ouvrir « {launcher['label']} »")

    # ---------- Dessin en direct ----------
    async def handle_ink(self, conn: Connection, name: str, args: dict) -> None:
        ink = self.ink
        if name == "ink_move":
            ink.move(args["pts"])
        elif name == "ink_up":
            await ink.up_async()
        elif name == "ink_cancel":
            ink.cancel()
        elif name == "ink_tool":
            ink.cancel()
            ink.tool = args["tool"]
        elif name == "ink_zone":
            zone = ink.set_zone(args["size"], args["aspect"])
            allowed, app = self._ink_allowed()
            log.info("Dessin : zone %s dans « %s » (autorisée : %s)", zone.as_dict(), app, allowed)
            await conn.send({"t": "ink_zone", "zone": zone.as_dict(), "app": app, "allowed": allowed})
        elif name == "ink_allow":
            _, app = self._ink_allowed()
            ink.allowed_apps.add(app.lower())
        elif name in ("ink_down", "ink_erase"):
            allowed, app = self._ink_allowed()
            if not allowed:
                log.info("Dessin refusé dans « %s » (application non confirmée)", app)
                await conn.send({"t": "ink_refused", "app": app})
                return
            if ink.zone is None:
                log.info("Dessin : pas de zone placée")
                await conn.send({"t": "ink_need_zone"})
                return
            if name == "ink_down":
                log.info("Dessin : trait (%s) dans « %s », famille %s", ink.tool, app, ink.family())
                ink.down(args["x"], args["y"], args["p"])
            else:
                await ink.erase_async(args["strokes"])

    # ---------- Images (croquis / photos) ----------
    async def receive_image(self, data: bytes, mode: str, *, allow_any: bool = False) -> tuple[int, dict]:
        """Image du téléphone → presse-papiers image du PC (collée au curseur si mode="paste").
        Retourne (code HTTP, réponse) ; utilisable par n'importe quel transport."""
        if mode not in ("copy", "paste"):
            return 400, {"ok": False, "error": "Mode inconnu"}
        try:
            formats = await asyncio.to_thread(images.image_to_formats, data, allow_any=allow_any)
        except images.InvalidImage as exc:
            return 400, {"ok": False, "error": str(exc)}
        if mode == "paste":
            await self.clips.paste_image(formats)
        else:
            await self.clips.copy_image(formats)
        return 200, {"ok": True}
