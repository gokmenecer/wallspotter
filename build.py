#!/usr/bin/env python3
"""WallSpotter static site generator.

Reads data/wallpapers.csv and pages/*.html, writes the finished site to _site/.
Run `python3 build.py`. Pillow (pip install pillow) is used to make thumbnails for wallpapers stored in the repo.
"""
import csv, hashlib, html, json, re, shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "_site"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
PREFIX = CFG.get("path_prefix", "").rstrip("/")
BASE = CFG["base_url"].rstrip("/") + PREFIX
# changes whenever style.css changes, so browsers fetch the new version instead of a cached one
CSS_VER = hashlib.md5((ROOT / "static" / "assets" / "style.css").read_bytes()).hexdigest()[:8]
ICON_VER = hashlib.md5((ROOT / "static" / "assets" / "img" / "favicon.svg").read_bytes()).hexdigest()[:8]
JS_VER = hashlib.md5((ROOT / "static" / "assets" / "site.js").read_bytes()).hexdigest()[:8]


def with_prefix(text):
    """Point site-relative links at PREFIX (used while testing on username.github.io/repo/)."""
    if not PREFIX:
        return text
    text = re.sub(r'((?:href|src|action|data-fallback)=")/(?!/)', rf"\1{PREFIX}/", text)
    text = re.sub(r'(srcset="[^"]*)', lambda m: re.sub(r'(^srcset="|, )/(?!/)', rf"\1{PREFIX}/", m[1]), text)
    return text.replace('url=/', f'url={PREFIX}/').replace('location.replace("/', f'location.replace("{PREFIX}/')

CATEGORIES = {
    "originals": {"slug": "all-wallpapers", "name": "All Wallpapers", "single": "Original Wallpaper"},
    "mobile": {"slug": "mobile-wallpaper", "name": "Mobile Wallpapers", "single": "Mobile Wallpaper"},
    "desktop": {"slug": "desktop-wallpaper", "name": "Desktop Wallpapers", "single": "Desktop Wallpaper"},
}
PIN_SIZE = re.compile(r"(https://i\.pinimg\.com/)(\d+x|originals)(/.+)$")
esc = html.escape


