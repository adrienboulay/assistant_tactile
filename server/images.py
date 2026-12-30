"""Conversion d'une image PNG reçue du téléphone en formats presse-papiers Windows.

Pillow décode et ré-encode l'image : une donnée corrompue ou malveillante est rejetée
au lieu d'être déposée telle quelle dans le presse-papiers.
"""

from io import BytesIO

from PIL import Image, UnidentifiedImageError

from .os_backend.clipboard import CF_DIB, CF_PNG, Snapshot

MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 6000  # px


class InvalidImage(ValueError):
    pass


def png_to_formats(data: bytes) -> Snapshot:
    """Retourne [(CF_DIB, …), (CF_PNG, …)] prêts pour clipboard.write_formats()."""
    if len(data) > MAX_BYTES:
        raise InvalidImage("Image trop lourde")
    try:
        img = Image.open(BytesIO(data))
        if img.format != "PNG":
            raise InvalidImage("Format attendu : PNG")
        if max(img.size) > MAX_SIDE:
            raise InvalidImage("Image trop grande")
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidImage("Image illisible") from exc

    rgba = img.convert("RGBA")
    # DIB : pas de transparence fiable selon les applications → aplatissement sur fond blanc.
    flat = Image.new("RGB", rgba.size, (255, 255, 255))
    flat.paste(rgba, mask=rgba.getchannel("A"))
    bmp = BytesIO()
    flat.save(bmp, "BMP")
    dib = bmp.getvalue()[14:]  # un DIB = fichier BMP sans son en-tête de fichier (14 octets)

    png = BytesIO()
    rgba.save(png, "PNG", optimize=False)
    return [(CF_DIB, dib), (CF_PNG, png.getvalue())]
