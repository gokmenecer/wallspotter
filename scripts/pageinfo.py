"""Facts for wallpaper pages, computed from the image itself (no made-up text):
resolution, aspect ratio, file size, colour palette with names, light/dark, colour family;
plus device notes and step-by-step "how to set" instructions."""
import colorsys
import json
import re
from math import gcd
from pathlib import Path

from PIL import Image

NAMED = [  # (name, rgb) – plain colour names for the palette labels
    ("Black", (10, 10, 12)), ("Charcoal", (45, 47, 52)), ("Slate", (88, 98, 112)), ("Gray", (128, 128, 128)),
    ("Silver", (192, 194, 198)), ("White", (245, 245, 245)), ("Ivory", (240, 234, 214)), ("Beige", (222, 205, 175)),
    ("Sand", (194, 170, 128)), ("Brown", (110, 72, 44)), ("Rust", (170, 72, 32)), ("Red", (200, 30, 40)),
    ("Crimson", (150, 15, 40)), ("Coral", (250, 120, 100)), ("Peach", (250, 190, 150)), ("Orange", (245, 130, 30)),
    ("Amber", (250, 180, 40)), ("Gold", (212, 170, 60)), ("Yellow", (245, 220, 60)), ("Olive", (120, 120, 50)),
    ("Lime", (150, 210, 60)), ("Green", (50, 150, 70)), ("Forest", (30, 80, 45)), ("Mint", (160, 230, 200)),
    ("Teal", (20, 130, 130)), ("Turquoise", (60, 200, 200)), ("Cyan", (40, 210, 240)), ("Sky Blue", (130, 190, 240)),
    ("Blue", (40, 90, 210)), ("Navy", (20, 30, 80)), ("Midnight", (16, 22, 48)), ("Indigo", (60, 40, 140)),
    ("Violet", (130, 70, 200)), ("Purple", (100, 40, 120)), ("Lavender", (190, 170, 230)), ("Magenta", (210, 40, 170)),
    ("Pink", (240, 140, 180)), ("Blush", (240, 200, 205)), ("Rose", (210, 90, 120)),
]


def _name(rgb):
    return min(NAMED, key=lambda n: sum((a - b) ** 2 for a, b in zip(rgb, n[1])))[0]


def _family(rgb):
    r, g, b = (c / 255 for c in rgb)
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.18 or l < 0.08:
        return "neutral"
    h *= 360
    for limit, fam in ((15, "red"), (40, "orange"), (65, "yellow"), (160, "green"), (195, "teal"),
                       (250, "blue"), (290, "purple"), (335, "pink"), (361, "red")):
        if h < limit:
            return fam


def analyse(path):
    """Palette (5 colours, most common first), brightness and colour families of one image."""
    with Image.open(path) as im:
        im.draft("RGB", (240, 240))
        small = im.convert("RGB")
        small.thumbnail((160, 160))
    q = small.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:18]
    counts = sorted(q.getcolors(), reverse=True)
    colors = []
    total = sum(c for c, _ in counts)
    for c, idx in counts:
        rgb = tuple(pal[idx * 3: idx * 3 + 3])
        if any(sum((a - b) ** 2 for a, b in zip(rgb, x["rgb"])) < 700 for x in colors):
            continue
        colors.append({"rgb": rgb, "hex": "#%02X%02X%02X" % rgb, "name": _name(rgb), "share": c / total})
    colors = colors[:5]
    lum = sum(c["share"] * (0.2126 * c["rgb"][0] + 0.7152 * c["rgb"][1] + 0.0722 * c["rgb"][2]) for c in colors)
    lum /= max(1e-6, sum(c["share"] for c in colors))
    fams = {}
    for c in colors:
        f = _family(c["rgb"])
        fams[f] = fams.get(f, 0) + c["share"]
    sat = sum(c["share"] * colorsys.rgb_to_hls(*(v / 255 for v in c["rgb"]))[2] for c in colors)
    return {"palette": colors, "lum": lum, "families": fams, "sat": sat}


def load_cache(root):
    f = Path(root) / "data" / "image-info.json"
    return json.loads(f.read_text()) if f.exists() else {}


def info_for(root, w, cache):
    """Cached analysis keyed by slug + file size (re-computed when the image changes)."""
    src = Path(root) / "static" / w["image"].lstrip("/")
    if not src.exists():
        return None
    size = src.stat().st_size
    key = w["slug"]
    hit = cache.get(key)
    if not hit or hit.get("bytes") != size:
        a = analyse(src)
        hit = {"bytes": size, "palette": [[c["hex"], c["name"], round(c["share"], 3)] for c in a["palette"]],
               "lum": round(a["lum"], 1), "sat": round(a["sat"], 3),
               "families": {k: round(v, 3) for k, v in a["families"].items()}}
        cache[key] = hit
    return hit


def ratio_label(w, h):
    g = gcd(w, h)
    a, b = w // g, h // g
    known = {(9, 20): "9:20", (16, 9): "16:9", (9, 16): "9:16", (16, 10): "16:10", (4, 3): "4:3", (3, 2): "3:2"}
    if (a, b) in known:
        return known[(a, b)]
    r = w / h
    for (x, y), lab in known.items():
        if abs(r - x / y) < 0.01:
            return lab
    return f"{r:.2f}:1"


