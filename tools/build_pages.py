#!/usr/bin/env python3
"""Build Live Reggae Music's city pages, sitemap and robots.txt from index.html.

Run from the repository root after index.html has been updated:
    python3 tools/build_pages.py

It is safe to run repeatedly: blocks it inserts are wrapped in
<!--ll:NAME--> ... <!--/ll:NAME--> markers and replaced on each run.
Optional snippets (analytics, Google Search Console tag) go in
tools/head_extra.html; its contents are added to every page's <head>.
"""
import unicodedata, urllib.parse, shutil, datetime, html, json, os, re, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Name, domain and contact addresses live in data/site.json.
_SITE = json.load(open(os.path.join(ROOT, "data", "site.json"), encoding="utf-8"))
NAME = _SITE["name"]
SITE = "https://" + _SITE["domain"]
EMAIL_SHOWS, EMAIL_INFO = _SITE.get("email_shows", ""), _SITE.get("email_info", "")

# The city list lives in data/cities.json (shared with the Ticketmaster scripts).
_CFG = json.load(open(os.path.join(ROOT, "data", "cities.json"), encoding="utf-8"))
CITIES = [(c["code"], c["slug"], c["name"], c["short"], c["nearby"]) for c in _CFG["cities"]]
REGIONS = [(r, sorted([c["code"] for c in _CFG["cities"] if c["region"] == r],
                      key=lambda k: next(x["name"] for x in _CFG["cities"] if x["code"] == k)))
           for r in _CFG["regions"]]
BY = {c[0]: c for c in CITIES}
ARTISTS = json.load(open(os.path.join(ROOT, "data", "watch_artists.json"), encoding="utf-8"))["artists"]
# Pages with too few listings are kept out of Google's index (and the sitemap) until they fill up,
# so search engines and ad reviewers only see pages with real content. They stay linked for visitors.
MIN_CITY_SHOWS = 3     # city pages with fewer upcoming shows get noindex
MIN_ARTIST_SHOWS = 2   # artist pages with fewer upcoming shows get noindex
NOINDEX = '<meta name="robots" content="noindex,follow">'
TYPE_WORD = {"RG": "reggae", "DH": "dancehall", "SC": "soca", "AF": "afrobeats"}

