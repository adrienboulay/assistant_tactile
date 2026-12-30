import asyncio
import json

from server.app import create_app
from server.config import Config
from server.security import BodyTooLarge, RateLimiter, is_weak_token, read_body_limited
from tests.test_hub import FakeBackend


def test_rate_limiter_blocks_and_recovers():
    rl = RateLimiter(max_failures=3, window_s=10.0, block_s=30.0)
    assert not rl.is_blocked("1.2.3.4", now=0)
    assert not rl.record_failure("1.2.3.4", now=1)
    assert not rl.record_failure("1.2.3.4", now=2)
    assert rl.record_failure("1.2.3.4", now=3)
    assert rl.is_blocked("1.2.3.4", now=10)
    assert not rl.is_blocked("1.2.3.4", now=34)

    # Succès réinitialise le compteur
    assert not rl.record_failure("5.6.7.8", now=1)
    rl.record_success("5.6.7.8")
    assert not rl.record_failure("5.6.7.8", now=2)
    assert not rl.record_failure("5.6.7.8", now=3)


def test_is_weak_token():
    assert is_weak_token("")
    assert is_weak_token("monpad")
    assert is_weak_token("1234567")
    assert not is_weak_token("abcdefgh")
    assert not is_weak_token("ab23cd45ef67")


def test_read_body_limited():
    class FakeRequest:
        def __init__(self, chunks):
            self._chunks = chunks

        async def stream(self):
            for c in self._chunks:
                yield c

    async def scenario():
        ok = await read_body_limited(FakeRequest([b"abc", b"def"]), 6)
        assert ok == b"abcdef"
        try:
            await read_body_limited(FakeRequest([b"abc", b"defg"]), 6)
            raise AssertionError("Aurait dû lever BodyTooLarge")
        except BodyTooLarge:
            pass

    asyncio.run(scenario())


def _route_endpoint(app, path, method):
    for route in app.routes:
        if getattr(route, "path", None) == path and method in getattr(route, "methods", ()):
            return route.endpoint
    raise KeyError(f"Route introuvable: {method} {path}")


def _fake_request(host="192.168.1.50", headers=None, query_params=None):
    class Client:
        def __init__(self, h):
            self.host = h

    class Req:
        def __init__(self):
            self.client = Client(host)
            self.headers = {k.lower(): v for k, v in (headers or {}).items()}
            self.query_params = query_params or {}

    return Req()


def test_rate_limiter_max_tracked():
    rl = RateLimiter(max_failures=3, window_s=60.0, block_s=60.0, max_tracked=3)
    for i in range(10):
        rl.record_failure(f"10.0.0.{i}", now=float(i))
    assert len(rl._failures) <= 3


def test_where_requires_token_and_regenerate_is_local(tmp_path):
    cfg = Config(tmp_path)
    cfg.token = "secret123456"
    cfg.save()
    app = create_app(cfg.token, FakeBackend(), cfg, 8765, announce=False, show_banner=False)

    where = _route_endpoint(app, "/api/where", "GET")
    pairing = _route_endpoint(app, "/api/pairing", "GET")
    regen = _route_endpoint(app, "/api/token/regenerate", "POST")

    async def scenario():
        r_unauth = await where(_fake_request())
        assert r_unauth.status_code == 401

        r_ok = await where(_fake_request(headers={"X-Token": "secret123456"}))
        assert r_ok.status_code == 200
        assert "ips" in json.loads(r_ok.body)

        # Anti-CSRF / DNS rebinding : même depuis 127.0.0.1, un Origin/Host externe est refusé
        r_csrf = await pairing(_fake_request(host="127.0.0.1", headers={"Origin": "https://evil.com"}))
        assert r_csrf.status_code == 403
        r_rebind = await pairing(_fake_request(host="127.0.0.1", headers={"Host": "evil.com:8765"}))
        assert r_rebind.status_code == 403
        r_local_origin = await pairing(_fake_request(host="127.0.0.1", headers={
            "Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"}))
        assert r_local_origin.status_code == 200

        r_remote = await regen(_fake_request(host="192.168.1.50"))
        assert r_remote.status_code == 403

        r_local = await regen(_fake_request(host="127.0.0.1"))
        assert r_local.status_code == 200
        data = json.loads(r_local.body)
        assert data["ok"] and len(data["token"]) >= 12
        assert data["token"] != "secret123456"

        # L'ancien jeton est immédiatement refusé
        r_old = await where(_fake_request(headers={"X-Token": "secret123456"}))
        assert r_old.status_code == 401
        r_new = await where(_fake_request(headers={"X-Token": data["token"]}))
        assert r_new.status_code == 200

    asyncio.run(scenario())
