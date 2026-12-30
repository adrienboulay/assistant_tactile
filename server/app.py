"""Application FastAPI : transport WebSocket + page web, autour du Hub (server/hub.py)."""

import asyncio
import hashlib
import io
import logging
import secrets
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from urllib.parse import urlparse

import qrcode
import qrcode.image.svg
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import ai, banner, images, network, symbol_ocr
from .config import ALLOWED_PAD_SHORTCUTS, Config
from .discovery import Announcer
from .hub import Hub
from .input_backend import InputBackend
from .security import BodyTooLarge, RateLimiter, is_weak_token, read_body_limited
from .transport import WebSocketConnection

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
PAGES_DIR = Path(__file__).resolve().parent / "pages"
CLOSE_UNAUTHORIZED = 4401
CLOSE_RATE_LIMITED = 4429
MAX_CONNECTIONS = 5
MAX_WS_MSG = 256 * 1024
TOKEN_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
NETWORK_POLL = 3  # s
LOCAL_CLIENTS = {"127.0.0.1", "::1"}
LOCAL_HOSTNAMES = {"127.0.0.1", "localhost", "::1"}
PHONE_CORS_PATHS = {
    "/api/where", "/api/image", "/api/clientlog",
    "/api/ai/status", "/api/ai/transcribe",
    "/api/symbols/status", "/api/symbols/recognize",
}

log = logging.getLogger("assistant_tactile")


def _silence_connection_resets(loop: asyncio.AbstractEventLoop) -> None:
    """Sous Windows, une page fermée/rechargée brutalement provoque un ConnectionResetError
    inoffensif affiché en pleine trace dans le terminal : on l'ignore, le reste est conservé."""

    def handler(loop, context):
        if isinstance(context.get("exception"), ConnectionResetError):
            return
        loop.default_exception_handler(context)

    loop.set_exception_handler(handler)


def web_version(web_dir: Path = WEB_DIR) -> str:
    """Empreinte des fichiers de la page : change dès qu'un fichier change (mise à jour)."""
    h = hashlib.sha1()
    for f in sorted(web_dir.rglob("*")):
        if f.is_file():
            st = f.stat()
            h.update(f"{f.relative_to(web_dir).as_posix()}:{st.st_size}:{st.st_mtime_ns}".encode())
    return h.hexdigest()[:10]