def slugify(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
# Short "Reggae in <city>" paragraph shown near the bottom of each city page (key = city code).
_IP = os.path.join(ROOT, "data", "city_intros.json")
_BP = os.path.join(ROOT, "data", "artist_bios.json")  # hand-written artist bios, matched by slug
INTROS = json.load(open(_IP, encoding="utf-8")) if os.path.exists(_IP) else {}

def block(name, content):
    return f"<!--ll:{name}-->{content}<!--/ll:{name}-->"

def put_block(page, name, content, before):
    """Replace an existing marked block, or insert it before the `before` string."""
    pat = re.compile(r"<!--ll:%s-->.*?<!--/ll:%s-->" % (name, name), re.S)
    new = block(name, content)
    if pat.search(page):
        return pat.sub(lambda m: new, page, count=1)
    i = page.index(before)
    return page[:i] + new + "\n" + page[i:]

def strip_blocks(page):
    return re.sub(r"<!--ll:(\w+)-->.*?<!--/ll:\1-->\n?", "", page, flags=re.S)

def city_shows():
    """Run the page's own data code in node and return upcoming shows per city."""
    src = strip_blocks(open(os.path.join(ROOT, "index.html"), encoding="utf-8").read())
    start = src.rindex("<script>") + len("<script>")
    js = src[start: src.rindex("</script>")]
    js = js[: js.index("function render")]
    js += r"""
const out={};
for(const c in CENTER){
  out[c]=SHOWS.filter(s=>miles(CENTER[c],[s.v.lat,s.v.lng])<=RADIUS&&s.d>=todayStr)
    .sort((a,b)=>(a.d+a.t).localeCompare(b.d+b.t)).slice(0,40)
    .map(s=>({d:s.d,t:s.t,title:s.title,who:s.who,venue:s.v.n,area:s.v.area,b:s.v.b}));
  // Venues with the most upcoming shows, for the "Reggae venues" section.
  const vs={};
  SHOWS.filter(s=>miles(CENTER[c],[s.v.lat,s.v.lng])<=RADIUS&&s.d>=todayStr).forEach(s=>{
    // Same building listed twice (hand venue + Ticketmaster venue): merge by location, keep the name that has a website.
    const k=Math.round(s.v.lat*250)+","+Math.round(s.v.lng*250),site=(typeof SITES!=="undefined"&&SITES[s.vk])||s.v.site||"";
    const v=(vs[k]??={n:s.v.n,area:s.v.area,b:s.v.b,count:0,site});v.count++;
    if(site&&!v.site){v.n=s.v.n;v.area=s.v.area;v.site=site}
  });
  out["_venues_"+c]=Object.values(vs).sort((a,b)=>b.count-a.count||a.n.localeCompare(b.n)).slice(0,15);
}
// Upcoming shows for each watch-list artist (artist pages).
const ART=__ARTISTS__;out._artists_={};
// Also give a page to any other act that headlines 3+ upcoming shows (Pepper, Ballyhoo!, Matisyahu...).
{const have=new Set(ART.map(a=>fold(a.name))),cnt={};
 SHOWS.filter(s=>s.d>=todayStr&&s.who&&!/tribute/i.test(s.title+" "+s.who)).forEach(s=>{
   const first=String(s.who).split(/\s*,\s*/)[0].trim(),f=fold(first);
   if(!f||!(" "+fold(s.title)+" ").includes(" "+f+" ")||/^dj\b|\bdjs?\b|\bsound\b|host|fest\b/.test(f)||have.has(f))return;(cnt[f]??={name:first,n:0}).n++});
 Object.values(cnt).filter(x=>x.n>=3).forEach(x=>ART.push({name:x.name,type:"",auto:true}));}
out._auto_=ART.filter(a=>a.auto).map(a=>a.name);
// Every show on the dates that stories ask for ({{DAY:YYYY-MM-DD}}).
out._days_={};for(const day of __DAYS__)out._days_[day]=SHOWS.filter(s=>s.d===day&&s.d>=todayStr).sort((x,y)=>(x.city+x.t).localeCompare(y.city+y.t))
  .map(s=>{const L=ticketLink(s);return {d:s.d,t:s.t,title:s.title,venue:s.v.n,area:s.v.area,b:s.v.b,city:s.city,href:L.href,label:L.label}});
// Upcoming festival rows (flag "fest"), for the festival guide.
out._fests_=SHOWS.filter(s=>s.d>=todayStr&&(s.flags||[]).includes("fest")).sort((x,y)=>(x.d+x.t).localeCompare(y.d+y.t))
  .map(s=>{const L=ticketLink(s);return {d:s.d,t:s.t,title:s.title,venue:s.v.n,area:s.v.area,b:s.v.b,city:s.city,href:L.href,label:L.label}});
for(const a of ART){
  const f=fold(a.name),strict=a.performer_only||(!a.name.trim().includes(" ")&&a.name.trim().length<=6);
  const hit=s=>(" "+fold(s.title)+" ").startsWith(" "+f+" ")||(strict?String(s.who||"").split(/\s*(?:,|&|\+|\bwith\b|\bw\/|\bx\b|\band\b)\s*/i).some(p=>fold(p)===f||fold(p)===f+" the band")
                     :(" "+s.key+" ").includes(" "+f+" "));
  out._artists_[a.name]=SHOWS.filter(s=>s.d>=todayStr&&!/tribute/i.test(s.title+" "+s.who)&&hit(s)).sort((x,y)=>(x.d+x.t).localeCompare(y.d+y.t))
    .map(s=>{const L=ticketLink(s);return {d:s.d,t:s.t,title:s.title,who:s.who,venue:s.v.n,area:s.v.area,b:s.v.b,city:s.city,href:L.href,label:L.label,type:s.type,flags:s.flags}});
}
console.log(JSON.stringify(out));
"""
    js = js.replace("__ARTISTS__", json.dumps(ARTISTS))
    js = js.replace("__DAYS__", json.dumps(sorted({d for st in STORIES for d in re.findall(r"\{\{DAY:(\d{4}-\d\d-\d\d)\}\}",
                    open(os.path.join(ROOT, "tools", "pages", "stories", st[0] + ".html"), encoding="utf-8").read())})))
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(js)
        path = f.name
    try:
        return json.loads(subprocess.check_output(["node", path], text=True))
    finally:
        os.unlink(path)

def fmt_when(d, t):
    dt = datetime.datetime.strptime(d + " " + t, "%Y-%m-%d %H:%M")
    return dt.strftime("%a, %b ") + str(dt.day) + " · " + dt.strftime("%I:%M %p").lstrip("0")

def intro_html(code):
    """The "Reggae in <city>" paragraph, plus all intros so the page can swap it when the city changes."""
    intro = INTROS.get(code)
    if not intro:
        print(f"  note: no intro for {code} in data/city_intros.json")
    name = BY[code][2]
    return (f'<section class="cityintro" id="cityintro" style="max-width:70ch;margin:28px 0 0;color:var(--muted)"{"" if intro else " hidden"}>'
            f'<h2 style="font-size:1.05rem;color:var(--ink);margin:0 0 6px">Reggae in {html.escape(name)}</h2>'
            f'<p style="margin:0">{html.escape(intro or "")}</p></section>'
            f'<script>window.LL_INTROS={json.dumps(INTROS, ensure_ascii=False).replace("</", "<\\/")}</script>\n')

def static_list(code, shows):
    name = BY[code][2]
    items = "".join(
        f"<li><b>{html.escape(s['title'])}</b> — {fmt_when(s['d'], s['t'])} — "
        f"{html.escape(s['venue'])}, {html.escape(s['area'])}</li>" for s in shows)
    return (f'<section class="seo-list"><h2>Upcoming reggae, dancehall, soca &amp; afrobeats shows in {html.escape(name)}</h2>'
            f"<ul>{items}</ul></section>")

def venues_html(code, venues):
    """'Reggae venues in <city>': the venues with the most upcoming shows (helps 'reggae clubs <city>' searches)."""
    if not venues:
        return ""
    name = BY[code][2]
    def item(v):
        label = html.escape(v["n"])
        if v.get("site"):
            label = f'<a href="{html.escape(v["site"])}" rel="noopener">{label}</a>'
        return f"<li>{label} <span>· {html.escape(v['area'] or v['b'])} · {v['count']} upcoming show{'s' if v['count'] != 1 else ''}</span></li>"
    return ('<section class="cityclubs" style="max-width:70ch;margin:28px 0 0;color:var(--muted)">'
            '<style>.cityclubs ul{margin:6px 0 0;padding-left:18px;columns:2 260px;column-gap:28px}.cityclubs li{margin:3px 0;break-inside:avoid}'
            '.cityclubs a{color:var(--ink);font-weight:600}.cityclubs span{font-size:14px}</style>'
            f'<h2 style="font-size:1.05rem;color:var(--ink);margin:0">Reggae, dancehall &amp; afrobeats venues in {html.escape(name)}</h2>'
            f'<ul>{"".join(item(v) for v in venues)}</ul></section>')

def nav_html(current=None):
    groups = []
    for region, codes in REGIONS:
        links = " · ".join(
            (f"<b>{html.escape(BY[c][2])}</b>" if c == current else
             f'<a href="/{BY[c][1]}/">{html.escape(BY[c][2])}</a>') for c in codes)
        groups.append(f"<p><span>{region}:</span> {links}</p>")
    home = "" if current is None else ' · <a href="/">All cities</a>'
    sub = ""
    if EMAIL_SHOWS:
        sub = ' · <a href="/submit/"><b style="color:var(--accent)">List your event</b></a>'
    groups.append(f'<p class="sitelinks"><a href="/stories/">Stories</a> · <a href="/guides/">Guides</a> · <a href="/guides/reggae-festivals-2027/">2027 festivals</a> · <a href="/artists/">Artist tour dates</a> · <a href="/about/">About &amp; contact</a>{sub}'
                  ' · <a href="/privacy/">Privacy</a></p>')
    return ('<nav class="citylinks" aria-label="Shows by city"><style>'
            ".citylinks{margin-top:36px;font-size:14px;color:var(--muted)}"
            ".citylinks h2{font-size:15px;margin:0 0 6px;color:var(--ink)}"
            ".citylinks p{margin:4px 0}.citylinks span{font-weight:600}"
            ".citylinks a{color:var(--accent)}.citylinks b{color:var(--ink)}"
            ".citylinks .sitelinks{margin-top:12px;padding-top:10px;border-top:1px solid var(--line)}"
            f"</style><h2>Reggae shows by city{home}</h2>{''.join(groups)}</nav>")

def head_html(title, desc, url):
    extra = ""
    p = os.path.join(ROOT, "tools", "head_extra.html")
    if os.path.exists(p):
        extra = open(p, encoding="utf-8").read().strip()
    e = html.escape
    return (f'<link rel="canonical" href="{url}">'
            f'<meta property="og:type" content="website"><meta property="og:site_name" content="{e(NAME)}">'
            f'<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">'
            f'<meta property="og:url" content="{url}"><meta name="twitter:card" content="summary_large_image">'
            f'<meta property="og:image" content="{SITE}/icons/og-image.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
            f'<meta property="og:image:alt" content="{e(NAME)}: reggae, dancehall, soca and afrobeats shows">'
            '<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="#0C1410">'
            '<link rel="icon" href="/favicon.ico" sizes="48x48">'
            '<link rel="icon" type="image/png" sizes="96x96" href="/icons/favicon-96.png">'
            '<link rel="icon" type="image/png" sizes="32x32" href="/icons/favicon-32.png">'
            '<link rel="icon" type="image/png" sizes="192x192" href="/icons/icon-192.png">'
            '<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">'
            '<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">'
            f'<meta name="apple-mobile-web-app-title" content="{e(NAME)}">'
            '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">'
            '<script>window.LL_SITE=1;if("serviceWorker"in navigator)addEventListener("load",()=>navigator.serviceWorker.register("/sw.js").catch(()=>{}))</script>'
            '<script defer src="/install.js"></script>'
            f"{extra}")

STATIC_PAGES = [
    ("about", f"About {NAME}: Where Our Reggae Listings Come From",
     f"{NAME} lists reggae, dancehall, soca, calypso and afrobeats shows in 48 U.S. cities, from venues' and promoters' own pages, artists' tour pages and Ticketmaster."),
    ("submit", f"List Your Reggae, Dancehall, Soca or Afrobeats Event Free | {NAME}",
     f"Promoters, artists and venues: submit your reggae, dancehall, soca, calypso or afrobeats event to {NAME} for free. We list shows in 48 U.S. cities."),
    ("privacy", f"Privacy | {NAME}",
     f"{NAME} has no accounts and sets no cookies. What the site stores on your device and the cookie-free analytics it uses."),
]
# Stories: dated articles in tools/pages/stories/<slug>.html, published at /stories/<slug>/. Newest first.
# (slug, title, description, published date, feature-until date or None). A story shows in the "Latest stories" box on the
# home and city pages until its feature-until date; it stays on /stories/ for good.
# In a story body, {{DAY:2026-12-31}} becomes every show on that date, grouped by city, with ticket links.
STORIES = [
    ("pepper-20-years-of-no-shame-tour-2027", "Pepper's 20 Years of No Shame Tour: Every 2027 Date and What to Know",
     "Pepper celebrates 20 years of No Shame with a tour from Berkeley (Jan. 15) to Sacramento (March 20). The album's story, "
     "every stop by region, openers and ticket tips.", "2026-12-30", "2027-01-27"),
    ("reggae-shows-january-2027", "January 2027 Reggae Shows: Sister Nancy, Don Carlos, Clinton Fearon and More",
     "The January 2027 reggae shows worth knowing about: Sister Nancy, Don Carlos and Clinton Fearon on the West Coast, "
     "new winter tours, Haitian Independence Day and MLK weekend parties.", "2026-12-23", "2027-01-31"),
    ("biggest-reggae-tours-early-2027", "The Biggest Reggae Tours Coming to the U.S. in 2027",
     "Pepper's 20 Years of No Shame, The Movement, Ballyhoo!, L.A.B., Steel Pulse's spring run and Stick Figure's summer "
     "amphitheater tour: the 2027 reggae tours announced so far, with dates.", "2026-12-18", "2027-01-13"),
    ("new-years-eve-reggae-parties-2026", "New Year's Eve 2026: Reggae, Dancehall, Soca & Afrobeats Parties Across the U.S.",
     "Where to ring in 2027 with reggae, dancehall, soca and afrobeats: Popcaan in South Florida, Steel Pulse in Berkeley, "
     "all-black Reggae Fest parties in Brooklyn and D.C., and more New Year's Eve shows city by city.", "2026-12-12", "2026-12-31"),
]

def day_html(day, shows):
    rows = shows.get("_days_", {}).get(day, [])
    if not rows:
        return ('<p class="small">These shows have passed. <a href="/">See what\'s coming up in the show finder</a>.</p>')
    e = html.escape
    cname = lambda r: BY[r["city"]][2] if r.get("city") in BY else r["b"]
    rows = sorted(rows, key=lambda r: (cname(r), r["t"]))
    out, cur = [], None
    for r in rows:
        if r.get("city") != cur:
            if cur is not None:
                out.append("</ul>")
            cur = r.get("city")
            name = BY[cur][2] if cur in BY else r["b"]
            link = f' <a href="/{BY[cur][1]}/" style="font-size:14px;font-weight:400">all shows →</a>' if cur in BY else ""
            out.append(f'<h3 style="margin:22px 0 4px">{e(name)}{link}</h3><ul class="upcoming">')
        out.append(f'<li><div class="when">{fmt_when(r["d"], r["t"].split("|")[0])}</div><div><b>{e(r["title"])}</b></div>'
                   f'<div class="where">{e(r["venue"])}{" · " + e(r["area"]) if r["area"] else ""} · '
                   f'<a href="{e(r["href"])}" rel="noopener">{e(r["label"])} ↗</a></div></li>')
    out.append("</ul>")
    return "".join(out)

def nice_date(d):
    dt = datetime.date.fromisoformat(d)
    return dt.strftime("%B ") + str(dt.day) + dt.strftime(", %Y")

def story_body(st, shows):
    slug, title, desc, pub, until = st
    body = open(os.path.join(ROOT, "tools", "pages", "stories", slug + ".html"), encoding="utf-8").read()
    body = re.sub(r"\{\{DAY:(\d{4}-\d\d-\d\d)\}\}", lambda m: day_html(m.group(1), shows), body)
    body = re.sub(r"\{\{UPCOMING:([A-Z]{2,3})\}\}", lambda m: upcoming_html(m.group(1), shows), body)
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": title, "description": desc,
          "datePublished": pub, "author": {"@type": "Organization", "name": NAME}, "publisher": {"@type": "Organization", "name": NAME}}
    return (f'<p class="small" style="margin:18px 0 0"><a href="/stories/">Stories</a> · {nice_date(pub)}</p>' + fill_emails(body)
            + f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")}</script>')

def stories_index_body():
    e = html.escape
    li = "".join(f'<li><a href="/stories/{st[0]}/">{e(st[1])}</a><span>{nice_date(st[3])} · {e(st[2])}</span></li>' for st in STORIES)
    return ('<h1>Stories</h1><p class="lead">News, roundups and seasonal picks from the reggae, dancehall, soca and afrobeats '
            f'calendar, built from the shows {e(NAME)} lists.</p><ul class="guides">{li}</ul>'
            '<p class="small">Looking for festival dates or city guides? See <a href="/guides/">Guides</a>.</p>')

def latest_stories_html():
    today = datetime.date.today().isoformat()
    live = [st for st in STORIES if st[3] <= today and (not st[4] or st[4] >= today)][:3]
    if not live:
        return ""
    e = html.escape
    li = "".join(f'<li><a href="/stories/{st[0]}/">{e(st[1])}</a></li>' for st in live)
    return ('<section class="latest" style="max-width:70ch;margin:28px 0 0;padding:14px 16px;border:1px solid var(--line);'
            'border-radius:12px;background:var(--surface)"><style>.latest ul{margin:6px 0 0;padding-left:18px}.latest li{margin:4px 0}'
            '.latest a{color:var(--ink);font-weight:600}</style>'
            '<h2 style="font-size:1.05rem;color:var(--ink);margin:0">Latest stories <a href="/stories/" '
            f'style="font-size:14px;font-weight:400;color:var(--accent)">all stories →</a></h2><ul>{li}</ul></section>')

def toplinks_html():
    return ('<p class="toplinks" style="margin:0;font-size:14px;font-weight:600"><a href="/stories/" style="color:var(--accent)">Stories</a>'
            ' · <a href="/guides/" style="color:var(--accent)">Guides</a> · <a href="/guides/reggae-festivals-2027/" '
            'style="color:var(--accent)">2027 festivals</a> · <a href="/artists/" style="color:var(--accent)">Tour dates</a></p>')

# Guides: hand-written articles in tools/pages/guides/<slug>.html, published at /guides/<slug>/.
# (slug, title, description, city code or None). A guide tied to a city is linked from that city's page.
# In a guide body, {{UPCOMING:NYC}} becomes that city's next shows and {{FESTIVALS}} the festivals in the listings.
GUIDES = [
    ("reggae-festivals-2027", f"Reggae Festivals 2027: U.S. Dates, Lineups & Tickets | {NAME}",
     "Every major U.S. reggae, dancehall and Caribbean festival in 2027: confirmed dates for Reggae Rise Up, California Roots and "
     "Labor Day carnival, plus when Best of the Best, Reggae on the Rocks and others usually happen.", None),
    ("reggae-in-new-york-city", f"Where to Hear Reggae, Dancehall & Soca in New York City | {NAME}",
     "A guide to live reggae, dancehall, soca and afrobeats in New York City: the Brooklyn venues and parties, arena shows, "
     "New Jersey and Long Island stages, and the seasons that matter.", "NYC"),
    ("reggae-in-los-angeles", f"Where to Hear Reggae & Dancehall in Los Angeles and Orange County | {NAME}",
     "A guide to live reggae in Los Angeles and Orange County: Dub Club, weekly reggae Sundays, the Long Beach and O.C. "
     "reggae-rock circuit, soca and afrobeats parties.", "LA"),
    ("africatown-philadelphia", f"Africatown: A Guide to Philadelphia's African & Caribbean Neighborhood | {NAME}",
     "Where Philadelphia's Africatown is, how it got its name, what to eat on Woodland Avenue, the Africatown Diaspora and "
     "ACANA festivals, and how to follow the city's afrobeats and Caribbean music scene.", None),
    ("reggae-in-washington-dc", f"Where to Hear Reggae, Afrobeats & Soca in Washington, D.C. | {NAME}",
     "A guide to live reggae, dancehall, afrobeats, amapiano, soca and konpa in Washington, D.C., Maryland and Virginia: "
     "the venues, the parties and the dates to know.", "DC"),
]
GUIDE_CSS = """.upcoming{list-style:none;padding:0!important}.upcoming li{border-left:3px solid var(--accent);padding:2px 0 2px 12px;margin:10px 0!important}
.upcoming .when{color:var(--accent);font-weight:700;font-size:14px}.upcoming .where{color:var(--muted);font-size:14px}
.fest{border:1px solid var(--line);background:var(--surface);border-radius:12px;padding:14px 16px;margin:14px 0}
.fest h3{margin:0 0 4px;font-size:18px}.fest .meta{color:var(--accent);font-weight:700;font-size:15px;margin:0 0 6px}
.fest p{margin:6px 0}.guides{padding-left:18px!important}.guides li{margin:10px 0!important}.guides span{display:block;color:var(--muted);font-size:14px}"""

def upcoming_html(code, shows, n=10):
    rows = shows.get(code, [])[:n]
    if not rows:
        return '<p class="small">No shows listed right now. Check back soon.</p>'
    e = html.escape
    items = "".join(f'<li><div class="when">{fmt_when(r["d"], r["t"].split("|")[0])}</div><div><b>{e(r["title"])}</b></div>'
                    f'<div class="where">{e(r["venue"])}{" · " + e(r["area"]) if r["area"] else ""}</div></li>' for r in rows)
    return (f'<ul class="upcoming">{items}</ul><p><a href="/{BY[code][1]}/">See every upcoming show in {e(BY[code][2])} →</a></p>')

def fests_html(fests):
    if not fests:
        return '<p class="small">No festival dates in our listings right now.</p>'
    e = html.escape
    items = "".join(f'<li><div class="when">{fmt_when(r["d"], r["t"].split("|")[0])}</div><div><b>{e(r["title"])}</b></div>'
                    f'<div class="where">{e(r["venue"])} · {e(r["b"])} · <a href="{e(r["href"])}" rel="noopener">{e(r["label"])} ↗</a></div></li>'
                    for r in fests[:20])
    return f'<ul class="upcoming">{items}</ul>'

def guide_body(slug, shows):
    body = open(os.path.join(ROOT, "tools", "pages", "guides", slug + ".html"), encoding="utf-8").read()
    body = re.sub(r"\{\{UPCOMING:([A-Z]{2,3})\}\}", lambda m: upcoming_html(m.group(1), shows), body)
    body = body.replace("{{FESTIVALS}}", fests_html(shows.get("_fests_", [])))
    return fill_emails(body)

def guides_index_body():
    e = html.escape
    li = "".join(f'<li><a href="/guides/{g[0]}/">{e(g[1].split(" | ")[0])}</a><span>{e(g[2])}</span></li>' for g in GUIDES)
    return ('<h1>Reggae guides</h1><p class="lead">Festival calendars and city guides to live reggae, dancehall, soca and afrobeats '
            f'in the U.S., written by {e(NAME)}.</p><ul class="guides">{li}</ul>')

def guide_link_html(code):
    g = next((g for g in GUIDES if g[3] == code), None)
    if not g:
        return ""
    return (f'<p style="max-width:70ch;margin:14px 0 0"><a href="/guides/{g[0]}/" style="color:var(--accent);font-weight:600">'
            f'Read our guide: {html.escape(g[1].split(" | ")[0])} →</a></p>')

STATIC_CSS = """:root{--bg:#0C1410;--surface:#13201A;--ink:#F4F1E1;--muted:#A8B5A2;--line:#24392D;--accent:#FFC233;--bulb:#2FCB73;--red:#E5483B;--on-accent:#141006;
--display:"Rubik Mono One","Arial Black",Impact,sans-serif;--body:"Figtree",system-ui,-apple-system,"Segoe UI",sans-serif;color-scheme:dark}
*{box-sizing:border-box}html{background:var(--bg)}
body{margin:0;background:var(--bg) radial-gradient(60rem 28rem at 15% -10%,color-mix(in srgb,var(--accent) 16%,transparent),transparent 70%) no-repeat;
color:var(--ink);font:16px/1.6 var(--body);padding:0 max(16px,env(safe-area-inset-left,0px)) 48px}
.wrap{max-width:720px;margin:0 auto}header{padding:28px 0 8px;display:grid;gap:12px}
.bulbs{display:flex;width:132px;height:6px;border-radius:3px;overflow:hidden}.bulbs i{flex:1;background:var(--bulb)}
.bulbs i:nth-child(3n+1){background:var(--red)}.bulbs i:nth-child(3n+2){background:var(--accent)}
.logo{font-family:var(--display);font-size:clamp(22px,5.6vw,36px);line-height:1;margin:0;color:var(--ink);text-decoration:none;
}
.logo .onair{display:inline-block;margin-left:.08em;padding:.06em .2em .04em;border-radius:.14em;font-size:.82em;
background:var(--accent);color:var(--on-accent)}
main h1{font-family:var(--display);font-weight:400;font-size:clamp(24px,5vw,32px);line-height:1.15;margin:22px 0 8px}
main h2{font-size:19px;margin:28px 0 6px}main p,main li{color:var(--ink)}main .lead{font-size:18px}
main .small{color:var(--muted);font-size:14px}main ul{padding-left:22px}main li{margin:6px 0}
a{color:var(--accent)}a:focus-visible{outline:3px solid var(--bulb);outline-offset:2px}
footer{margin-top:28px;color:var(--muted);font-size:13px}"""

def fill_emails(body):
    """<!--if:shows-->…<!--/if--> sections appear only when that address is set in data/site.json;
    {{SHOWS}} and {{INFO}} become mailto links."""
    for key, addr in (("shows", EMAIL_SHOWS), ("info", EMAIL_INFO)):
        body = re.sub(r"<!--if:%s-->(.*?)<!--/if-->" % key, (lambda m: m.group(1)) if addr else "", body, flags=re.S)
    body = body.replace("{{SHOWS}}", f'<a href="mailto:{EMAIL_SHOWS}?subject=Show%20submission">{EMAIL_SHOWS}</a>')
    body = body.replace("{{INFO}}", f'<a href="mailto:{EMAIL_INFO}">{EMAIL_INFO}</a>')
    body = body.replace("{{SHOWS_RAW}}", EMAIL_SHOWS)
    return body.replace("{{NAME}}", NAME)

def static_page(title, desc, url, body, noindex=False):
    e = html.escape
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'<title>{e(title)}</title>\n<meta name="description" content="{e(desc)}">\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Rubik+Mono+One&family=Figtree:wght@400;500;600;700&display=swap">\n'
            f"<style>{STATIC_CSS}</style>\n" + block("head", (NOINDEX if noindex else "") + head_html(title, desc, url)) + "\n</head>\n<body>\n<div class=\"wrap\">\n"
            '<header><div class="bulbs" aria-hidden="true"><i></i><i></i><i></i></div>'
            '<a class="logo" href="/">Live Reggae <span class="onair">Music</span></a>' + toplinks_html() + '</header>\n'
            f"<main>\n{body}\n</main>\n" + block("nav", nav_html("_static")) +
            f"\n<footer>{NAME} · reggae, dancehall, soca &amp; afrobeats near you</footer>\n</div>\n</body>\n</html>\n")

