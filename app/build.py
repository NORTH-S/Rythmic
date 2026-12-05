"""Bundle the app into one HTML file (CSS + engine + model weights + app inline).
web/index.html  -> served by server.py on the laptop (with manifest + icons)
dist/rhythmic.html -> standalone single file (published as a shareable page)"""
import base64, json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
H = Path(__file__).resolve().parent; SRC = H / "src"; WEB = H / "web"; DIST = H / "dist"
WEB.mkdir(exist_ok=True); DIST.mkdir(exist_ok=True)

def icon(n):
    im = Image.new("RGB", (n, n), "#1F1F1F"); d = ImageDraw.Draw(im)
    m, w = n * .18, n * .085
    d.arc([m, m, n - m, n - m], 200, 470, fill="#9FE0CC", width=int(w))
    d.arc([m, m, n - m, n - m], 110, 190, fill="#E8957C", width=int(w))
    try: f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", int(n * .34))
    except Exception: f = ImageFont.load_default()
    d.text((n / 2, n / 2), "R", fill="#FAF8F5", font=f, anchor="mm")
    return im
for n in (180, 192, 512): icon(n).save(WEB / f"icon-{n}.png")
(WEB / "manifest.webmanifest").write_text(json.dumps({
    "name": "Rhythmic", "short_name": "Rhythmic", "start_url": "./", "display": "standalone",
    "background_color": "#F3F1EE", "theme_color": "#1F1F1F", "orientation": "portrait",
    "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}))
tpl = (SRC / "index.html").read_text()
parts = {"/*CSS*/": (SRC / "app.css").read_text(),
         "/*ENGINE_DATA*/": "var ENGINE_DATA=" + (SRC / "engine_data.json").read_text() + ";",
         "/*ENGINE*/": (SRC / "engine.js").read_text(), "/*APP*/": (SRC / "app.js").read_text()}
def bundle(icon_href, manifest):
    s = tpl
    for k, v in parts.items(): s = s.replace(k, v)
    s = s.replace("/*ICON*/", icon_href)
    s = s.replace('<link rel="manifest" href="/*MANIFEST*/">', f'<link rel="manifest" href="{manifest}">' if manifest else "")
    return s
(WEB / "index.html").write_text(bundle("icon-180.png", "manifest.webmanifest"))
from io import BytesIO
b = BytesIO(); icon(180).save(b, "PNG")
(DIST / "rhythmic.html").write_text(bundle("data:image/png;base64," + base64.b64encode(b.getvalue()).decode(), None))
print("built", (WEB / "index.html").stat().st_size, "bytes")
