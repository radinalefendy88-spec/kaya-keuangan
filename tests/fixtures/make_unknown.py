from PIL import Image, ImageDraw, ImageFont

img = Image.new("RGB", (650, 600), "white")
d = ImageDraw.Draw(img)
try:
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
except Exception:
    f = ImageFont.load_default()
for i, t in enumerate(["PT ZETA ROBOTIKA NUSANTARA", "Jl. Antah Berantah 99 Surabaya", "INVOICE No: ZR-77",
                       "Tanggal: 05/10/2026", "", "Lengan Robot Hidrolik 2 unit x 5.000.000", "        10.000.000",
                       "", "Subtotal 10.000.000", "PPN 0%  0", "TOTAL 10.000.000"]):
    d.text((30, 30 + i * 45), t, fill="black", font=f)
img.save("/app/tests/fixtures/faktur_unknown.jpg", quality=90)
