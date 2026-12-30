"""Affichage dans le terminal : adresses du PC et QR code de connexion."""

import qrcode


def phone_url(host: str, port: int, token: str) -> str:
    return f"http://{host}:{port}/?k={token}"


def print_banner(port: int, token: str, local_host: str | None, addresses: list[dict],
                 title: str = "Assistant tactile", tailscale_host: str | None = None) -> None:
    print(f"\n=== {title} ===")
    primary_host = tailscale_host or local_host
    if primary_host:
        main_url = phone_url(primary_host, port, token)
        if tailscale_host:
            print("Adresse Tailscale (valable partout : Wi-Fi, fac, 4G) — à ouvrir UNE fois sur l'iPhone,")
        else:
            print("Adresse fixe (valable sur tous tes réseaux) — à ouvrir UNE fois sur l'iPhone,")
        print("puis Partager › « Sur l'écran d'accueil » :\n")
        qr = qrcode.QRCode(border=1)
        qr.add_data(main_url)
        qr.print_ascii(invert=True)
        print(f"\n  {main_url}")
        if tailscale_host and local_host:
            print(f"\nEn secours local (.local) : {phone_url(local_host, port, token)}")
    if addresses:
        print("\nEn secours (adresse IP du réseau actuel) :")
        for a in addresses:
            print(f"  {a['label']:<28} {phone_url(a['ip'], port, token)}")
    else:
        print("\nAucun réseau détecté : connecte le PC au Wi-Fi ou au partage de connexion de l'iPhone.")
    print(f"\nSur ce PC : http://127.0.0.1:{port}/connexion (QR à scanner)")
    print("Ctrl+C pour arrêter.\n", flush=True)


def addresses_for_phone(port: int, local_host: str | None, addresses: list[dict],
                        tailscale_host: str | None = None) -> list[dict]:
    """Adresses envoyées au téléphone (sans le jeton, qu'il connaît déjà)."""
    items: list[dict] = []
    seen_urls: set[str] = set()

    def add(label: str, host: str) -> None:
        url = f"http://{host}:{port}"
        if url not in seen_urls:
            seen_urls.add(url)
            items.append({"label": label, "url": url})

    if tailscale_host:
        add("Tailscale", tailscale_host)
    if local_host:
        add("Nom fixe du PC", local_host)
    for a in addresses:
        add(a["label"], a["ip"])
    return items
