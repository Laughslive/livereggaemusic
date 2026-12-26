#!/usr/bin/env python3
"""Make the weekly Instagram "This weekend" carousel for Live Reggae Music.

  python3 tools/social/weekend_carousel.py [YYYY-MM-DD]

Picks up to 12 shows for the coming Friday–Sunday (the weekend on or after the given
date, default today) from index.html, then writes 1080x1350 PNG slides and a caption to
social/out/<friday>/ (not committed). Reads index.html with node, like build_pages.py does.
"""
import collections
import datetime, json, os, re, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from build_pages import strip_blocks  # noqa: E402

W, H = 1080, 1350
FONT_DIRS = ["/usr/share/fonts/opentype/inter/", "/usr/share/fonts/truetype/inter/"]
BG, INK, GOLD, GREEN, RED, MUTED, LINE, DARK = (12, 20, 16), (244, 241, 225), (255, 194, 51), (47, 203, 115), (229, 72, 59), (168, 181, 162), (38, 53, 42), (20, 16, 6)
TYPE_WORD = {"Reggae": "reggae", "Dancehall": "dancehall", "Soca & calypso": "soca", "Afrobeats & African": "afrobeats"}


def font(weight, size):
    for d in FONT_DIRS:
        for ext in (".otf", ".ttf"):
            p = os.path.join(d, f"Inter-{weight}{ext}")
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if weight in ("Black", "Bold", "ExtraBold") else "DejaVuSans.ttf", size)


def all_shows():
    src = strip_blocks(open(os.path.join(ROOT, "index.html"), encoding="utf-8").read())
    js = src[src.rindex("<script>") + 8: src.rindex("</script>")]
    js = js[: js.index("function render")] + r"""
console.log(JSON.stringify({names: CITY_NAME, center: CENTER, shows: SHOWS.filter(s=>s.d>=todayStr).map(s=>({
  d:s.d, t:String(s.t).split("|")[0], title:s.title, who:s.who||"", vk:s.vk, venue:s.v.n, b:s.v.b, lng:s.v.lng,
  city:s.city, type:s.type, flags:s.flags||[], key:s.key}))}));
"""
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
    try:
        return json.loads(subprocess.check_output(["node", f.name], text=True))
    finally:
        os.unlink(f.name)


