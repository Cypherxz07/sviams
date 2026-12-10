from PIL import Image, ImageDraw
import recognizer, plate_engine as pe
rows = ["1796375606.jpg", "1796301089.jpg"]
out = Image.new("RGB", (960, 2 * 360), "white")
for i, f in enumerate(rows):
    im = recognizer._to_pil(f"/home/sviams/sviams/caps/{f}").convert("RGB")
    b = pe._detect(im); c = pe._crop_box(im, b)
    r = recognizer.read_plate(im)
    d = ImageDraw.Draw(im); cx, cy, w, h = b
    d.rectangle([cx - w/2, cy - h/2, cx + w/2, cy + h/2], outline="lime", width=6)
    out.paste(im.resize((480, 360)), (0, i * 360))
    out.paste(c.resize((400, 120)), (500, i * 360 + 40))
    ImageDraw.Draw(out).text((500, i * 360 + 200), f"Read: {r['plate']}  conf {r['confidence']}", fill="black")
out.save("fig5.jpg")