import json

from server import banner, network


def test_labels():
    assert network.label("172.20.10.3") == "Partage de connexion iPhone"
    assert network.label("192.168.1.227") == "Wi-Fi / réseau local"
    assert network.label("100.80.12.34") == "Tailscale"


def test_is_tailscale():
    assert network.is_tailscale("100.64.0.1")
    assert network.is_tailscale("100.127.255.254")
    assert not network.is_tailscale("192.168.1.10")
    assert not network.is_tailscale("100.128.0.1")
    assert not network.is_tailscale("pas-une-ip")
    assert not network.is_tailscale("fd7a:115c:a1e0::1")


def test_usable_addresses():
    assert network.usable("192.168.1.10")
    assert network.usable("172.20.10.2")
    assert network.usable("100.80.12.34")
    assert not network.usable("127.0.0.1")
    assert not network.usable("169.254.3.4")   # adresse auto-attribuée (pas de réseau)
    assert not network.usable("8.8.8.8")       # publique
    assert not network.usable("invalide")


def test_parse_tailscale_status():
    running = json.dumps({
        "BackendState": "Running",
        "Self": {
            "DNSName": "mon-pc.tail1234.ts.net.",
            "TailscaleIPs": ["100.90.1.2", "fd7a:115c:a1e0::1"],
        },
    })
    assert network._parse_tailscale_status(running) == {
        "dns": "mon-pc.tail1234.ts.net",
        "ip": "100.90.1.2",
    }

    stopped = json.dumps({"BackendState": "Stopped", "Self": {"DNSName": "mon-pc.ts.net."}})
    assert network._parse_tailscale_status(stopped) is None
    assert network._parse_tailscale_status("{ cassé") is None


def test_tailscale_host():
    ts = {"dns": "mon-pc.tail1234.ts.net", "ip": "100.90.1.2"}
    assert network.tailscale_host(["192.168.1.10"], ts) == "mon-pc.tail1234.ts.net"
    assert network.tailscale_host(["192.168.1.10"], {"dns": None, "ip": "100.90.1.2"}) == "100.90.1.2"
    assert network.tailscale_host(["192.168.1.10", "100.77.8.9"], None) == "100.77.8.9"
    assert network.tailscale_host(["192.168.1.10"], None) is None


def test_local_name_is_safe_and_fixed():
    assert network.local_name("IFP329149517") == "ifp329149517-tactile"
    assert network.local_name("PC de Léa_2") == "pc-de-lea-2-tactile"
    assert network.local_name("!!!") == "pc-tactile"


def test_addresses_for_phone_put_fixed_name_first():
    addrs = network.addresses(["192.168.1.227", "172.20.10.2"])
    items = banner.addresses_for_phone(8765, "monpc-tactile.local", addrs)
    assert items[0] == {"label": "Nom fixe du PC", "url": "http://monpc-tactile.local:8765"}
    assert [i["url"] for i in items[1:]] == ["http://192.168.1.227:8765", "http://172.20.10.2:8765"]
    assert "k=" not in "".join(i["url"] for i in items)  # le jeton n'est pas renvoyé


def test_addresses_for_phone_prioritize_tailscale_without_duplicates():
    addrs = network.addresses(["100.90.1.2", "192.168.1.227"])
    items = banner.addresses_for_phone(8765, "monpc-tactile.local", addrs, tailscale_host="100.90.1.2")
    assert items[0] == {"label": "Tailscale", "url": "http://100.90.1.2:8765"}
    assert items[1] == {"label": "Nom fixe du PC", "url": "http://monpc-tactile.local:8765"}
    assert items[2] == {"label": "Wi-Fi / réseau local", "url": "http://192.168.1.227:8765"}
    assert len(items) == 3  # pas de doublon sur 100.90.1.2
    assert "k=" not in "".join(i["url"] for i in items)
