"""Пост-обробка рендерів: легке шумозаглушення, підписи на рознесеному вигляді, JPG для сторінки.
python post.py <renders_dir> <web_dir>"""
import sys, os, json
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

R, WEB = sys.argv[1], sys.argv[2]
os.makedirs(WEB, exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def denoise(path):
    img = cv2.imread(path)
    out = cv2.fastNlMeansDenoisingColored(img, None, 4, 4, 7, 21)
    return Image.fromarray(cv2.cvtColor(out, cv2.COLOR_BGR2RGB))

def save_jpg(im, name, maxw=1800):
    if im.width > maxw:
        im = im.resize((maxw, int(im.height * maxw / im.width)), Image.LANCZOS)
    im.save(os.path.join(WEB, name), quality=86, optimize=True, progressive=True)

# --- рознесений вигляд з підписами
ex = denoise(os.path.join(R, "02_exploded.png"))
labels = json.load(open(os.path.join(R, "02_exploded_labels.json")))
W0, H0 = ex.size
# обрізати порожні поля зверху/знизу
crop_top, crop_bot = int(H0 * 0.11), int(H0 * 0.84)
crop_l, crop_r = 240, 1060
ex = ex.crop((crop_l, crop_top, crop_r, crop_bot)); W0 = ex.width
panel = 1050
canvas = Image.new("RGB", (W0 + panel, ex.height), ex.getpixel((W0 - 5, 5)))
canvas.paste(ex, (0, 0))
d = ImageDraw.Draw(canvas)
f = ImageFont.truetype(FONT, 30)
items = sorted(labels.items(), key=lambda kv: kv[1]["y"])
n = len(items)
top, bottom = 150, ex.height - 50
for i, (text, p) in enumerate(items):
    ty = top + (bottom - top) * i / (n - 1)
    ax, ay = p["x"] - crop_l, p["y"] - crop_top
    if text.startswith(("Ущільнювач", "Основа")):   # кільце/коробка: точка на стінці, а не в порожнечі
        ax = p["xmax"] - crop_l - 14
    tx = W0 + 70
    d.line([(ax, ay), (W0 + 20, ty), (tx - 12, ty)], fill=(255, 255, 255), width=6)
    d.line([(ax, ay), (W0 + 20, ty), (tx - 12, ty)], fill=(40, 46, 36), width=2)
    d.ellipse([ax - 9, ay - 9, ax + 9, ay + 9], fill=(255, 255, 255))
    d.ellipse([ax - 6, ay - 6, ax + 6, ay + 6], fill=(200, 60, 40))
    d.text((tx, ty), text, font=f, fill=(25, 28, 22), anchor="lm")
d.text((W0 + 70, 50), "BlastTag — рознесений вигляд\n(складання знизу вгору)", font=ImageFont.truetype(FONTB, 34), fill=(25, 28, 22))
canvas.save(os.path.join(R, "02_exploded_labeled.png"))
save_jpg(canvas, "exploded.jpg", 2000)

for src, dst in [("01_hero_assembled.png", "hero.jpg"), ("03_cutaway.png", "cutaway.jpg"), ("04_on_helmet.png", "helmet.jpg")]:
    p = os.path.join(R, src)
    if os.path.exists(p):
        save_jpg(denoise(p), dst)
save_jpg(Image.open(os.path.join(R, "06_simulation.png")).convert("RGB"), "simulation.jpg", 2400)
print("ok", os.listdir(WEB))