def fits(w, h, wide):
    if wide:
        if w >= 3840:
            return "4K UHD (3840×2160), QHD (2560×1440) and Full HD (1920×1080) monitors, laptops and iMacs"
        if w >= 2560:
            return "QHD (2560×1440) and Full HD (1920×1080) monitors and laptops"
        return "Full HD (1920×1080) monitors and laptops"
    if h / w >= 2.1:
        return "modern tall phones: iPhone (X and newer), Samsung Galaxy, Google Pixel and most Android phones"
    return "phones and tall screens"


HOWTO_PHONE = """<details class="howto"><summary>How to set it as your phone wallpaper</summary>
<h3>iPhone</h3><ol>
<li>Tap <b>Download</b>, then open the image and tap the Share button → <b>Save Image</b>.</li>
<li>Open <b>Settings → Wallpaper → Add New Wallpaper → Photos</b> and pick the image.</li>
<li>Pinch to adjust, tap <b>Add</b>, then choose <b>Set as Wallpaper Pair</b> (lock and home screen) or <b>Customize Home Screen</b> to use a different home screen.</li></ol>
<h3>Android</h3><ol>
<li>Tap <b>Download</b>; the image is saved to your Downloads / Gallery.</li>
<li><b>Samsung:</b> open it in Gallery → ⋮ → <b>Set as wallpaper</b>. <b>Pixel and most others:</b> open it in Photos → ⋮ → <b>Use as → Wallpaper</b>, or long-press the home screen → <b>Wallpaper &amp; style</b>.</li>
<li>Choose Lock screen, Home screen or both.</li></ol>
<p class="hint">The file is {res}, so it stays sharp on high-resolution screens; your phone may crop the edges slightly to fit its own aspect ratio.</p>
</details>"""

HOWTO_DESKTOP = """<details class="howto"><summary>How to set it as your desktop wallpaper</summary>
<h3>Windows 11 / 10</h3><ol>
<li>Click <b>Download</b> and open your Downloads folder.</li>
<li>Right-click the image → <b>Set as desktop background</b>, or go to <b>Settings → Personalization → Background → Browse photos</b>.</li>
<li>Choose <b>Fill</b> as the fit. With several monitors, right-click the image in Background settings to pick a monitor.</li></ol>
<h3>Mac (macOS)</h3><ol>
<li>Click <b>Download</b>.</li>
<li>Right-click the image in Finder → <b>Set Desktop Picture</b>, or open <b>System Settings → Wallpaper → Add Photo</b>.</li>
<li>Choose <b>Fill Screen</b>.</li></ol>
<p class="hint">At {res} the image is sharp on 4K screens and is scaled down cleanly for QHD and Full HD displays.</p>
</details>"""


def palette_html(info):
    if not info:
        return ""
    sw = "".join(f'<li><span class="sw" style="background:{h}"></span><span class="sw-name">{n}</span>'
                 f'<code>{h}</code></li>' for h, n, _ in info["palette"])
    return f'<div class="palette"><h2>Color palette</h2><ul>{sw}</ul></div>'


def specs_html(w, info, file_bytes):
    W, H = w.get("w"), w.get("h")
    if not (W and H):
        return ""
    wide = bool(w.get("wide"))
    tone = "Dark" if info and info["lum"] < 85 else ("Light" if info and info["lum"] > 170 else "Medium")
    rows = [("Resolution", f"{W} × {H} px"), ("Aspect ratio", ratio_label(W, H)),
            ("Type", "Desktop wallpaper" if wide else "Phone wallpaper (lock and home screen)"),
            ("Best for", fits(W, H, wide)), ("Tone", f"{tone} ({'OLED-friendly dark background' if tone == 'Dark' and not wide else 'works with light and dark mode' if tone == 'Medium' else tone.lower() + ' background'})"),
            ("File", f"JPG, {file_bytes / 1e6:.1f} MB")]
    trs = "".join(f"<tr><th>{k}</th><td>{v}</td></tr>" for k, v in rows)
    return f'<div class="specs"><h2>Details</h2><table>{trs}</table></div>'


def howto_html(w):
    res = f"{w.get('w')}×{w.get('h')}"
    return (HOWTO_DESKTOP if w.get("wide") else HOWTO_PHONE).replace("{res}", res)


def color_distance(a, b):
    """Palette distance between two cached infos (weighted nearest-colour match)."""
    def rgb(h):
        return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    pa = [(rgb(h), s) for h, _, s in a["palette"]]
    pb = [(rgb(h), s) for h, _, s in b["palette"]]
    d = 0.0
    for c, s in pa:
        d += s * min(sum((x - y) ** 2 for x, y in zip(c, c2)) ** 0.5 for c2, _ in pb)
    return d + abs(a["lum"] - b["lum"]) * 0.3


def collection_members(collections, walls, infos):
    """Fill co["items"] for every collection (data/collections.json rules) and return {slug: [collections]}."""
    colls_of = {}
    for co in collections:
        rule = co.get("rule", {})
        members = []
        for x in walls:
            inf = infos.get(x["slug"])
            text = (x["slug"].replace("-", " ") + " " + x["title"]).lower()
            if "text" in rule and not re.search(rule["text"], text):
                continue
            if "lum_max" in rule and not (inf and inf["lum"] <= rule["lum_max"]):
                continue
            if "lum_min" in rule and not (inf and inf["lum"] >= rule["lum_min"]):
                continue
            if "family" in rule and not (inf and inf["families"].get(rule["family"], 0) >= rule.get("share", 0.45)):
                continue
            members.append(x)
        co["items"] = members
        for x in members:
            colls_of.setdefault(x["slug"], []).append(co)
    return colls_of
