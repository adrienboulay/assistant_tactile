from io import BytesIO

from PIL import Image, ImageDraw

from server import symbol_ocr


def test_preprocess_png_shape_and_polarity():
    img = Image.new("RGBA", (64, 64), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.line((10, 32, 54, 32), fill=(0, 0, 0, 255), width=6)
    buf = BytesIO()
    img.save(buf, "PNG")
    tensor = symbol_ocr.preprocess_png(buf.getvalue())
    assert len(tensor) == 1 and len(tensor[0]) == 1
    assert len(tensor[0][0]) == 32 and len(tensor[0][0][0]) == 32
    # Fond blanc → proche de 0, trait noir → proche de 1
    assert tensor[0][0][0][0] < 0.1
    assert tensor[0][0][16][16] > 0.8


def test_symbol_ocr_graceful_when_model_absent():
    assert not symbol_ocr.available()
    assert symbol_ocr.recognize_png(b"unused") == []
