from io import BytesIO

import pytest
from PIL import Image

from server import images
from server.os_backend.clipboard import CF_DIB, CF_PNG


def png_bytes(size=(40, 20), color=(255, 0, 0, 128), fmt="PNG"):
    buf = BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", size, color if fmt == "PNG" else color[:3]).save(buf, fmt)
    return buf.getvalue()


def test_png_becomes_dib_and_png():
    formats = dict(images.png_to_formats(png_bytes()))
    assert set(formats) == {CF_DIB, CF_PNG}
    dib = formats[CF_DIB]
    assert int.from_bytes(dib[:4], "little") == 40          # BITMAPINFOHEADER
    assert int.from_bytes(dib[4:8], "little") == 40          # largeur
    assert Image.open(BytesIO(formats[CF_PNG])).size == (40, 20)


@pytest.mark.parametrize("data", [b"", b"pas une image", png_bytes()[:50]])
def test_invalid_data_rejected(data):
    with pytest.raises(images.InvalidImage):
        images.png_to_formats(data)


def test_non_png_rejected():
    with pytest.raises(images.InvalidImage):
        images.png_to_formats(png_bytes(fmt="JPEG"))


def test_photo_allows_jpeg_and_resizes():
    jpg = png_bytes(size=(3000, 1500), fmt="JPEG")
    formats = dict(images.image_to_formats(jpg, allow_any=True))
    assert set(formats) == {CF_DIB, CF_PNG}
    out = Image.open(BytesIO(formats[CF_PNG]))
    assert max(out.size) <= images.PHOTO_MAX_SIDE


def test_oversized_rejected():
    with pytest.raises(images.InvalidImage):
        images.png_to_formats(png_bytes(size=(images.MAX_SIDE + 1, 2)))