def set_title_desc(page, title, desc):
    page = re.sub(r"<title>.*?</title>", lambda m: f"<title>{html.escape(title)}</title>", page, count=1, flags=re.S)
    page = re.sub(r'<meta name="description" content="[^"]*">',
                  lambda m: f'<meta name="description" content="{html.escape(desc)}">', page, count=1)
    return page

def check_page(page):
    """Make sure the page's own code knows every city in data/cities.json (and no others)."""
    problems = []
    js = page[page.rindex("<script>"):]
    centers = set(re.findall(r"\b([A-Z]{2,3}):\[-?\d", js[js.index("const CENTER="):]))
    names = re.search(r"const CITY_NAME=\{(.*?)\};", js, re.S)
    slugs = re.search(r"const CITY_SLUG=\{(.*?)\};", js, re.S)
    opts = set(re.findall(r'<option value="([A-Z]{2,3})"', page))
    for code, slug, name, short, nearby in CITIES:
        if code not in centers: problems.append(f"{code}: missing from CENTER")
        if not names or not re.search(r"\b%s:\"" % code, names.group(1)): problems.append(f"{code}: missing from CITY_NAME")
        if not slugs or f'{code}:"{slug}"' not in slugs.group(1): problems.append(f"{code}: CITY_SLUG should be \"{slug}\"")
        if code not in opts: problems.append(f"{code}: missing from the city dropdown")
        if not re.search(r"\[%s_PLACES,\"%s\"\]" % (code, code), js) and code not in ("NYC", "PHL"):
            problems.append(f"{code}: no {code}_PLACES place-name table in TABLES")
    extra = opts - {c[0] for c in CITIES}
    if extra: problems.append(f"dropdown has cities not in data/cities.json: {sorted(extra)}")
    if problems:
        sys.exit("City list mismatch between data/cities.json and index.html:\n  " + "\n  ".join(problems) +
                 "\nSee tools/ADDING_A_CITY.md.")

