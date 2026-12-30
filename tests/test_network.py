from server import banner, network


def test_labels():
    assert network.label("172.20.10.3") == "Partage de connexion iPhone"
    assert network.label("192.168.1.227") == "Wi-Fi / réseau local"


def test_usable_addresses():
    assert network.usable("192.168.1.10")
    assert network.usable("172.20.10.2")
    assert not network.usable("127.0.0.1")
    assert not network.usable("169.254.3.4")   # adresse auto-attribuée (pas de réseau)
    assert not network.usable("8.8.8.8")       # publique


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
