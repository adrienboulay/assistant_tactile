"""Affichage dans le terminal : adresses du PC et QR code de connexion."""

import qrcode


def phone_url(host: str, port: int, token: str) -> str:
    return f"http://{host}:{port}/?k={token}"


def print_banner(port: int, token: str, local_host: str | None, addresses: list[dict],
                 title: str = "Assistant tactile") -> None:
    print(f"\n=== {title} ===")
    if local_host:
        main_url = phone_url(local_host, port, token)
        print("Adresse fixe (valable sur tous tes réseaux) — à ouvrir UNE fois sur l'iPhone,")
        print("puis Partager › « Sur l'écran d'accueil » :\n")
        qr = qrcode.QRCode(border=1)
        qr.add_data(main_url)
        qr.print_ascii(invert=True)
        print(f"\n  {main_url}")
    if addresses:
        print("\nEn secours (adresse IP du réseau actuel) :")
        for a in addresses:
            print(f"  {a['label']:<28} {phone_url(a['ip'], port, token)}")
    else:
        print("\nAucun réseau détecté : connecte le PC au Wi-Fi ou au partage de connexion de l'iPhone.")
    print(f"\nSur ce PC : http://127.0.0.1:{port}/connexion (QR à scanner)")
    print("Ctrl+C pour arrêter.\n", flush=True)


def addresses_for_phone(port: int, local_host: str | None, addresses: list[dict]) -> list[dict]:
    """Adresses envoyées au téléphone (sans le jeton, qu'il connaît déjà)."""
    items = []
    if local_host:
        items.append({"label": "Nom fixe du PC", "url": f"http://{local_host}:{port}"})
    items += [{"label": a["label"], "url": f"http://{a['ip']}:{port}"} for a in addresses]
    return items