# ---------- data ----------
def load_wallpapers():
    rows = []
    sizes_file = ROOT / "data" / "pin-sizes.json"
    pin_sizes = json.loads(sizes_file.read_text()) if sizes_file.exists() else {}
    with open(ROOT / "data" / "wallpapers.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r = {k: (v or "").strip() for k, v in r.items()}
            if not r.get("slug") or not r.get("image"):
                continue
            if r["category"] not in CATEGORIES:
                raise SystemExit(f"Unknown category '{r['category']}' for {r['slug']} (use originals, mobile or desktop)")
            r["title"] = r.get("title") or CATEGORIES[r["category"]]["single"]
            r["url"] = f"/{r['slug']}/"
            m = PIN_SIZE.match(r["image"])
            if m:
                r["thumb"] = f"{m[1]}236x{m[3]}"
                r["thumb2x"] = f"{m[1]}474x{m[3]}"
                r["large"] = f"{m[1]}736x{m[3]}"
                r["full"] = f"{m[1]}originals{m[3]}"
                dims = pin_sizes.get(Path(m[3]).stem)
                if dims:
                    r["w"], r["h"] = dims
            else:
                r["thumb"] = r["thumb2x"] = r["large"] = r["full"] = r["image"]
                stem = Path(r["image"]).with_suffix("")
                for size in ("thumb", "large"):
                    if (ROOT / "static" / f"{stem}-{size}.jpg".lstrip("/")).exists():
                        r[size] = f"{stem}-{size}.jpg"
                r["thumb2x"] = r["large"]
                if r["thumb"] == r["image"] and r["image"].startswith("/"):
                    # no hand-made thumbnail: one is generated at build time
                    r["thumb"] = r["thumb2x"] = f"/assets/thumbs/{Path(r['image']).stem}.jpg"
                    r["_make_thumb"] = True
                    try:
                        from PIL import Image
                        with Image.open(ROOT / "static" / r["image"].lstrip("/")) as im:
                            r["wide"] = im.width > im.height
                            r["w"], r["h"] = im.size
                    except ImportError:
                        pass
                    if r.get("wide"):
                        # big desktop originals: show a lighter 1920px copy on the page, keep the full file for download
                        r["large"] = f"/assets/thumbs/{Path(r['image']).stem}-1920.jpg"
            if not r.get("w") and r["image"].startswith("/"):
                try:
                    from PIL import Image
                    with Image.open(ROOT / "static" / r["image"].lstrip("/")) as im:
                        r["w"], r["h"] = im.size
                except (ImportError, OSError):
                    pass
            r["wide"] = r.get("wide") or r["category"] == "desktop"
            r["_order"] = len(rows)  # position in the CSV: lines higher up are newer
            rows.append(r)
    slugs = [r["slug"] for r in rows]
    dupes = {s for s in slugs if slugs.count(s) > 1}
    if dupes:
        raise SystemExit(f"Duplicate slugs in wallpapers.csv: {', '.join(sorted(dupes))}")
    # newest date first; on the same date, the line higher up in the CSV comes first
    rows.sort(key=lambda r: (r["date"], -r["_order"]), reverse=True)
    return rows


def natural_key(s):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


# ---------- layout ----------
def head_tags(title, desc, path, image=None, shared=False):
    full_title = f"{title} | {CFG['site_name']}" if title else f"{CFG['site_name']} | {CFG['tagline']}"
    img = image or BASE + "/assets/img/og-logo.png"
    if img.startswith("/"):
        img = BASE + img
    ga = CFG.get("google_analytics", [])
    ga_tags = ""
    if ga:
        cfg_lines = "".join(f"gtag('config','{g}');" for g in ga)
        ga_tags = (f'<script async src="https://www.googletagmanager.com/gtag/js?id={ga[0]}"></script>'
                   f"<script>window.dataLayer=window.dataLayer||[];function gtag(){{dataLayer.push(arguments);}}"
                   f"gtag('js',new Date());{cfg_lines}</script>")
    ads = ""
    if CFG.get("adsense_client") and not shared:  # never show ads on pages with wallpapers we don't own
        ads = (f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={CFG["adsense_client"]}" '
               f'crossorigin="anonymous"></script>')
    cf = ""
    if CFG.get("cloudflare_analytics_token"):
        cf = ("<script defer src=\"https://static.cloudflareinsights.com/beacon.min.js\" "
              f"data-cf-beacon='{{\"token\": \"{CFG['cloudflare_analytics_token']}\"}}'></script>")
    return f"""<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{f'<meta name="p:domain_verify" content="{esc(CFG["pinterest_verify"])}"/>' if CFG.get("pinterest_verify") else ""}
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{BASE}{path}">{'<meta name="robots" content="noindex">' if PREFIX else ('<meta name="robots" content="noindex, follow">' if shared else '')}
<meta property="og:site_name" content="{esc(CFG['site_name'])}">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{BASE}{path}">
<meta property="og:image" content="{esc(img)}">
<meta property="og:type" content="website">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#1d2129">
<link rel="icon" href="/assets/img/favicon.svg?v={ICON_VER}" type="image/svg+xml">
<link rel="icon" href="/assets/img/favicon.png?v={ICON_VER}" type="image/png" sizes="180x180">
<link rel="shortcut icon" href="/favicon.ico?v={ICON_VER}">
<link rel="apple-touch-icon" href="/assets/img/favicon.png?v={ICON_VER}">
<link rel="stylesheet" href="/assets/style.css?v={CSS_VER}">
<script>(function(d){{d.classList.add('js');try{{var t=localStorage.getItem('ws-theme');if(t==='light'||t==='dark')d.setAttribute('data-theme',t)}}catch(e){{}}}})(document.documentElement)</script>
<script defer src="/assets/site.js?v={JS_VER}"></script>
{ga_tags}
{ads}
{cf}"""


def nav_coffee():
    url = CFG.get("coffee_url")
    if not url:
        return ""
    return (f'<a class="nav-coffee" href="{esc(url)}" target="_blank" rel="noopener" aria-label="Buy me a coffee">'
            '<span aria-hidden="true">&#9749;</span><span class="nav-coffee-text"> Buy me a coffee</span></a>')


def nav(active=""):
    items = [("/", "Home", "home"), ("/all-wallpapers/", "All Wallpapers", "originals"), ("/mobile-wallpaper/", "Mobile", "mobile"),
             ("/desktop-wallpaper/", "Desktop", "desktop"), ("/live-wallpapers/", "Live", "live"), ("/collections/", "Collections", "collections"),
             ("/guides/", "Guides", "guides"), ("/about-us/", "About", "about")]
    links = "".join(f'<a href="{u}"{" aria-current=\"page\"" if k == active else ""}>{t}</a>' for u, t, k in items)
    return f"""<header class="top">
  <a class="brand" href="/"><img class="logo-dark" src="/assets/img/logo.svg?v={ICON_VER}" alt="{esc(CFG['site_name'])}" width="416" height="96"><img class="logo-light" src="/assets/img/logo-light.svg?v={ICON_VER}" alt="{esc(CFG['site_name'])}" width="416" height="96"></a>
  <div class="top-right"><nav>{links}</nav>{nav_coffee()}<button class="theme-btn" type="button" aria-label="Switch theme">☀️</button></div>
</header>"""


def coffee_link(cls="coffee"):
    url = CFG.get("coffee_url")
    if not url:
        return ""
    return f'<a class="{cls}" href="{esc(url)}" target="_blank" rel="noopener">&#9749; Buy me a coffee</a>'


def coffee_box():
    if not CFG.get("coffee_url"):
        return ""
    return ('<p class="coffee-box">Like this wallpaper? It&rsquo;s free &mdash; if you want to support new designs, '
            + coffee_link() + '</p>')


def coffee_strip():
    if not CFG.get("coffee_url"):
        return ""
    return ('<div class="coffee-strip"><p>All wallpapers here are free to download. '
            'If you enjoy them, you can support new designs.</p>' + coffee_link() + '</div>')


def footer():
    social = "".join(f'<a href="{esc(u)}" rel="noopener">{esc(n)}</a>' for n, u in CFG.get("social", {}).items())
    return f"""<footer class="foot">
  <div class="foot-links">
    <a href="/about-us/">About Us</a><a href="/about-wallpapers/">About Wallpapers</a><a href="/guides/">Guides</a>
    <a href="/363-2/contact-us/">Contact</a><a href="/privacy-policy/">Privacy Policy</a>
    <a href="/terms-conditions/">Terms &amp; Conditions</a><a href="/sitemap/">Sitemap</a>
  </div>
  <div class="foot-social">{social}</div>
  <p>&copy; {date.today().year} {esc(CFG['site_name'])}. Every wallpaper on this site is an original design created by WallSpotter.</p>
</footer>"""


def page(title, desc, path, body, active="", image=None, extra_head="", shared=False):
    return f"""<!doctype html>
<html lang="en">
<head>
{head_tags(title, desc, path, image, shared)}
{extra_head}
</head>
<body{f' class="at-{active}"' if active else ""}{f' data-likes-api="{esc(CFG["likes_api"])}"' if CFG.get("likes_api") else ""}>
<a class="rail rail-l" href="/mobile-wallpaper/" tabindex="-1">Mobile Wallpapers &middot; Phone &middot; 9:20</a>
<a class="rail rail-r" href="/desktop-wallpaper/" tabindex="-1">Desktop Wallpapers &middot; PC &middot; 16:9</a>
{nav(active)}
<main>
{body}
</main>
{footer()}
</body>
</html>
"""


def dims_attr(w, width):
    """width/height attributes so the browser reserves the right space before the image loads (no layout shift)."""
    if not w.get("w") or not w.get("h"):
        return ""
    return f' width="{width}" height="{round(width * w["h"] / w["w"])}"'


def card(w, eager=False):
    loading = "eager" if eager else "lazy"
    srcset = f' srcset="{esc(w["thumb"])} 1x, {esc(w["thumb2x"])} 2x"' if w["thumb"] != w["thumb2x"] else ""
    cls = "card" + (" wide" if w.get("wide") else "")
    cap = (f'<span class="card-cap">{esc(w["title"])}</span>'
           if w["title"] != CATEGORIES[w["category"]]["single"] else "")
    return (f'<a class="{cls}" href="{w["url"]}" data-id="{w["slug"]}"><img src="{esc(w["thumb"])}"{srcset} '
            f'alt="{esc(w["title"])}"{dims_attr(w, 480)} loading="{loading}" decoding="async">{cap}</a>')


def grid(items, wide_title="Desktop wallpapers", even=False):
    """Portrait wallpapers in a masonry grid; landscape ones in their own wide grid below.
    even=True: a row-by-row grid (newest first, left to right) for same-size wallpapers like Originals."""
    tall = [w for w in items if not w.get("wide")]
    wide = [w for w in items if w.get("wide")]
    out = ""
    if tall:
        out += f'<div class="{"grid-even" if even else "grid"}">' + "".join(card(w, i < 6) for i, w in enumerate(tall)) + "</div>"
    if wide:
        if tall and wide_title:
            out += f'<h3 class="sub-title">{esc(wide_title)}</h3>'
        out += '<div class="grid-wide">' + "".join(card(w, not tall and i < 3) for i, w in enumerate(wide)) + "</div>"
    return out


def write(path, content):
    target = OUT / path.lstrip("/")
    if path.endswith("/"):
        target = target / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(with_prefix(content), encoding="utf-8")


def redirect(from_path, to_path):
    to = BASE + to_path
    write(from_path, f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>Redirecting…</title><link rel="canonical" href="{to}">
<meta name="robots" content="noindex"><meta http-equiv="refresh" content="0; url={to_path}">
<script>location.replace("{to_path}"+location.hash)</script></head>
<body><a href="{to_path}">Continue</a></body></html>""")


def make_thumbs(walls, width=480):
    """Create small preview images for wallpapers stored in the repo (static/...)."""
    todo = [w for w in walls if w.get("_make_thumb")]
    if not todo:
        return
    from PIL import Image
    for w in todo:
        src = ROOT / "static" / w["image"].lstrip("/")
        dst = OUT / w["thumb"].lstrip("/")
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as im:
            im = im.convert("RGB")
            if w.get("wide"):
                big = im.copy()
                big.thumbnail((1920, 1920), Image.LANCZOS)
                big.save(OUT / w["large"].lstrip("/"), "JPEG", quality=84, optimize=True, progressive=True)
            tw = width * 2 if w.get("wide") else width
            im.thumbnail((tw, tw * 4), Image.LANCZOS)
            im.save(dst, "JPEG", quality=82, optimize=True, progressive=True)


def make_social(walls):
    """1080x1350 post images (blurred background + rounded card) for automatic social posts."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    font = None
    for fp in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if Path(fp).exists():
            font = ImageFont.truetype(fp, 30)
    font = font or ImageFont.load_default()
    for w in walls:
        if w.get("wide") or not w["image"].startswith("/"):
            continue
        dst = OUT / "assets" / "social" / f"{w['slug']}.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(ROOT / "static" / w["image"].lstrip("/")) as im:
            src = im.convert("RGB")
        W, H = src.size
        if W / H > 0.45:
            cw = int(H * 0.45); x0 = (W - cw) // 2; src = src.crop((x0, 0, x0 + cw, H))
        else:
            ch = int(W / 0.45); y0 = (H - ch) // 2; src = src.crop((0, y0, W, y0 + ch))
        bg = src.resize((1080, 2400)).crop((0, 525, 1080, 1875)).filter(ImageFilter.GaussianBlur(40))
        bg = ImageEnhance.Brightness(bg).enhance(0.45)
        card = src.resize((535, 1190), Image.LANCZOS)
        m = Image.new("L", (535, 1190), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, 534, 1189), radius=36, fill=255)
        sh = Image.new("L", (1080, 1350), 0); ImageDraw.Draw(sh).rounded_rectangle((272, 62, 807, 1252), radius=36, fill=170)
        bg.paste((0, 0, 0), (0, 0), sh.filter(ImageFilter.GaussianBlur(22)))
        bg.paste(card, ((1080 - 535) // 2, 50), m)
        d = ImageDraw.Draw(bg); t = "wallspotter.com"; tw = d.textlength(t, font=font)
        d.text(((1080 - tw) / 2, 1268), t, font=font, fill=(245, 245, 245))
        bg.save(dst, "JPEG", quality=90, optimize=True)


def make_media(walls):
    """Phone/monitor mockups and Instagram Reels videos, only for wallpapers that are
    not yet shared on Instagram and Threads (see data/social-posted.json)."""
    import shutil as _sh
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import media
    state_file = ROOT / "data" / "social-posted.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    pending = [w for w in walls if w["image"].startswith("/")
               and not {"instagram", "threads"} <= set(state.get(w["slug"], {}))]
    can_video = _sh.which("ffmpeg") is not None
    for w in pending[:40]:
        src = ROOT / "static" / w["image"].lstrip("/")
        mock = OUT / "assets" / "mockup" / f"{w['slug']}.jpg"
        reel = OUT / "assets" / "reels" / f"{w['slug']}.mp4"
        mock.parent.mkdir(parents=True, exist_ok=True)
        reel.parent.mkdir(parents=True, exist_ok=True)
        try:
            (media.desktop_mockup if w.get("wide") else media.phone_mockup)(src, mock)
        except Exception as e:  # never break the site build over a social asset
            print(f"media for {w['slug']} failed: {e}")
    # the 23:00 recap Reel of the day (data/daily-reels.json, status "pending")
    daily_file = ROOT / "data" / "daily-reels.json"
    daily = json.loads(daily_file.read_text()) if daily_file.exists() else {}
    by_slug = {w["slug"]: w for w in walls}
    for day, d in daily.items():
        if d.get("status") != "pending" or not can_video:
            continue
        items = [(ROOT / "static" / by_slug[s]["image"].lstrip("/"), bool(by_slug[s].get("wide")))
                 for s in d["slugs"] if s in by_slug]
        if not items:
            continue
        dst = OUT / "assets" / "reels" / f"daily-{day}.mp4"
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            media.make_daily_reel(items, dst, seed=int(day.replace("-", "")) % 997, track=d.get("track"), per_image=5.0)
            print(f"daily reel {day}: {len(items)} wallpapers")
        except Exception as e:
            print(f"daily reel {day} failed: {e}")


# ---------- build ----------
HOME_ICONS = {
    "trending": '<path d="M12 2.5c.6 3.4 5.8 5.6 5.8 11.1A5.8 5.8 0 0 1 12 21.5a5.8 5.8 0 0 1-5.8-5.9c0-2.5 1.3-4.3 2.6-5.5.2 1.5.9 2.4 1.7 2.800C10.2 9.3 10.3 5.5 12 2.500z"/>',
    "latest": '<path d="M10.5 4l1.9 5.1 5.1 1.9-5.1 1.9-1.9 5.1-1.9-5.100L3.5 11l5.1-1.900z"/><path d="M18.5 14.500v5M16 17h5M18.5 3v4M16.5 5h4"/>',
    "live": '<circle cx="12" cy="12" r="9"/><path d="M10 8.500v7l5.500-3.500z"/>',
    "desktop": '<rect x="2.5" y="4" width="19" height="12.5" rx="2"/><path d="M12 16.500V20.500M8 20.500h8"/>',
}


def home_head(icon, title, sub, link=""):
    """Large home page section heading: icon tile, title, one line of text and an optional "See all" link."""
    more = f'<a class="home-more" href="{link}">See all &rarr;</a>' if link else ""
    return (f'<div class="home-head"><span class="home-icon home-icon-{icon}"><svg viewBox="0 0 24 24" aria-hidden="true">{HOME_ICONS[icon]}</svg></span>'
            f'<div><h2>{esc(title)}</h2><p>{esc(sub)}</p></div>{more}</div>')


def trending_walls(originals):
    """Most-visited wallpapers for the home page strip. data/trending.json is written before each deploy by
    scripts/cf_stats.py --trending (Cloudflare, real visitors); without it, the Threads top list is used."""
    by_slug = {w["slug"]: w for w in originals}
    order = []
    try:
        order = [slug for slug, _ in json.loads((ROOT / "data" / "trending.json").read_text())["pages"]]
    except Exception:
        try:
            order = [p["slug"] for p in json.loads((ROOT / "data" / "threads-top.json").read_text())["posts"]]
        except Exception:
            return []
    seen, out = set(), []
    for slug in order:
        if slug in by_slug and slug not in seen:
            seen.add(slug)
            out.append(by_slug[slug])
    return out


def load_lives(walls):
    """Live (moving) wallpapers: data/live.json, newest first. Files: static/assets/live/<source>.mp4 and <source>-preview.mp4."""
    f = ROOT / "data" / "live.json"
    by_slug = {w["slug"]: w for w in walls}
    out = []
    for lv in (json.loads(f.read_text(encoding="utf-8")) if f.exists() else []):
        src = by_slug.get(lv["source"])
        if not src:
            continue
        base = f'/assets/live/{src["slug"]}'
        out.append({**lv, "slug": src["slug"], "title": src["title"], "source": src, "file": base + ".mp4", "preview": base + "-preview.mp4",
                    "url": f'/live-wallpapers/{src["slug"]}/', "mb": (ROOT / "static" / "assets" / "live" / f'{src["slug"]}.mp4').stat().st_size / 1e6})
    return out


def pager_card(x, kind):
    new = kind == "new"
    word = "Newer" if new else "Older"
    thumb = f'<span class="pg-pic"><img src="{esc(x["thumb"])}" alt="" loading="lazy" decoding="async"></span>'
    arrow = f'<span class="pg-arrow" aria-hidden="true">{"&larr;" if new else "&rarr;"}</span>'
    sparks = '<i class="pg-spark" aria-hidden="true">✦</i><i class="pg-spark" aria-hidden="true">✦</i><i class="pg-spark" aria-hidden="true">✦</i>' if new else ""
    text = f'<span class="pg-txt"><span class="pg-word">{word}</span><span class="pg-title">{esc(x["title"])}</span></span>'
    inner = (arrow + thumb + text) if new else (text + thumb + arrow)
    return f'<a class="pg pg-{kind}" href="{x["url"]}" aria-label="{word} wallpaper: {esc(x["title"])}">{inner}{sparks}</a>'


def live_card(lv):
    return (f'<a class="live-card" href="{lv["url"]}"><video data-live-card muted loop playsinline preload="none" poster="{esc(lv["source"]["thumb2x"])}" '
            f'data-src="{lv["preview"]}" width="360" height="800" aria-hidden="true" tabindex="-1"></video>'
            f'<span class="live-tag">Live</span><span class="live-cap">{esc(lv["title"])}</span></a>')


LIVE_HOWTO = """<h2>How to use a live wallpaper</h2>
<div class="live-how"><div><h3>Samsung Galaxy</h3>
<p>Galaxy phones accept a video as wallpaper if it is shorter than 15 seconds and under 100 MB. Every live wallpaper here fits.</p>
<ol><li>Tap <b>Download live version</b>.</li><li>Open the video in <b>Gallery</b> and tap the <b>More options</b> icon.</li><li>Tap <b>Set as wallpaper</b> and choose the lock screen.</li></ol></div>
<div><h3>iPhone</h3>
<p>On iOS 17 or later, a Live Photo can play on the lock screen each time the screen wakes. A video has to be turned into a Live Photo first.</p>
<ol><li>Download the video and save it to <b>Photos</b>.</li><li>Convert it with a video-to-Live-Photo app from the App Store.</li><li>Go to <b>Settings &rsaquo; Wallpaper &rsaquo; Add New Wallpaper &rsaquo; Photos &rsaquo; Live Photo</b>, pick it and tap <b>Add</b>.</li></ol>
<p>It plays for a moment when the phone wakes, then rests as a still image.</p></div>
<div><h3>Other Android phones</h3>
<p>Some brands let you pick a video in the wallpaper settings. If yours does not, a video wallpaper app from Google Play can do it. A moving background uses a little more battery than a still one.</p></div></div>"""


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "static", OUT)
    walls = load_wallpapers()
    make_thumbs(walls)
    make_social([w for w in walls if w["category"] == "originals"])
    make_media([w for w in walls if w["category"] == "originals"])
    sitemap_urls = ["/"]
    lives = load_lives(walls)
    live_by_source = {lv["source"]["slug"]: lv for lv in lives}

    # Home
    intro = (ROOT / "pages" / "_home-intro.html").read_text(encoding="utf-8")
    originals = [w for w in walls if w["category"] == "originals"]
    originals_block = ""
    if originals:
        tall_own = [w for w in originals if not w.get("wide")][:8]
        top_row, bottom_row = tall_own[:4], tall_own[4:]
        rows = f'<div class="grid-rows">{"".join(card(w, True) for w in top_row)}</div>'
        rows += ('<div class="see-all-wrap"><a class="btn-glow" href="/all-wallpapers/">'
                 'See all wallpapers <span aria-hidden="true">&rarr;</span></a></div>')
        if bottom_row:
            rows += f'<div class="grid-rows">{"".join(card(w) for w in bottom_row)}</div>'
        originals_block = home_head("latest", "Latest Wallpapers", "Original designs by WallSpotter, free to download.") + rows
    trending = trending_walls(originals)
    if len(trending) >= 5:
        # one sideways-scrolling row, in order of visits, phone and desktop wallpapers together
        strip = "".join(card(w, i < 6) for i, w in enumerate(trending[:12]))
        arrows = ('<div class="strip-nav"><button type="button" data-strip="-1" aria-label="Scroll back" disabled>&larr;</button>'
                  '<button type="button" data-strip="1" aria-label="Scroll forward">&rarr;</button></div>')
        originals_block = ('<section class="trend">'
                           + home_head("trending", "Trending Now", "The most viewed wallpapers of the last two weeks.").removesuffix("</div>") + arrows + "</div>"
                           + f'<div class="strip" tabindex="0" role="group" aria-label="Trending wallpapers">{strip}</div></section>' + originals_block)
    if lives:
        originals_block += (home_head("live", "Live Wallpapers", "Wallpapers that move, in a seamless loop.", "/live-wallpapers/")
                            + f'<div class="live-grid">{"".join(live_card(lv) for lv in lives[:4])}</div>')
    wide_own = [w for w in originals if w.get("wide")][:3]
    if wide_own:
        originals_block += (home_head("desktop", "Desktop Wallpapers", "4K backgrounds for your computer.", "/desktop-wallpaper/")
                            + grid(wide_own, wide_title=""))
    show = [w for w in originals if not w.get("wide")][:8] or walls[:6]
    show_wide = [w for w in originals if w.get("wide")][:8]

    def slides(items):
        return "".join(f'<img src="{esc(w["thumb2x"])}" alt="" {"class=\"on\" " if i == 0 else ""}loading="{"eager" if i < 2 else "lazy"}" decoding="async">'
                       for i, w in enumerate(items))
    phone = f"""<a class="showcase show-phone" href="/mobile-wallpaper/" aria-label="Mobile wallpapers">
  <div class="phone"><div class="screen">{slides(show)}</div><span class="island"></span>
  <span class="lock"><span class="lock-date" data-date></span><span class="lock-time" data-time>9:41</span></span></div>
</a>"""
    monitor = f"""<a class="showcase show-pc" href="/desktop-wallpaper/" aria-label="Desktop wallpapers">
  <div class="pc"><div class="screen">{slides(show_wide)}<span class="pc-bar"><i></i><i></i><i></i><i></i><b data-time>9:41</b></span></div></div>
  <span class="pc-neck"></span><span class="pc-foot"></span>
</a>""" if show_wide else ""
    body = f"""<section class="hero hero-split{"" if monitor else " no-pc"}">{monitor}<div class="hero-text"><h1>{esc(CFG['site_name'])}</h1><p>{esc(CFG['tagline'])} — free mobile and desktop wallpapers.</p>
<p class="hero-links"><a class="btn" href="/all-wallpapers/">Explore all wallpapers</a><a class="btn ghost" href="/mobile-wallpaper/">Mobile</a><a class="btn ghost" href="/desktop-wallpaper/">Desktop</a></p></div>
{phone}</section>
{originals_block}
{coffee_strip()}
<details class="about-box"><summary>About wallpapers</summary>{intro}</details>"""
    write("/", page("", CFG["description"], "/", body, "home"))

    # Category pages
    for key, c in CATEGORIES.items():
        items = [w for w in walls if w["category"] == key]
        if key == "originals":
            if not items:
                continue
            body = (f'<h1 class="section-title">{c["name"]}</h1><p class="count">{len(items)} wallpapers. '
                    f'Original phone and desktop wallpapers designed by WallSpotter, free to download for personal use.</p>'
                    f'{grid(items, even=True)}')
            desc = f"All original phone and desktop wallpapers designed by {CFG['site_name']}, free to download."
        else:
            want_wide = key == "desktop"
            own = [w for w in walls if w["category"] in ("originals", key) and bool(w.get("wide")) == want_wide]
            if not own:
                continue
            kind = "desktop" if want_wide else "phone"
            body = (f'<h1 class="section-title">{c["name"]}</h1><p class="count">{len(own)} wallpapers. '
                    f'Original {kind} wallpapers designed by WallSpotter, free to download for personal use.</p>'
                    f'{grid(own, wide_title="", even=True)}')
            desc = f"Original {kind} wallpapers designed by {CFG['site_name']}, free to download."
        write(f"/{c['slug']}/", page(c["name"], desc,
                                    f"/{c['slug']}/", body, key))
        if key == "originals":
            redirect("/originals/", f"/{c['slug']}/")
        redirect(f"/category/{c['slug']}/", f"/{c['slug']}/")
        sitemap_urls.append(f"/{c['slug']}/")

    # Facts computed from each image (palette, size…), cached in data/image-info.json
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "scripts"))
    import pageinfo
    info_cache = pageinfo.load_cache(ROOT)
    infos = {}
    for x in walls:
        if x["image"].startswith("/"):
            try:
                infos[x["slug"]] = pageinfo.info_for(ROOT, x, info_cache)
            except Exception as e:
                print(f"image info for {x['slug']} failed: {e}")
    (ROOT / "data" / "image-info.json").write_text(json.dumps(info_cache, indent=0, sort_keys=True) + "\n")
    series_file = ROOT / "data" / "series.json"
    series_list = json.loads(series_file.read_text()) if series_file.exists() else []
    by_slug = {x["slug"]: x for x in walls}
    series_of = {}
    for sr in series_list:
        for sl in sr.get("slugs", []) + ([sr["desktop"]] if sr.get("desktop") else []):
            series_of[sl] = sr

    # Collections (data/collections.json): theme pages chosen by title words or measured colours
    coll_file = ROOT / "data" / "collections.json"
    collections = json.loads(coll_file.read_text()) if coll_file.exists() else []
    colls_of = pageinfo.collection_members(collections, originals, infos)
    collections = [co for co in collections if len(co["items"]) >= 6]

    def coll_card(co):
        thumbs = [x for x in co["items"] if not x.get("wide")][:3] or co["items"][:3]
        imgs = "".join(f'<img src="{esc(x["thumb"])}" alt="" loading="lazy" decoding="async">' for x in thumbs)
        return (f'<a class="coll-card" href="/collections/{co["slug"]}/"><span class="coll-thumbs">{imgs}</span>'
                f'<span class="coll-name">{esc(co["title"])}</span><span class="coll-count">{len(co["items"])} wallpapers</span>'
                f'<span class="coll-short">{esc(co["short"])}</span></a>')

    if collections:
        body = ('<h1 class="section-title">Wallpaper Collections</h1><p class="count">Browse WallSpotter wallpapers by style, '
                'mood and colour. Each collection updates itself when a new design that fits it is added.</p>'
                f'<div class="coll-grid">{"".join(coll_card(co) for co in collections)}</div>')
        write("/collections/", page("Wallpaper Collections", "Browse original WallSpotter phone and desktop wallpapers by style, mood and colour.",
                                    "/collections/", body, "collections"))
        sitemap_urls.append("/collections/")
        for co in collections:
            paras = "".join(f"<p>{esc(t)}</p>" for t in co.get("intro", []))
            tips = "".join(f"<li>{esc(t)}</li>" for t in co.get("tips", []))
            tall_n = sum(1 for x in co["items"] if not x.get("wide"))
            wide_n = len(co["items"]) - tall_n
            counts = f"{tall_n} phone" + (f" and {wide_n} desktop" if wide_n else "") + " wallpapers"
            others = "".join(f'<a href="/collections/{o["slug"]}/">{esc(o["title"])}</a>' for o in collections if o is not co)
            body = (f'<p class="crumb"><a href="/collections/">Collections</a></p>'
                    f'<h1 class="section-title">{esc(co["title"])}</h1>'
                    f'<div class="coll-intro">{paras}<p class="count">{counts}, all original and free to download.</p></div>'
                    f'{grid(co["items"], even=True)}'
                    + (f'<section class="coll-tips"><h2>Tips for using {esc(co["title"].lower())}</h2><ul>{tips}</ul></section>' if tips else "")
                    + f'<nav class="chips" aria-label="Other collections"><span>More collections:</span>{others}</nav>')
            path = f"/collections/{co['slug']}/"
            write(path, page(co["title"], co["short"] + " Original, free phone and desktop wallpapers by WallSpotter.",
                             path, body, "collections", image=co["items"][0]["large"]))
            sitemap_urls.append(path)
    live = {co["slug"] for co in collections}

    # Guides (data/guides/*.html, first line "<!-- Title | description | date | collection slug -->")
    guides = []
    for f in sorted((ROOT / "data" / "guides").glob("*.html")):
        raw = f.read_text(encoding="utf-8")
        m = re.match(r"<!--\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([a-z0-9-]*)\s*-->\s*", raw)
        guides.append({"slug": f.stem, "title": m[1], "desc": m[2], "date": m[3], "coll": m[4], "html": raw[m.end():],
                       "url": f"/guides/{f.stem}/"})
    coll_by = {co["slug"]: co for co in collections}
    if guides:
        cards = "".join(f'<a class="guide-card" href="{g["url"]}"><span class="guide-name">{esc(g["title"])}</span>'
                        f'<span class="guide-desc">{esc(g["desc"])}</span><span class="guide-more">Read the guide &rarr;</span></a>'
                        for g in guides)
        body = ('<h1 class="section-title">Wallpaper Guides</h1><p class="count">Practical, step-by-step help for setting up '
                'wallpapers on iPhone, Android, Windows and Mac, and for choosing the right image for your screen.</p>'
                f'<div class="guide-grid">{cards}</div>')
        write("/guides/", page("Wallpaper Guides", "Step-by-step guides for setting wallpapers on iPhone, Android, Windows and Mac, "
                               "and choosing the right resolution.", "/guides/", body, "guides"))
        sitemap_urls.append("/guides/")
        for g in guides:
            co = coll_by.get(g["coll"])
            try_html = ""
            if co:
                pick = [x for x in co["items"] if not x.get("wide")][:4] + [x for x in co["items"] if x.get("wide")][:2]
                try_html = (f'<h2 class="section-title">Wallpapers to try: {esc(co["title"])}</h2>{grid(pick)}'
                            f'<p class="see-coll"><a class="btn ghost" href="/collections/{co["slug"]}/">See the whole collection &rarr;</a></p>')
            others = "".join(f'<a href="{o["url"]}">{esc(o["title"])}</a>' for o in guides if o is not g)
            d = date.fromisoformat(g["date"])
            body = (f'<p class="crumb"><a href="/guides/">Guides</a></p><article class="prose guide">'
                    f'<h1>{esc(g["title"])}</h1><p class="guide-meta">By WallSpotter &middot; {d.strftime("%B")} {d.day}, {d.year}</p>'
                    f'{g["html"]}</article>{try_html}'
                    f'<nav class="chips" aria-label="More guides"><span>More guides:</span>{others}</nav>')
            ld = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"], "description": g["desc"],
                  "datePublished": g["date"], "author": {"@type": "Organization", "name": CFG["site_name"]},
                  "publisher": {"@type": "Organization", "name": CFG["site_name"]},
                  "mainEntityOfPage": CFG["base_url"].rstrip("/") + g["url"]}
            write(g["url"], page(g["title"], g["desc"], g["url"], body, "guides",
                                 image=co["items"][0]["large"] if co else None,
                                 extra_head=f'<script type="application/ld+json">{json.dumps(ld)}</script>'))
            sitemap_urls.append(g["url"])
    guide_for = {k: next((g for g in guides if g["slug"] == s), None) for k, s in
                 (("phone", "iphone-lock-screen-and-home-screen-wallpaper"), ("android", "set-wallpaper-samsung-galaxy-and-google-pixel"),
                  ("desktop", "4k-desktop-wallpaper-windows-mac-multiple-monitors"))}

    # Wallpaper pages
    for i, w in enumerate(walls):
        # Newer / Older stay inside the same category and stop at its first / last wallpaper
        section = [x for x in walls if x["category"] == w["category"]]
        same = [x for x in section if x is not w]
        idx = section.index(w)
        newer = section[idx - 1] if idx > 0 else None
        older = section[idx + 1] if idx + 1 < len(section) else None
        start = same.index(older) if older in same else 0
        related = (same[start:] + same[:start])[:12]
        cat = CATEGORIES[w["category"]]
        crumb = CATEGORIES["desktop" if w.get("wide") else "mobile"]
        pin = f'<a class="btn ghost" href="{esc(w["pin"])}" rel="noopener">View on Pinterest</a>' if w.get("pin") else ""
        is_orig = w["category"] == "originals"
        desc_html = f'<p class="desc">{esc(w["description"])}</p>' if w.get("description") else ""
        if is_orig:
            button = (f'<a class="btn" href="{esc(w["full"])}" download="wallspotter-{w["slug"]}.jpg">Download</a>')
            hint = (f"Free for personal use as a {'desktop' if w.get('wide') else 'phone'} wallpaper. &copy; WallSpotter.")
        else:
            button = (f'<a class="btn" id="dl" href="{esc(w["full"])}" data-fallback="{esc(w["large"])}" '
                      f'target="_blank" rel="noopener">Open full size</a>')
            hint = ("Open the full-size image, then press and hold (phone) or right-click (computer) to save it.<br>"
                    "Shared from Pinterest. All rights belong to the original creator &mdash; if this is your work, "
                    "<a href=\"/363-2/contact-us/\">contact us</a> and we'll credit or remove it.")
        like_btn = ""
        if CFG.get("likes_api"):
            like_btn = (f'<button class="like-btn" type="button" data-like="{w["slug"]}" aria-pressed="false" aria-label="Like this wallpaper">'
                        '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.6-9.2C.9 8.4 3 5 6.4 5c2 0 3.6 1.1 4.6 2.6C12 6.1 13.6 5 15.6 5 19 5 21.1 8.4 19.6 11.8 17.5 16.4 12 21 12 21z"/></svg>'
                        '<span data-count></span></button>')
        preview_btn = ""
        preview_dialog = ""
        if not w.get("wide"):
            preview_btn = '<button class="btn ghost" type="button" data-preview>Preview on lock screen</button>'
            preview_dialog = f"""<dialog class="preview" id="preview" aria-label="Lock screen preview">
  <div class="phone phone-lg"><div class="screen"><img class="on" src="{esc(w['large'])}" alt="{esc(w['title'])} on a phone lock screen"></div>
  <span class="island"></span><span class="lock"><span class="lock-date" data-date></span><span class="lock-time" data-time>9:41</span></span>
  <span class="lock-bar"></span></div>
  <button class="preview-close" type="button" data-close aria-label="Close preview">&times;</button>
</dialog>"""
        pager = ""
        if newer:
            pager += pager_card(newer, "new")
        if older:
            pager += pager_card(older, "old")
        info = infos.get(w["slug"])
        src_file = ROOT / "static" / w["image"].lstrip("/") if w["image"].startswith("/") else None
        specs = pageinfo.specs_html(w, info, src_file.stat().st_size) if (is_orig and src_file and src_file.exists()) else ""
        extra = ""
        if is_orig and info:
            keys = ("desktop",) if w.get("wide") else ("phone", "android")
            glinks = " ".join(f'<a href="{guide_for[k]["url"]}">{esc(guide_for[k]["title"])}</a>' for k in keys if guide_for.get(k))
            more = f'<p class="hint">Full guide: {glinks}</p>' if glinks else ""
            extra += f'<section class="facts">{pageinfo.palette_html(info)}<div>{pageinfo.howto_html(w)}{more}</div></section>'
        sr = series_of.get(w["slug"])
        series_html = ""
        if sr:
            members = [by_slug[sl] for sl in sr.get("slugs", []) if sl in by_slug]
            if sr.get("desktop") in by_slug:
                members.append(by_slug[sr["desktop"]])
            others = [x for x in members if x is not w]
            if others:
                n = len(sr.get("slugs", []))
                series_html = (f'<h2 class="section-title">Part of the {esc(sr["title"])} series</h2>'
                               f'<p class="count">{esc(sr.get("intro", ""))} {n} phone wallpapers'
                               f'{" and a matching desktop version" if sr.get("desktop") in by_slug else ""}.</p>'
                               f'{grid(others)}')
        in_colls = [co for co in colls_of.get(w["slug"], []) if co["slug"] in live]
        if in_colls:
            series_html = (f'<nav class="chips" aria-label="Collections"><span>In collections:</span>'
                           + "".join(f'<a href="/collections/{co["slug"]}/">{esc(co["title"])}</a>' for co in in_colls)
                           + '</nav>') + series_html
        similar_html = ""
        if info:
            same_or = [x for x in walls if x is not w and bool(x.get("wide")) == bool(w.get("wide"))
                       and infos.get(x["slug"]) and (not sr or x["slug"] not in sr.get("slugs", []))]
            sim = sorted(same_or, key=lambda x: pageinfo.color_distance(info, infos[x["slug"]]))[:6]
            if sim:
                similar_html = f'<h2 class="section-title">Similar colors</h2>{grid(sim)}'
            related = [x for x in related if x not in sim][:6]
        live_btn = live_hint = ""
        lv = live_by_source.get(w["slug"])
        if lv:
            live_btn = f'<a class="btn btn-live" href="{lv["file"]}" download="wallspotter-{lv["slug"]}-live.mp4">Download live version</a>'
            live_hint = f'<p class="hint">This wallpaper also moves: <a href="{lv["url"]}">watch the live version</a>.</p>'
        jsonld = ""
        if is_orig and w.get("w"):
            ld = {"@context": "https://schema.org", "@type": "ImageObject", "name": w["title"],
                  "description": w.get("description", ""), "contentUrl": CFG["base_url"].rstrip("/") + w["full"],
                  "thumbnailUrl": CFG["base_url"].rstrip("/") + w["thumb"], "width": w["w"], "height": w["h"],
                  "encodingFormat": "image/jpeg", "uploadDate": w["date"],
                  "creator": {"@type": "Organization", "name": CFG["site_name"]},
                  "copyrightNotice": f"© {CFG['site_name']}", "creditText": CFG["site_name"],
                  "acquireLicensePage": CFG["base_url"].rstrip("/") + "/terms-conditions/"}
            jsonld = '<script type="application/ld+json">' + json.dumps(ld).replace("</", "<\\/") + "</script>"
        body = f"""<article class="single {'is-wide' if w.get('wide') else ''}">
  <div class="single-img"><img src="{esc(w['large'])}" alt="{esc(w['title'])}"{dims_attr(w, 736)} decoding="async"></div>
  <div class="single-info">
    <p class="crumb"><a href="/{crumb['slug']}/">{crumb['name']}</a></p>
    <h1>{esc(w['title'])}</h1>
    <time datetime="{w['date']}">{date.fromisoformat(w['date']).strftime('%d %B %Y')}</time>
    {desc_html}
    {specs}
    <div class="actions">
      {button}
      {live_btn}
      {like_btn}
      {preview_btn}
      {pin}
    </div>
    <p class="hint">{hint}</p>
    {live_hint}
    {coffee_box()}
    <nav class="pager">{pager}</nav>
  </div>
</article>
{preview_dialog}
{extra}
{series_html}
{similar_html}
<h2 class="section-title">More wallpapers</h2>
{grid(related)}
<script>(function(){{var a=document.getElementById('dl');if(!a||a.href===a.dataset.fallback)return;var i=new Image();i.onerror=function(){{a.href=a.dataset.fallback}};i.src=a.href;}})();</script>"""
        meta_desc = w.get("description") or f"{w['title']} — free download from {CFG['site_name']}."
        write(w["url"], page(w["title"], meta_desc, w["url"], body,
                             w["category"], image=w["large"], shared=not is_orig, extra_head=jsonld))
        if is_orig:
            sitemap_urls.append(w["url"])  # shared (Pinterest) pages are kept out of search engines
        redirect(f"{w['url']}amp/", w["url"])

    # Live wallpapers: their own section with one page each
    if lives:
        body = ('<h1 class="section-title">Live Wallpapers</h1><p class="count">Original WallSpotter wallpapers in motion. Each one is a silent, '
                'seamless loop made from our own design, free to download for personal use.</p>'
                f'<div class="live-grid">{"".join(live_card(lv) for lv in lives)}</div><article class="prose live-prose">{LIVE_HOWTO}</article>')
        write("/live-wallpapers/", page("Live Wallpapers", "Free live phone wallpapers by WallSpotter: calm, seamless video loops for Samsung Galaxy, Android and iPhone.",
                                        "/live-wallpapers/", body, "live", image=lives[0]["source"]["large"]))
        sitemap_urls.append("/live-wallpapers/")
        for lv in lives:
            src = lv["source"]
            others = [x for x in lives if x is not lv][:4]
            at = lives.index(lv)  # newest first
            pager = "".join(pager_card({"thumb": x["source"]["thumb"], "title": x["title"], "url": x["url"]}, kind)
                            for x, kind in ((lives[at - 1] if at else None, "new"), (lives[at + 1] if at + 1 < len(lives) else None, "old")) if x)
            root = CFG["base_url"].rstrip("/")
            ld = {"@context": "https://schema.org", "@type": "VideoObject", "name": f'{lv["title"]} live wallpaper', "description": lv["description"],
                  "thumbnailUrl": root + src["thumb2x"], "contentUrl": root + lv["file"], "uploadDate": lv["date"], "duration": f'PT{lv["seconds"]}S'}
            body = f"""<article class="single">
  <div class="single-img"><div class="live"><video data-live src="{lv["preview"]}" poster="{esc(src["large"])}" muted loop playsinline preload="metadata" width="540" height="1200" aria-label="{esc(lv["title"])}, live wallpaper"></video>
  <span class="live-tag">Live</span><button class="live-toggle" type="button" data-live-toggle aria-label="Play or pause">&#10074;&#10074;</button></div></div>
  <div class="single-info">
    <p class="crumb"><a href="/live-wallpapers/">Live Wallpapers</a></p>
    <h1>{esc(lv["title"])}</h1>
    <time datetime="{lv["date"]}">{date.fromisoformat(lv["date"]).strftime("%d %B %Y")}</time>
    <p class="desc">{esc(lv["description"])}</p>
    <h2 class="live-h">Details</h2>
    <dl class="live-dl"><dt>What moves</dt><dd>{esc(lv["motion"])}</dd><dt>Length</dt><dd>{lv["seconds"]} seconds, seamless loop</dd>
    <dt>Resolution</dt><dd>1080 &times; 2400 px, 30 fps</dd><dt>File</dt><dd>MP4, {lv["mb"]:.0f} MB, no sound</dd></dl>
    <div class="actions"><a class="btn" href="{lv["file"]}" download="wallspotter-{lv["slug"]}-live.mp4">Download live version</a>
    <a class="btn ghost" href="{src["url"]}">Still version</a></div>
    <p class="hint">Free for personal use as a phone wallpaper. &copy; WallSpotter.</p>
    {coffee_box()}
    <nav class="pager">{pager}</nav>
  </div>
</article>
<article class="prose live-prose">{LIVE_HOWTO}</article>
{'<h2 class="section-title">More live wallpapers</h2><div class="live-grid">' + "".join(live_card(x) for x in others) + "</div>" if others else ""}"""
            write(lv["url"], page(f'{lv["title"]} Live Wallpaper', lv["description"], lv["url"], body, "live", image=src["large"],
                                  extra_head='<script type="application/ld+json">' + json.dumps(ld).replace("</", "<\\/") + "</script>"))
            sitemap_urls.append(lv["url"])

    # Static pages (pages/*.html, first line is "<!-- Title | description -->")
    for f in sorted((ROOT / "pages").glob("*.html")):
        if f.name.startswith("_"):
            continue
        raw = f.read_text(encoding="utf-8")
        m = re.match(r"<!--\s*(.+?)\s*\|\s*(.+?)\s*-->\s*", raw)
        title, desc = (m[1], m[2]) if m else (f.stem.replace("-", " ").title(), CFG["description"])
        content = raw[m.end():] if m else raw
        path = "/363-2/contact-us/" if f.stem == "contact-us" else f"/{f.stem}/"
        content = content.replace("{{WEB3FORMS_KEY}}", esc(CFG.get("web3forms_key", "")))
        write(path, page(title, desc, path, f'<article class="prose"><h1>{esc(title)}</h1>{content}</article>',
                         "about" if f.stem == "about-us" else ""))
        sitemap_urls.append(path)

    # HTML sitemap
    links = "".join(f'<li><a href="{w["url"]}">{esc(w["title"])}</a> <span>{w["date"]}</span></li>' for w in walls)
    body = f"""<article class="prose"><h1>Sitemap</h1>
<h2>Pages</h2><ul><li><a href="/">Home</a></li><li><a href="/mobile-wallpaper/">Mobile Wallpapers</a></li>
<li><a href="/desktop-wallpaper/">Desktop Wallpapers</a></li><li><a href="/live-wallpapers/">Live Wallpapers</a></li><li><a href="/collections/">Collections</a></li><li><a href="/guides/">Guides</a></li><li><a href="/about-us/">About Us</a></li>
<li><a href="/about-wallpapers/">About Wallpapers</a></li><li><a href="/363-2/contact-us/">Contact Us</a></li>
<li><a href="/privacy-policy/">Privacy Policy</a></li><li><a href="/terms-conditions/">Terms &amp; Conditions</a></li></ul>
<h2>Wallpapers</h2><ul class="sitemap-list">{links}</ul></article>"""
    write("/sitemap/", page("Sitemap", f"All pages and wallpapers on {CFG['site_name']}.", "/sitemap/", body))
    sitemap_urls.append("/sitemap/")

    # Old WordPress addresses
    for old, new in CFG.get("redirects", {}).items():
        redirect(old, new)
    # pages of wallpapers that were removed from the site (Pinterest-shared, not ours) go to their category
    removed = ROOT / "data" / "removed-redirects.json"
    if removed.exists():
        for old, new in json.loads(removed.read_text(encoding="utf-8")).items():
            if not (OUT / old.lstrip("/") / "index.html").exists():
                redirect(old, new)
                redirect(f"{old}amp/", new)
    pages_count = 10
    for n in range(2, pages_count + 1):
        redirect(f"/page/{n}/", "/")

    # 404
    write("/404.html", page("Page not found", "Page not found.", "/404.html",
                            f'<section class="hero"><h1>Page not found</h1><p>This page has moved or no longer exists.</p></section>{grid(walls[:12])}'))

    # sitemap.xml, robots.txt, CNAME
    today = date.today().isoformat()
    lastmod = {w["url"]: w["date"] for w in walls}
    xml = "".join(f"<url><loc>{BASE}{u}</loc><lastmod>{lastmod.get(u, today)}</lastmod></url>" for u in sitemap_urls)
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{xml}</urlset>',
        encoding="utf-8")
    robots = "User-agent: *\nDisallow: /\n" if PREFIX else f"User-agent: *\nAllow: /\nSitemap: {BASE}/sitemap.xml\n"
    (OUT / "robots.txt").write_text(robots, encoding="utf-8")
    if CFG.get("custom_domain") and not PREFIX:
        (OUT / "CNAME").write_text(CFG["custom_domain"] + "\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built {len(walls)} wallpapers, {len(sitemap_urls)} indexed pages -> {OUT}")


if __name__ == "__main__":
    build()