ARTIST_CSS = """.shows{list-style:none;padding:0!important;margin:14px 0}.shows li{border:1px solid var(--line);background:var(--surface);border-radius:12px;padding:12px 14px;margin:10px 0!important}
.shows .when{color:var(--accent);font-weight:700}.shows .where{color:var(--muted);font-size:15px}.shows .tix{display:inline-block;margin-top:6px;font-weight:700}
.artists{columns:2 220px;column-gap:28px;padding-left:18px!important}.artists li{break-inside:avoid;margin:3px 0!important}.artists span{color:var(--muted);font-size:14px}"""

def year_span(rows):
    ys = sorted({r["d"][:4] for r in rows}) or [str(datetime.date.today().year)]
    return ys[0] if len(ys) == 1 else f"{ys[0]}–{ys[-1]}"

def artist_bio(name):
    """The hand-written bio for an artist from data/artist_bios.json, matched by slug, or ""."""
    try:
        bios = json.load(open(_BP, encoding="utf-8"))
    except FileNotFoundError:
        return ""
    return {slugify(k): v for k, v in bios.items()}.get(slugify(name), "")

def artist_body(a, rows):
    e = html.escape
    bio = artist_bio(a["name"])
    city = lambda r: BY[r["city"]][2] if r.get("city") in BY else r["b"]
    cities = sorted({city(r) for r in rows})
    items = "".join(
        f'<li><div class="when">{fmt_when(r["d"], r["t"].split("|")[0])}</div>'
        f'<div><b>{e(r["title"])}</b></div>'
        f'<div class="where">{e(r["venue"])} · {e(r["area"] or "")}{", " if r["area"] else ""}{e(r["b"])}</div>'
        f'<a class="tix" href="{e(r["href"])}" rel="noopener">{e(r["label"])} ↗</a></li>' for r in rows)
    ld = [{"@context": "https://schema.org", "@type": "MusicEvent", "name": r["title"],
           "startDate": f'{r["d"]}T{r["t"].split("|")[0]}',
           "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode", "eventStatus": "https://schema.org/EventScheduled",
           "location": {"@type": "Place", "name": r["venue"], "address": r["b"]},
           "performer": {"@type": "MusicGroup", "name": a["name"]}, "url": r["href"]} for r in rows]
    where = (f" in {', '.join(cities[:-1])} and {cities[-1]}" if len(cities) > 1 else f" in {cities[0]}")
    return (f'<h1>{e(a["name"])} tour dates</h1>'
            f'<p class="lead">{len(rows)} upcoming {e(a["name"])} show{"s" if len(rows) != 1 else ""}{e(where)}, '
            f'from the official sellers, venues and promoters {e(NAME)} checks every week.</p>'
            + (f'<h2>About {e(a["name"])}</h2><p>{e(bio)}</p>' if bio else '')
            + f'<h2>Upcoming shows</h2><ul class="shows">{items}</ul>'
            f'<p class="small">Dates change: check the ticket page before you go. '
            f'<a href="/?artist={urllib.parse.quote(a["name"])}">Search {e(a["name"])} on the show finder</a> · '
            f'<a href="/artists/">All artists</a></p>'
            f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")}</script>')

def artists_index_body(arts):
    e = html.escape
    on = [(a, rows) for a, rows in arts if rows]
    off = [a for a, rows in arts if not rows and not a.get("auto")]
    li = "".join(f'<li><a href="/artists/{slugify(a["name"])}/">{e(a["name"])}</a> <span>· {len(r)} show{"s" if len(r) != 1 else ""}</span></li>' for a, r in on)
    rest = ", ".join(e(a["name"]) for a in off)
    return ('<h1>Reggae, dancehall, soca &amp; afrobeats tour dates</h1>'
            f'<p class="lead">Upcoming U.S. shows by the artists {e(NAME)} follows, from official sellers, venues and promoters.</p>'
            f'<h2>On tour now</h2><ul class="artists">{li}</ul>'
            + (f'<h2>No U.S. dates listed right now</h2><p class="small">{rest}</p>' if off else ""))

def main():
    today = datetime.date.today().isoformat()
    index_path = os.path.join(ROOT, "index.html")
    base = strip_blocks(open(index_path, encoding="utf-8").read())
    check_page(base)
    shows = city_shows()

    # Home page
    title = f"{NAME}: Reggae, Dancehall, Soca & Afrobeats Shows Near You"
    desc = ("Find upcoming reggae, dancehall, soca, calypso and afrobeats shows near you, in cities including New York, Miami, "
            "Atlanta, Washington D.C., Boston, Philadelphia, Houston, Los Angeles and the San Francisco Bay Area.")
    home = set_title_desc(base, title, desc)
    home = put_block(home, "head", head_html(title, desc, SITE + "/"), "</head>")
    home = put_block(home, "intro", intro_html("NYC"), "<footer>")
    home = put_block(home, "stories", latest_stories_html(), "<footer>")
    home = put_block(home, "toplinks", toplinks_html(), '<div class="citypick">')
    home = put_block(home, "nav", nav_html(), "<footer>")
    open(index_path, "w", encoding="utf-8").write(home)

    # City pages
    thin_cities = []
    for code, slug, name, short, nearby in CITIES:
        url = f"{SITE}/{slug}/"
        n = len(shows.get(code, []))
        title = f"Reggae Shows & Venues in {short}: Dancehall, Soca & Afrobeats | {NAME}"
        desc = (f"Every upcoming reggae, dancehall, soca, calypso and afrobeats show in {name} and within 50 miles, including {nearby}: "
                "concerts, Caribbean and afrobeats parties, sound systems and festivals, with links to each venue's or promoter's own tickets.")
        pg = set_title_desc(base, title, desc)
        thin = n < MIN_CITY_SHOWS
        if thin:
            thin_cities.append(slug)
        pg = put_block(pg, "head", (NOINDEX if thin else "") + head_html(title, desc, url) + f"<script>window.LL_CITY={json.dumps(code)}</script>", "</head>")
        pg = pg.replace('<option value="NYC" selected>', '<option value="NYC">', 1)
        pg = pg.replace(f'<option value="{code}">', f'<option value="{code}" selected>', 1)
        pg = re.sub(r'(<input id="loc"[^>]*?) value="[^"]*"', r'\1 value=""', pg, count=1)
        pg = re.sub(r'<p class="tag">.*?</p>',
                    lambda m: f'<p class="tag">Reggae, dancehall, soca, calypso and afrobeats in {html.escape(name)} and up to 50 miles around it, '
                              f'from sound-system nights to arena headliners. Enter where you are to see what\'s closest.</p>',
                    pg, count=1, flags=re.S)
        pg = pg.replace('<main id="results"></main>',
                        f'<main id="results">{static_list(code, shows.get(code, []))}</main>', 1)
        pg = put_block(pg, "intro", intro_html(code), "<footer>")
        pg = put_block(pg, "stories", latest_stories_html(), "<footer>")
        pg = put_block(pg, "guide", guide_link_html(code), "<footer>")
        pg = put_block(pg, "toplinks", toplinks_html(), '<div class="citypick">')
        pg = put_block(pg, "venues", venues_html(code, shows.get("_venues_" + code, [])), "<footer>")
        pg = put_block(pg, "nav", nav_html(code), "<footer>")
        os.makedirs(os.path.join(ROOT, slug), exist_ok=True)
        open(os.path.join(ROOT, slug, "index.html"), "w", encoding="utf-8").write(pg)
        print(f"{slug}: {n} shows in static list")

    # About / Privacy pages, from tools/pages/<slug>.html
    for slug, title, desc in STATIC_PAGES:
        body = open(os.path.join(ROOT, "tools", "pages", slug + ".html"), encoding="utf-8").read()
        body = fill_emails(body)
        os.makedirs(os.path.join(ROOT, slug), exist_ok=True)
        open(os.path.join(ROOT, slug, "index.html"), "w", encoding="utf-8").write(static_page(title, desc, f"{SITE}/{slug}/", body))
        print(f"{slug}: static page")

    # Artist tour-date pages (/artists/<name>/) for watch-list artists with upcoming shows, plus /artists/
    adir = os.path.join(ROOT, "artists")
    shutil.rmtree(adir, ignore_errors=True)
    allarts = ARTISTS + [{"name": n, "type": "", "auto": True} for n in shows.get("_auto_", [])]
    arts = sorted(((a, shows["_artists_"].get(a["name"], [])) for a in allarts), key=lambda x: x[0]["name"].lower())
    artist_urls = []
    for a, rows in arts:
        if not rows:
            continue
        slug = slugify(a["name"])
        title = f"{a['name']} Tour Dates {year_span(rows)}: Upcoming U.S. Shows & Tickets | {NAME}"
        cities = sorted({(BY[r['city']][3] if r.get('city') in BY else r['b']) for r in rows})
        desc = (f"{a['name']} concerts and tour dates in {', '.join(cities[:6])}{' and more' if len(cities) > 6 else ''}: "
                f"{len(rows)} upcoming show{'s' if len(rows) != 1 else ''} with links to official tickets.")
        url = f"{SITE}/artists/{slug}/"
        thin = len(rows) < MIN_ARTIST_SHOWS
        pg = static_page(title, desc, url, artist_body(a, rows), noindex=thin).replace("</style>", ARTIST_CSS + "</style>", 1)
        os.makedirs(os.path.join(adir, slug), exist_ok=True)
        open(os.path.join(adir, slug, "index.html"), "w", encoding="utf-8").write(pg)
        if not thin:
            artist_urls.append(url)
    title = f"Reggae, Dancehall & Afrobeats Artist Tour Dates | {NAME}"
    desc = "Upcoming U.S. tour dates for reggae, dancehall, soca and afrobeats artists, with links to official tickets."
    pg = static_page(title, desc, f"{SITE}/artists/", artists_index_body(arts)).replace("</style>", ARTIST_CSS + "</style>", 1)
    open(os.path.join(adir, "index.html"), "w", encoding="utf-8").write(pg)
    print(f"artists: {len(arts and [1 for a, r in arts if r])} artist pages, {len(artist_urls)} in sitemap")
    if thin_cities:
        print(f"noindex (under {MIN_CITY_SHOWS} shows): {', '.join(thin_cities)}")

    # Guides (/guides/ and /guides/<slug>/)
    gdir = os.path.join(ROOT, "guides")
    guide_urls = [f"{SITE}/guides/"]
    os.makedirs(gdir, exist_ok=True)
    title = f"Reggae Guides: Festivals & City Guides | {NAME}"
    desc = "Guides to U.S. reggae, dancehall, soca and afrobeats: the 2027 festival calendar and where to hear live reggae in major cities."
    pg = static_page(title, desc, f"{SITE}/guides/", guides_index_body()).replace("</style>", GUIDE_CSS + "</style>", 1)
    open(os.path.join(gdir, "index.html"), "w", encoding="utf-8").write(pg)
    for slug, title, desc, code in GUIDES:
        url = f"{SITE}/guides/{slug}/"
        pg = static_page(title, desc, url, guide_body(slug, shows)).replace("</style>", GUIDE_CSS + "</style>", 1)
        os.makedirs(os.path.join(gdir, slug), exist_ok=True)
        open(os.path.join(gdir, slug, "index.html"), "w", encoding="utf-8").write(pg)
        guide_urls.append(url)
    print(f"guides: {len(GUIDES)} guide pages")

    # Stories (/stories/ and /stories/<slug>/)
    sdir = os.path.join(ROOT, "stories")
    os.makedirs(sdir, exist_ok=True)
    title = f"Stories: Reggae, Dancehall, Soca & Afrobeats News and Roundups | {NAME}"
    desc = "Roundups and seasonal picks from the U.S. reggae, dancehall, soca and afrobeats calendar."
    pg = static_page(title, desc, f"{SITE}/stories/", stories_index_body()).replace("</style>", GUIDE_CSS + "</style>", 1)
    open(os.path.join(sdir, "index.html"), "w", encoding="utf-8").write(pg)
    guide_urls.append(f"{SITE}/stories/")
    for st in STORIES:
        url = f"{SITE}/stories/{st[0]}/"
        pg = static_page(f"{st[1]} | {NAME}", st[2], url, story_body(st, shows)).replace("</style>", GUIDE_CSS + "</style>", 1)
        os.makedirs(os.path.join(sdir, st[0]), exist_ok=True)
        open(os.path.join(sdir, st[0], "index.html"), "w", encoding="utf-8").write(pg)
        guide_urls.append(url)
    print(f"stories: {len(STORIES)} story pages")

    urls = ([SITE + "/"] + [f"{SITE}/{c[1]}/" for c in CITIES if c[1] not in thin_cities] + [f"{SITE}/{p[0]}/" for p in STATIC_PAGES]
            + guide_urls + [f"{SITE}/artists/"] + artist_urls)
    sm = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq></url>\n" for u in urls)
          + "</urlset>\n")
    open(os.path.join(ROOT, "sitemap.xml"), "w").write(sm)
    open(os.path.join(ROOT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    print("wrote sitemap.xml and robots.txt")

if __name__ == "__main__":
    main()
