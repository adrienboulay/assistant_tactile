"""Conversion d'une image reçue du téléphone en formats presse-papiers (DIB + PNG).

Pillow décode et ré-encode l'image : une donnée corrompue ou malveillante est rejetée
au lieu d'être déposée telle quelle dans le presse-papiers.
"""

from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from .os_backend.clipboard import CF_DIB, CF_PNG, Snapshot

MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 6000  # px
PHOTO_MAX_SIDE = 2400  # px (redimensionnement auto des photos téléphone)
ALLOWED_PHOTO_FORMATS = {"PNG", "JPEG", "WEBP", "MPO"}


class InvalidImage(ValueError):
    pass


def image_to_formats(data: bytes, *, allow_any: bool = False) -> Snapshot:
    """Retourne [(CF_DIB, …), (CF_PNG, …)] prêts pour clipboard.write_formats().

    Si `allow_any=True` (photos téléphone), accepte JPEG/WEBP/PNG et redimensionne si trop grande.
    """
    if len(data) > MAX_BYTES:
        raise InvalidImage("Image trop lourde")
    try:
        img = Image.open(BytesIO(data))
        fmt = img.format
        if allow_any:
            if fmt not in ALLOWED_PHOTO_FORMATS:
                raise InvalidImage("Format attendu : PNG, JPEG ou WEBP")
        elif fmt != "PNG":
            raise InvalidImage("Format attendu : PNG")
        if not allow_any and max(img.size) > MAX_SIDE:
            raise InvalidImage("Image trop grande")
        img.load()
        if allow_any:
            img = ImageOps.exif_transpose(img)
            if max(img.size) > PHOTO_MAX_SIDE:
                img.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE), Image.Resampling.LANCZOS)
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


def png_to_formats(data: bytes) -> Snapshot:
    """Variante stricte PNG uniquement (croquis)."""
    return image_to_formats(data, allow_any=False)