def fold(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def pick(data, fri):
    sun = fri + datetime.timedelta(days=2)
    watch = [fold(a["name"]) for a in json.load(open(os.path.join(ROOT, "data", "watch_artists.json")))["artists"]]
    cands = []
    for s in data["shows"]:
        if not (fri.isoformat() <= s["d"] <= sun.isoformat()) or re.search(r"tribute", s["title"] + s["who"], re.I):
            continue
        k = " " + fold(s["title"] + " " + s["who"]) + " "
        score = (3 if any(" " + w + " " in k for w in watch if len(w) > 3) else 0) + (2 if not s["vk"].startswith("tm_") else 0) + (1 if "fest" in s["flags"] else 0)
        cands.append((score, s))
    cands.sort(key=lambda x: (-x[0], x[1]["d"], x[1]["t"]))
    out, per_city, seen = [], {}, set()
    for _, s in cands:
        sig = " ".join(fold(s["title"]).split()[:2])
        if sig in seen or per_city.get(s["city"], 0) >= 2:
            continue
        seen.add(sig); per_city[s["city"]] = per_city.get(s["city"], 0) + 1; out.append(s)
        if len(out) == 12:
            break
    return sorted(out, key=lambda s: (s["d"], s["t"]))


def fit(d, text, weight, size, maxw, minsize=26):
    while size > minsize and d.textlength(text, font=font(weight, size)) > maxw:
        size -= 2
    f = font(weight, size)
    if d.textlength(text, font=f) > maxw:
        while text and d.textlength(text + "…", font=f) > maxw:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, f


def stripe(d, x, y, w, h, cols=(RED, GOLD, GREEN)):
    seg = w / 3
    for i, c in enumerate(cols):
        d.rectangle((x + i * seg, y, x + (i + 1) * seg, y + h), fill=c)


def place(s, names):
    """Town for the venue line: the venue's own town, or the area name when the feed only gives a state."""
    town = re.sub(r",\s*[A-Z]{2}$", "", s["b"] or "").strip()
    if len(town) <= 2 or town == s["b"] and re.fullmatch(r"[A-Z]{2}", town or ""):
        town = names.get(s["city"], town)
    return town


def nice(title):
    """Feed titles sometimes arrive in capitals: 'TYLA - THE A*POP WORLD TOUR' -> 'Tyla - The A*Pop World Tour'."""
    if sum(c.isupper() for c in title) > 0.7 * max(1, sum(c.isalpha() for c in title)):
        title = " ".join(w if len(w) <= 3 and w.isupper() and w not in ("THE", "AND") else w.capitalize() for w in title.split())
    return title


def cover(datestr, n, frm, to, total):
    im = Image.new("RGB", (W, H), GOLD); d = ImageDraw.Draw(im)
    d.text((88, 96), "Live Reggae Music", font=font("Black", 40), fill=DARK)
    d.text((W - 88, 96), f"1 / {total}", font=font("Bold", 32), fill=DARK, anchor="ra")
    d.text((88, 470), datestr, font=font("Bold", 44), fill=DARK)
    d.text((80, 540), "This", font=font("Black", 190), fill=DARK)
    d.text((80, 707), "weekend", font=font("Black", 190), fill=DARK)
    words = f"{n} reggae, dancehall & afrobeats shows across the U.S.{', from ' + frm + ' to ' + to if frm != to else ''}."
    y, line = 950, ""
    f = font("Medium", 42)
    for w_ in words.split():
        if d.textlength((line + " " + w_).strip(), font=f) > 860:
            d.text((88, y), line, font=f, fill=DARK); y += 56; line = w_
        else:
            line = (line + " " + w_).strip()
    d.text((88, y), line, font=f, fill=DARK)
    d.line((88, 1180, W - 88, 1180), fill=DARK, width=3)
    stripe(d, 88, 1222, 210, 16, (RED, BG, GREEN))
    d.text((W - 88, 1210), "Swipe →", font=font("Black", 36), fill=DARK, anchor="ra")
    return im


def listing(shows, names, idx, total, last):
    im = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(im)
    d.text((80, 72), "This weekend", font=font("Black", 64), fill=INK)
    d.text((W - 80, 92), f"{idx} / {total}", font=font("Bold", 30), fill=(143, 160, 138), anchor="ra")
    y = 180
    for s in shows:
        d.line((80, y, W - 80, y), fill=LINE, width=2)
        day = datetime.date.fromisoformat(s["d"])
        d.text((80, y + 20), day.strftime("%a").upper(), font=font("Black", 30), fill=GOLD)
        d.text((80, y + 56), day.strftime("%b").upper() + f" {day.day}", font=font("Black", 30), fill=GOLD)
        t, f = fit(d, nice(s["title"]), "ExtraBold", 38, W - 80 - 252, 32)
        d.text((252, y + 18), t, font=f, fill=INK)
        v, f2 = fit(d, f"{s['venue']} · {place(s, names)}", "Medium", 29, W - 80 - 252, 22)
        d.text((252, y + 68), v, font=f2, fill=MUTED)
        y += 130
    d.line((80, y, W - 80, y), fill=LINE, width=2)
    if last:
        d.rounded_rectangle((80, H - 72 - 150, W - 80, H - 72), radius=22, fill=GOLD)
        d.text((116, H - 72 - 124), "Find shows in your city", font=font("Black", 40), fill=DARK)
        d.text((116, H - 72 - 66), "livereggaemusic.com · link in bio", font=font("Bold", 30), fill=DARK)
    else:
        d.text((80, H - 110), "Tickets & more shows: link in bio", font=font("Bold", 30), fill=GREEN)
        d.text((W - 80, H - 110), "Swipe →", font=font("Bold", 30), fill=INK, anchor="ra")
    return im


CITY_TAGS = {"New York City": "#nyc", "Los Angeles": "#losangeles", "San Francisco Bay Area": "#bayarea",
             "Washington, D.C.": "#dc", "Dallas–Fort Worth": "#dallas", "Minneapolis–St. Paul": "#minneapolis",
             "Raleigh–Durham": "#raleigh", "Norfolk–Virginia Beach": "#norfolk"}


def weekend_hashtags(shows, names, kinds):
    """Five hashtags that fit this weekend's shows: #reggae, the styles on the list, the busiest city, then fillers."""
    out = ["#reggae"]
    for k, _ in collections.Counter(k for k in kinds if k != "reggae").most_common(2):
        out.append("#" + k)
    cities = collections.Counter(names.get(s["city"], s["city"]) for s in shows)
    if cities:
        c, n = cities.most_common(1)[0]
        if n >= 2:
            out.append(CITY_TAGS.get(c, "#" + re.sub(r"[^a-z0-9]", "", c.lower())))
    for t in ["#livemusic", "#weekendplans", "#reggaemusic", "#caribbeanvibes"]:
        if len(out) >= 5:
            break
        if t not in out:
            out.append(t)
    return out[:5]


def main():
    today = datetime.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else datetime.date.today()
    fri = today + datetime.timedelta(days=(4 - today.weekday()) % 7)
    data = all_shows()
    shows = pick(data, fri)
    if len(shows) < 3:
        sys.exit(f"Only {len(shows)} shows for the weekend of {fri}; not making a carousel.")
    sun = fri + datetime.timedelta(days=2)
    datestr = (f"{fri:%b} {fri.day} – {sun.day}" if fri.month == sun.month else f"{fri:%b} {fri.day} – {sun:%b} {sun.day}").upper()
    names = data["names"]
    by_lng = sorted(shows, key=lambda s: s["lng"])
    frm, to = place(by_lng[-1], names), place(by_lng[0], names)
    chunks = [shows[i:i + 6] for i in range(0, len(shows), 6)]
    total = 1 + len(chunks)
    out = os.path.join(ROOT, "social", "out", fri.isoformat())
    os.makedirs(out, exist_ok=True)
    files = [os.path.join(out, "slide1.png")]
    cover(datestr, len(shows), frm, to, total).save(files[0])
    for i, ch in enumerate(chunks):
        p = os.path.join(out, f"slide{i + 2}.png")
        listing(ch, names, i + 2, total, i == len(chunks) - 1).save(p)
        files.append(p)
    kinds = [TYPE_WORD.get(s["type"], "reggae") for s in shows]
    tags = weekend_hashtags(shows, names, kinds)
    caption = (f"This weekend ({datestr.title().replace('–', '–')}): {len(shows)} reggae, dancehall & afrobeats shows"
               f"{' from ' + frm + ' to ' + to if frm != to else ''} 🔥 Swipe for the lineup, and find more shows in your city at the link in bio. "
               f"Tag who you're going with 👇\n\n" + " ".join(tags))
    open(os.path.join(out, "caption.txt"), "w").write(caption + "\n")
    print(json.dumps({"weekend": fri.isoformat(), "files": files, "caption": caption,
                      "shows": [f"{s['d']} {nice(s['title'])} @ {s['venue']}, {place(s, names)}" for s in shows]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