def _qr_svg(data: str) -> str:
    img = qrcode.make(data, image_factory=qrcode.image.svg.SvgPathImage, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode()


def create_app(token: str, backend: InputBackend, config: Config, port: int,
               announce: bool = True, show_banner: bool = True) -> FastAPI:
    hub = Hub(backend, config)
    announcer = Announcer(network.local_name(), port) if announce else None
    auth = {"token": token}
    limiter = RateLimiter()
    state = {"local_host": None, "tailscale_host": None, "addresses": []}

    def _new_token(length: int = 12) -> str:
        return "".join(secrets.choice(TOKEN_ALPHABET) for _ in range(length))

    async def refresh_network(ips: list[str], first: bool, ts_host: str | None = None) -> None:
        state["addresses"] = network.addresses(ips)  # d'abord : /api/where doit répondre tout de suite
        state["tailscale_host"] = ts_host
        lan_ips = [ip for ip in ips if not network.is_tailscale(ip)]
        if announcer:
            ok = await announcer.start(lan_ips) if lan_ips else (await announcer.stop() or False)
        else:
            ok = False
        state["local_host"] = announcer.hostname if ok else None
        if show_banner:
            banner.print_banner(port, auth["token"], state["local_host"], state["addresses"],
                                title="Assistant tactile" if first else "Nouveau réseau détecté",
                                tailscale_host=ts_host)
        await hub.set_addresses(banner.addresses_for_phone(
            port, state["local_host"], state["addresses"], tailscale_host=ts_host))

    async def watch_network() -> None:
        """Suit les changements de réseau (box ↔ partage de connexion iPhone ↔ Tailscale…)."""
        last = None
        while True:
            try:
                ips, ts = await asyncio.to_thread(network.network_snapshot)
                ts_host = network.tailscale_host(ips, ts)
                key = (tuple(ips), ts_host)
                if key != last:
                    await refresh_network(ips, first=last is None, ts_host=ts_host)
                    last = key
            except Exception:
                log.exception("Erreur de suivi du réseau")
            await asyncio.sleep(NETWORK_POLL)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        _silence_connection_resets(asyncio.get_running_loop())
        # Stylet virtuel créé dès le démarrage : Word, OneNote… ne passent en mode « stylet »
        # (onglet Dessin, encre) que s'ils détectent un stylet au moment où ILS démarrent.
        _ = hub.ink.pen
        tasks = [asyncio.create_task(hub.clips.run()), asyncio.create_task(watch_network())]
        try:
            yield
        finally:
            for task in tasks:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            if announcer:
                await announcer.stop()
            await hub.clips.paster.flush()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def no_stale_files(request: Request, call_next):
        path = request.url.path
        is_cors_path = path in PHONE_CORS_PATHS
        if is_cors_path and request.method == "OPTIONS":
            resp = Response(status_code=204)
            resp.headers["Access-Control-Allow-Origin"] = "*"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Token"
            resp.headers["Cache-Control"] = "no-store"
            return resp
        # Toujours revérifier les fichiers de la page (réponse 304 si inchangés) : après une
        # mise à jour, l'iPhone ne doit jamais mélanger une ancienne et une nouvelle version.
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        if is_cors_path:
            # CORS autorisé UNIQUEMENT sur les routes téléphone authentifiées (jamais sur /api/pairing,
            # /api/settings, /api/launchers, /api/token/regenerate… pour bloquer tout CSRF navigateur).
            response.headers["Access-Control-Allow-Origin"] = "*"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, X-Token"
        # Diagnostic : trace des demandes du téléphone (pas celles du PC lui-même).
        if request.client and request.client.host not in LOCAL_CLIENTS:
            log.info("[téléphone %s] %s %s → %s", request.client.host, request.method,
                     path, response.status_code)
        return response

    def _client_host(conn) -> str:
        return conn.client.host if conn.client else "?"

    def authorized(given: str) -> bool:
        return secrets.compare_digest(given.encode(), auth["token"].encode())

    def check_http_auth(request: Request, given: str) -> JSONResponse | None:
        host = _client_host(request)
        if limiter.is_blocked(host):
            return JSONResponse({"ok": False, "error": "Trop de tentatives, réessaie plus tard"}, status_code=429)
        if not authorized(given):
            limiter.record_failure(host)
            return JSONResponse({"ok": False, "error": "Non autorisé"}, status_code=401)
        limiter.record_success(host)
        return None

    def _host_only(raw_host: str) -> str:
        parsed = urlparse(f"http://{raw_host.strip()}")
        return (parsed.hostname or "").lower()

    def is_local(request: Request) -> bool:
        if not request.client or request.client.host not in LOCAL_CLIENTS:
            return False
        # Anti DNS-rebinding : vérifier le header Host s'il est présent.
        host_hdr = request.headers.get("host")
        if host_hdr and _host_only(host_hdr) not in LOCAL_HOSTNAMES:
            return False
        # Anti-CSRF navigateur : tout Origin tiers est refusé.
        origin = request.headers.get("origin")
        if origin:
            parsed = urlparse(origin.strip())
            if parsed.scheme != "http" or (parsed.hostname or "").lower() not in LOCAL_HOSTNAMES:
                return False
            if parsed.port is not None and parsed.port != port:
                return False
        return True

    @app.post("/api/clientlog")
    async def client_log(request: Request) -> JSONResponse:
        """Erreurs et échecs de connexion remontés par la page du téléphone (diagnostic)."""
        err = check_http_auth(request, request.headers.get("x-token", ""))
        if err:
            return err
        try:
            raw = await read_body_limited(request, 2048)
        except BodyTooLarge:
            raw = b""
        body = raw[:1000].decode("utf-8", "replace")
        log.info("[téléphone %s] signale : %s", _client_host(request), body)
        return JSONResponse({"ok": True})

    @app.post("/api/image")
    async def receive_image(request: Request, mode: str = "copy", any: bool = False) -> JSONResponse:
        """Croquis (PNG) ou photo téléphone (PNG/JPEG/WEBP si any=1) → presse-papiers image du PC."""
        err = check_http_auth(request, request.headers.get("x-token", ""))
        if err:
            return err
        try:
            declared = int(request.headers.get("content-length") or 0)
        except ValueError:
            declared = images.MAX_BYTES + 1
        if declared > images.MAX_BYTES:
            return JSONResponse({"ok": False, "error": "Image trop lourde"}, status_code=413)
        try:
            data = await read_body_limited(request, images.MAX_BYTES)
        except BodyTooLarge:
            return JSONResponse({"ok": False, "error": "Image trop lourde"}, status_code=413)
        status, body = await hub.receive_image(data, mode, allow_any=any)
        return JSONResponse(body, status_code=status)

    @app.get("/api/ai/status")
    async def ai_status(request: Request) -> JSONResponse:
        err = check_http_auth(request, request.headers.get("x-token") or request.query_params.get("k", ""))
        if err:
            return err
        return JSONResponse({
            "configured": ai.is_configured(config.ai),
            "provider": config.ai.get("provider", "gemini"),
        })

    @app.post("/api/ai/transcribe")
    async def ai_transcribe(request: Request, mode: str = "math") -> JSONResponse:
        """Transcription manuscrite (math/texte) ou schéma (diagram) via la clé BYOK de l'utilisateur."""
        err = check_http_auth(request, request.headers.get("x-token", ""))
        if err:
            return err
        if mode not in ("math", "diagram"):
            return JSONResponse({"ok": False, "error": "Mode inconnu"}, status_code=400)
        if not ai.is_configured(config.ai):
            return JSONResponse({"ok": False, "error": "IA non configurée sur /connexion"}, status_code=400)
        try:
            data = await read_body_limited(request, images.MAX_BYTES)
        except BodyTooLarge:
            return JSONResponse({"ok": False, "error": "Image trop lourde"}, status_code=413)
        try:
            result = await asyncio.to_thread(ai.transcribe_image, data, mode, dict(config.ai))
        except ai.AIError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=502)
        return JSONResponse({"ok": True, "mode": mode, "result": result})

    @app.get("/api/symbols/status")
    async def symbols_status(request: Request) -> JSONResponse:
        err = check_http_auth(request, request.headers.get("x-token") or request.query_params.get("k", ""))
        if err:
            return err
        return JSONResponse({"available": symbol_ocr.available()})

    @app.post("/api/symbols/recognize")
    async def symbols_recognize(request: Request) -> JSONResponse:
        err = check_http_auth(request, request.headers.get("x-token", ""))
        if err:
            return err
        if not symbol_ocr.available():
            return JSONResponse({"ok": True, "available": False, "items": []})
        try:
            data = await read_body_limited(request, 512 * 1024)
        except BodyTooLarge:
            return JSONResponse({"ok": False, "error": "Image trop lourde"}, status_code=413)
        try:
            items = await asyncio.to_thread(symbol_ocr.recognize_png, data, 5)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        return JSONResponse({"ok": True, "available": True, "items": items})

    @app.get("/api/where")
    async def where(request: Request) -> JSONResponse:
        """Adresses IP actuelles du PC. La page, ouverte via le nom « .local » (dont la résolution
        par l'iPhone peut prendre plusieurs secondes), s'y connecte ensuite directement par IP."""
        given = request.headers.get("x-token") or request.query_params.get("k", "")
        err = check_http_auth(request, given)
        if err:
            return err
        return JSONResponse({"ips": [a["ip"] for a in state["addresses"]], "port": port})

    # ---------- Page « Connecter mon téléphone » : uniquement depuis le PC lui-même ----------
    @app.get("/connexion")
    async def connect_page(request: Request):
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        return FileResponse(PAGES_DIR / "connexion.html")

    @app.get("/api/pairing")
    async def pairing(request: Request) -> JSONResponse:
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        ts_host = state["tailscale_host"]
        local_host = state["local_host"]
        tok = auth["token"]
        ts_url = banner.phone_url(ts_host, port, tok) if ts_host else None
        local_url = banner.phone_url(local_host, port, tok) if local_host else None
        main = ts_url or local_url
        ips = [{"label": a["label"], "url": banner.phone_url(a["ip"], port, tok)} for a in state["addresses"]]
        first = main or (ips[0]["url"] if ips else None)
        return JSONResponse({
            "main_url": main,
            "local_url": local_url if local_url != main else None,
            "tailscale": bool(ts_url),
            "ips": ips,
            "qr_main": _qr_svg(first) if first else None,
            "qr_ips": [_qr_svg(i["url"]) for i in ips],
            "connected": len(hub.connections),
            "clients": [c.label for c in hub.connections],
            "weak_token": is_weak_token(tok),
        })

    @app.post("/api/clients/disconnect")
    async def disconnect_clients(request: Request) -> JSONResponse:
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        count = await hub.disconnect_all(code=1000)
        return JSONResponse({"ok": True, "disconnected": count})

    @app.post("/api/token/regenerate")
    async def regenerate_token(request: Request) -> JSONResponse:
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        new_tok = _new_token()
        auth["token"] = new_tok
        config.token = new_tok
        config.save()
        await hub.disconnect_all(code=CLOSE_UNAUTHORIZED)
        log.info("Jeton régénéré : toutes les sessions actives ont été déconnectées.")
        return JSONResponse({"ok": True, "token": new_tok})

    @app.get("/api/settings")
    async def get_local_settings(request: Request) -> JSONResponse:
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        return JSONResponse({
            "launchers": config.launchers,
            "shortcuts": config.shortcuts,
            "available_shortcuts": list(ALLOWED_PAD_SHORTCUTS),
            "ai": config.public_ai(),
            "clients": [c.label for c in hub.connections],
            "weak_token": is_weak_token(auth["token"]),
        })

    @app.post("/api/launchers")
    async def update_launchers(request: Request) -> JSONResponse:
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"ok": False, "error": "JSON invalide"}, status_code=400)
        saved = config.set_launchers(payload.get("items") if isinstance(payload, dict) else payload)
        await hub.broadcast_launchers()
        return JSONResponse({"ok": True, "items": saved})

    @app.post("/api/shortcuts")
    async def update_shortcuts(request: Request) -> JSONResponse:
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"ok": False, "error": "JSON invalide"}, status_code=400)
        saved = config.set_shortcuts(payload.get("items") if isinstance(payload, dict) else payload)
        await hub.broadcast_shortcuts()
        return JSONResponse({"ok": True, "items": saved})

    @app.post("/api/ai/config")
    async def update_ai_config(request: Request) -> JSONResponse:
        if not is_local(request):
            return JSONResponse({"error": "Page disponible uniquement sur le PC"}, status_code=403)
        try:
            payload = await request.json()
        except ValueError:
            return JSONResponse({"ok": False, "error": "JSON invalide"}, status_code=400)
        if not isinstance(payload, dict):
            return JSONResponse({"ok": False, "error": "JSON invalide"}, status_code=400)
        saved = config.set_ai(payload)
        return JSONResponse({"ok": True, "ai": saved})

    # ---------- Transport WebSocket ----------
    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        host = _client_host(ws)
        await ws.accept()
        if limiter.is_blocked(host):
            log.warning("Connexion bloquée (trop de tentatives) depuis %s", host)
            await ws.close(code=CLOSE_RATE_LIMITED)
            return
        if not authorized(ws.query_params.get("k", "")):
            limiter.record_failure(host)
            log.warning("Connexion refusée (jeton invalide) depuis %s : jeton reçu %r",
                        ws.client, ws.query_params.get("k", "")[:3] + "…")
            await ws.close(code=CLOSE_UNAUTHORIZED)
            return
        limiter.record_success(host)
        if len(hub.connections) >= MAX_CONNECTIONS:
            log.warning("Connexion refusée (limite de %s sessions atteinte) depuis %s", MAX_CONNECTIONS, host)
            await ws.close(code=CLOSE_RATE_LIMITED)
            return
        conn = WebSocketConnection(ws)
        await hub.connect(conn)
        try:
            while True:
                raw = await ws.receive_text()
                if len(raw) > MAX_WS_MSG:
                    continue
                await hub.handle_raw(conn, raw)
        except WebSocketDisconnect:
            pass
        finally:
            hub.disconnect(conn)

    # ---------- Fichiers de la page, servis sous une adresse versionnée ----------
    # Safari (surtout l'icône de l'écran d'accueil) peut garder d'anciens fichiers en cache et
    # mélanger versions anciennes et nouvelles : la page ne démarre plus. Les scripts et le style
    # sont donc servis sous /v/<empreinte>/… : nouvelle adresse à chaque mise à jour.
    version = web_version()
    root = WEB_DIR.resolve()

    @app.get("/")
    @app.get("/index.html")
    async def index() -> HTMLResponse:
        html = (WEB_DIR / "index.html").read_text(encoding="utf-8").replace("__V__", version)
        return HTMLResponse(html, headers={"Cache-Control": "no-cache"})

    @app.get("/v/{ver}/{path:path}")
    async def versioned(ver: str, path: str):
        target = (WEB_DIR / path).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            return Response(status_code=404)
        # Adresse propre à la version : conservable longtemps sans risque de copie périmée.
        cache = "public, max-age=31536000, immutable" if ver == version else "no-cache"
        return FileResponse(target, headers={"Cache-Control": cache})

    # Monté en dernier pour ne pas masquer les routes ci-dessus (icônes, manifeste…).
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app
