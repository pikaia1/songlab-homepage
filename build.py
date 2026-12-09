#!/usr/bin/env python3
"""Build the Song Lab website from data/, templates/ and assets/ into dist/.

    python3 build.py           build into dist/
    python3 build.py --check   check the data and links without touching dist/

Python 3.9 standard library only.
"""
import html
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parent
DATA, ASSETS = ROOT / "data", ROOT / "assets"
LANGS = ("en", "ko")
TOPICS = ("chromatin", "neurodegeneration", "plant-immunity", "other")
ROLES = ("pi", "research-faculty", "postdoc", "student", "technician", "admin")
SECTIONS = (("pi", ("pi",)), ("research-faculty", ("research-faculty",)), ("postdoc", ("postdoc",)),
            ("student", ("student",)), ("staff", ("technician", "admin")))
OLD_PAGES = {"general-5": "chromatin", "general-5-1": "neurodegeneration", "general-5-2": "other"}
MAX_IMAGE_BYTES = 1_500_000
MAX_MESH_BYTES = 4_000_000
RECENT = 4

warnings = []


class BuildError(Exception):
    pass


# ---------------------------------------------------------------- data

def load(name):
    path = DATA / name
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise BuildError("data/%s is missing" % name)
    except json.JSONDecodeError as error:
        raise BuildError("data/%s line %d column %d: %s (look for a missing or extra comma or quote)"
                         % (name, error.lineno, error.colno, error.msg))


def fields(item, where, required, optional=()):
    if not isinstance(item, dict):
        raise BuildError("%s: expected {...}" % where)
    missing = [k for k in required if item.get(k) in (None, "", [])]
    unknown = [k for k in item if k not in required and k not in optional]
    if missing:
        raise BuildError("%s: missing %s" % (where, ", ".join(missing)))
    if unknown:
        raise BuildError("%s: unknown field %s (check the spelling)" % (where, ", ".join(unknown)))


def bilingual(value, where):
    if not isinstance(value, dict) or not value.get("en"):
        raise BuildError("%s: needs {\"en\": ..., \"ko\": ...} with English filled in" % where)
    if not value.get("ko"):
        warnings.append("%s: no Korean text, English is shown" % where)


def asset(path, where, limit=MAX_IMAGE_BYTES):
    """Require an asset with exactly this spelling (the web server is case-sensitive)."""
    current = ASSETS
    for part in str(path).split("/"):
        if not current.is_dir() or part not in {p.name for p in current.iterdir()}:
            raise BuildError("%s: file assets/%s not found (check upper/lower case)" % (where, path))
        current = current / part
    if current.stat().st_size > limit:
        raise BuildError("%s: assets/%s is larger than %.1f MB, please make it smaller"
                         % (where, path, limit / 1e6))


def image_size(data):
    """(width, height) of a PNG, GIF or JPEG, or None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:4] == b"GIF8":
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    i = 2
    while data[:2] == b"\xff\xd8" and i + 9 < len(data) and data[i] == 0xFF:
        if 0xC0 <= data[i + 1] <= 0xCF and data[i + 1] not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def picture_fields(value, where):
    """Check an image entry and fill in its width and height from the file."""
    fields(value, where, ("src",), ("width", "height"))
    asset(value["src"], where)
    data = (ASSETS / value["src"]).read_bytes()
    size = image_size(data)
    if not size:
        raise BuildError("%s: assets/%s must be a JPEG, PNG or GIF file" % (where, value["src"]))
    value["width"], value["height"] = size
    if b"Exif\x00\x00" in data[:65536]:
        warnings.append("%s: assets/%s carries camera data, possibly including the location" % (where, value["src"]))


def email(value, where):
    if not re.fullmatch(r"[^@\s<>\"]+@[^@\s<>\"]+\.[A-Za-z]{2,}", value):
        raise BuildError("%s: %r is not an email address" % (where, value))


def unique(items, key, name):
    seen = set()
    for item in items:
        if item[key] in seen:
            raise BuildError("data/%s: %s %r is used twice" % (name, key, item[key]))
        seen.add(item[key])


def load_all():
    d = {name: load(name + ".json") for name in
         ("site", "ui", "people", "alumni", "publications", "research", "photos", "structures")}

    site = d["site"]
    # The publishing workflow passes the address the site is served under ("/repo" on
    # github.io, empty on the lab's own domain); it replaces site.json "base_path".
    if "BASE_PATH" in os.environ:
        site["base_path"] = "/%s/" % os.environ["BASE_PATH"].strip("/") if os.environ["BASE_PATH"].strip("/") else "/"
    fields(site, "site.json", ("name", "short_name", "url", "base_path", "tagline", "department",
                               "institute", "contact", "links", "banner", "logo", "kaist_logo"))
    for key in ("tagline", "department", "institute"):
        bilingual(site[key], "site.json " + key)
    bilingual(site["contact"]["address"], "site.json address")
    for key in ("banner", "logo", "kaist_logo"):
        picture_fields(site[key], "site.json " + key)
    for person in site["contact"]["people"]:
        email(person["email"], "site.json contact")
    for name, url in site["links"].items():
        if not url.startswith(("http://", "https://")):
            raise BuildError("site.json link %s must start with http:// or https://" % name)

    for key, value in d["ui"].items():
        bilingual(value, "ui.json " + key)

    for i, p in enumerate(d["people"], 1):
        where = "people.json entry %d (%s)" % (i, p.get("name", "?"))
        fields(p, where, ("id", "role", "name", "title", "email"), ("name_ko", "photo", "bio"))
        if p["role"] not in ROLES:
            raise BuildError("%s: role must be one of %s" % (where, ", ".join(ROLES)))
        email(p["email"], where)
        bilingual(p["title"], where + " title")
        if "bio" in p:
            bilingual(p["bio"], where + " bio")
        if "photo" in p:
            picture_fields(p["photo"], where)
    unique(d["people"], "id", "people.json")

    for i, a in enumerate(d["alumni"], 1):
        fields(a, "alumni.json entry %d" % i, ("name",), ("degree", "year", "now"))

    for i, p in enumerate(d["publications"], 1):
        where = "publications.json entry %d (%s)" % (i, p.get("id", "?"))
        fields(p, where, ("id", "year", "citation"), ("journal", "topic", "cover", "doi"))
        if "journal" in p and p["journal"] not in p["citation"]:
            raise BuildError("%s: journal must be written exactly as in the citation" % where)
        if "topic" in p and p["topic"] not in TOPICS:
            raise BuildError("%s: topic must be one of %s" % (where, ", ".join(TOPICS)))
        if not re.fullmatch(r"[a-z0-9-]+", p["id"]):
            raise BuildError("%s: id may only use a-z, 0-9 and -" % where)
        if "cover" in p:
            picture_fields(p["cover"], where)
    unique(d["publications"], "id", "publications.json")
    # Entries of one year must sit together, otherwise the year heading repeats.
    years = [p["year"] for p in d["publications"]]
    groups = [y for i, y in enumerate(years) if i == 0 or years[i - 1] != y]
    if len(groups) != len(set(groups)):
        raise BuildError("publications.json: keep all papers of one year next to each other")

    for i, section in enumerate(d["research"], 1):
        where = "research.json entry %d" % i
        fields(section, where, ("id", "title", "body"))
        if section["id"] not in TOPICS:
            raise BuildError("%s: id must be one of %s" % (where, ", ".join(TOPICS)))
        bilingual(section["title"], where + " title")
        bilingual(section["body"], where + " body")

    for i, group in enumerate(d["photos"], 1):
        where = "photos.json entry %d" % i
        fields(group, where, ("caption", "images"))
        bilingual(group["caption"], where + " caption")
        for image in group["images"]:
            picture_fields(image, where)

    papers = {p["id"] for p in d["publications"]}
    for i, s in enumerate(d["structures"], 1):
        where = "structures.json entry %d" % i
        fields(s, where, ("pdb", "use", "title", "paper", "journal", "year"), ("doi", "research"))
        bilingual(s["title"], where + " title")
        if not re.fullmatch(r"[0-9][A-Z0-9]{3}", s["pdb"]):
            raise BuildError("%s: pdb should look like 6JMA" % where)
        if s["use"] not in ("hero", "featured", "gallery"):
            raise BuildError("%s: use must be hero, featured or gallery" % where)
        if s["paper"] not in papers:
            raise BuildError("%s: no publication with id %r" % (where, s["paper"]))
        hint = where + " (run tools/fetch_structures.py)"
        asset("structures/%s.webp" % s["pdb"], hint)
        if s["use"] == "hero":
            asset("structures/%s.bin" % s["pdb"], hint, MAX_MESH_BYTES)
    if sum(s["use"] == "hero" for s in d["structures"]) != 1:
        raise BuildError("structures.json: exactly one entry needs \"use\": \"hero\"")
    return d


# ---------------------------------------------------------------- pages

e = html.escape


class Page:
    """Everything needed to write one page in one language."""

    def __init__(self, data, lang, path):
        self.d, self.lang, self.path = data, lang, path  # path: "" or "people/"
        self.dir = ("" if lang == "en" else lang + "/") + path
        self.root = "../" * self.dir.count("/")

    def pick(self, value):
        """Return (text, attribute) for a bilingual value, marking English fallbacks."""
        if value.get(self.lang):
            return value[self.lang], ""
        return value["en"], ' lang="en"'

    def t(self, key):
        if key not in self.d["ui"]:
            raise BuildError("ui.json: missing %r" % key)
        return e(self.pick(self.d["ui"][key])[0])

    def tag(self, name, value, attrs=""):
        text, lang = self.pick(value)
        return "<%s%s%s>%s</%s>" % (name, attrs, lang, e(text), name)

    def link(self, path, lang=None):
        """Relative link to a page, in this language unless another is given."""
        lang = lang or self.lang
        return (self.root + ("" if lang == "en" else lang + "/") + path) or "./"

    def img(self, picture, alt, attrs=' loading="lazy"'):
        return '<img src="%sassets/%s" width="%d" height="%d" alt="%s"%s>' % (
            self.root, e(picture["src"]), picture["width"], picture["height"], e(alt), attrs)


def external(url, label, cls=""):
    return '<a href="%s"%s rel="noopener">%s</a>' % (e(url), ' class="%s"' % cls if cls else "", label)


def header(page):
    items = [("research/", "nav_research"), ("people/", "nav_people"),
             ("publication/", "nav_publications"), ("structures/", "nav_structures"), ("photos/", "nav_photos")]
    links = "".join(
        '<li><a class="pill" href="%s"%s>%s</a></li>' % (
            page.link(path), ' aria-current="page"' if page.path.startswith(path) else "", page.t(key))
        for path, key in items)
    links += '<li class="phone-only"><a class="pill" href="%s#contact">%s</a></li>' % (page.link(""), page.t("nav_contact"))
    other = "ko" if page.lang == "en" else "en"
    return """<header class="nav">
<a class="brand" href="%s"><img src="%sassets/img/logo.png" width="40" height="40" alt=""><span>%s</span></a>
<input type="checkbox" id="menu" class="menu-box"><label for="menu" class="pill menu-label">%s</label>
<nav aria-label="%s"><ul>%s</ul></nav>
<div class="nav-actions"><a class="pill glass" href="%s" hreflang="%s" lang="%s">%s</a><a class="button" href="%s#contact">%s</a></div>
</header>""" % (page.link(""), page.root, e(page.d["site"]["short_name"]), page.t("nav_menu"), page.t("nav_label"),
                 links, page.link(page.path, other), other, other, page.t("language_switch"),
                 page.link(""), page.t("nav_contact"))


def contact(page):
    c = page.d["site"]["contact"]
    address, lang = page.pick(c["address"])
    blocks = ['<div><h3>%s</h3><address%s>%s</address></div>'
              % (page.t("contact_address"), lang, "<br>".join(e(line) for line in address)),
              '<div><h3>%s</h3><p><a href="tel:%s">%s</a></p></div>'
              % (page.t("contact_lab"), dial(c["lab_phone"]), e(c["lab_phone"]))]
    for person in c["people"]:
        blocks.append('<div><h3>%s</h3><p>%s<br><a href="mailto:%s">%s</a><br><a href="tel:%s">%s</a></p></div>' % (
            page.t("contact_" + person["role"]), e(person["name"]), e(person["email"]), e(person["email"]),
            dial(person["phone"]), e(person["phone"])))
    return "".join(blocks)


def dial(number):
    return re.sub(r"[^+\d]", "", number.replace("(0)", ""))


def footer(page):
    site = page.d["site"]
    department, dep_lang = page.pick(site["department"])
    institute, inst_lang = page.pick(site["institute"])
    links = site["links"]
    return """<footer class="foot">
<div class="wrap foot-grid">
<div><p class="foot-name">%s</p><p><span%s>%s</span><br><span%s>%s</span></p></div>
<ul><li>%s</li><li>%s</li><li>%s</li></ul>
<a class="kaist" href="%s">%s</a>
</div>
<p class="wrap legal">%s</p>
</footer>""" % (
        e(site["name"]), dep_lang, e(department), inst_lang, e(institute),
        external(links["department"], page.t("link_department")),
        external(links["gallery"], page.t("link_gallery")),
        '<a href="%s#contact">%s</a>' % (page.link(""), page.t("nav_contact")),
        e(links["kaist"]), page.img(site["kaist_logo"], "KAIST"), page.t("footer_copyright"))


def paper_link(page, structure):
    label = "%s, %s" % (e(structure["journal"]), structure["year"])
    if structure.get("doi"):
        return external("https://doi.org/" + structure["doi"], label)
    return '<a href="%s#%s">%s</a>' % (page.link("publication/"), structure["paper"], label)


def rcsb(structure):
    return external("https://www.rcsb.org/structure/" + structure["pdb"], "PDB " + structure["pdb"])


def structure_image(page, structure, attrs=' loading="lazy"'):
    return '<img src="%sassets/structures/%s.webp" width="800" height="800" alt="%s %s: %s"%s>' % (
        page.root, structure["pdb"], page.t("structure_alt"), structure["pdb"],
        e(page.pick(structure["title"])[0]), attrs)


# "Song, J.J.", also written "Song J.J.", "Song, J. J." or "Song JJ"
PI_NAME = re.compile(r"\bSong,? J\.? ?J\b\.?")


def bold_citation(paper):
    """Escape a citation, with the PI's name and the journal in bold."""
    text = paper["citation"]
    spans = [m.span() for m in PI_NAME.finditer(text)]
    if paper.get("journal"):
        start = text.rfind(paper["journal"])
        spans.append((start, start + len(paper["journal"])))
    out, done = [], 0
    for start, end in sorted(spans):
        out.append("%s<b>%s</b>" % (e(text[done:start]), e(text[start:end])))
        done = end
    return "".join(out) + e(text[done:])


def citation_item(page, paper):
    cover = ""
    if "cover" in paper:
        cover = page.img(paper["cover"], page.d["ui"]["cover_alt"][page.lang])
    text = bold_citation(paper)
    if paper.get("doi"):
        text += " " + external("https://doi.org/" + paper["doi"], "DOI")
    return '<li id="%s"%s><p lang="en">%s</p>%s</li>' % (
        paper["id"], ' class="with-cover"' if cover else "", text, cover)


def first_sentences(text, count=2):
    parts = re.split(r"(?<=\.)\s+(?=\S)", text) if text else []
    return " ".join(parts[:count])


def structure_card(page, structure, heading="h3"):
    return '<li><div class="card-art">%s</div>%s<p>%s<br>%s</p></li>' % (
        structure_image(page, structure), page.tag(heading, structure["title"]),
        rcsb(structure), paper_link(page, structure))


def home(page):
    d, site = page.d, page.d["site"]
    hero = next(s for s in d["structures"] if s["use"] == "hero")
    department = page.pick(site["department"])
    institute = page.pick(site["institute"])
    cards = []
    for section in d["research"]:
        art = next((s for s in d["structures"] if s.get("research") == section["id"]), None)
        body, lang = page.pick(section["body"])
        cards.append('<article class="card">%s<div>%s<p%s>%s</p><a class="pill tint" href="%s#%s">%s</a></div></article>' % (
            '<div class="card-art">%s</div>' % structure_image(page, art) if art else "",
            page.tag("h3", section["title"]), lang, e(first_sentences(body)),
            page.link("research/"), section["id"], page.t("read_more")))
    gallery = "".join(structure_card(page, s) for s in d["structures"] if s["use"] == "featured")
    recent = "".join(citation_item(page, p) for p in d["publications"][:RECENT])
    return """<section class="hero">
<div class="wrap hero-grid">
<div class="hero-text">
<p class="eyebrow">%s</p>
%s
<p class="hero-sub"><span%s>%s</span><br><span%s>%s</span></p>
<p class="actions"><a class="button" href="%s">%s</a><a class="pill glass" href="%s">%s</a></p>
</div>
<figure class="viewer" data-structure="%sassets/structures/%s.bin">
<div class="stage">%s<canvas aria-hidden="true"></canvas></div>
<figcaption><span>%s: <span%s>%s</span><br>%s</span><button type="button" class="pill glass" hidden data-pause="%s" data-play="%s">%s</button></figcaption>
</figure>
</div>
</section>
<section class="band">
<div class="wrap"><p class="eyebrow">%s</p><h2>%s</h2><div class="cards">%s</div></div>
</section>
<section class="band light">
<div class="wrap narrow"><h2>%s</h2><ul class="papers">%s</ul><p class="center"><a class="pill tint" href="%s">%s</a></p></div>
</section>
<section class="band">
<div class="wrap"><p class="eyebrow">%s</p><h2>%s</h2><ul class="gallery">%s</ul><p class="center"><a class="pill glass" href="%s">%s</a></p></div>
</section>
<div class="banner">%s</div>
<section class="band" id="contact">
<div class="wrap"><h2>%s</h2><div class="contact">%s</div></div>
</section>""" % (
        e(site["name"]), page.tag("h1", site["tagline"]),
        department[1], e(department[0]), institute[1], e(institute[0]),
        page.link("research/"), page.t("hero_research"), page.link("publication/"), page.t("hero_publications"),
        page.root, hero["pdb"], structure_image(page, hero, ' fetchpriority="high"'),
        rcsb(hero), page.pick(hero["title"])[1], e(page.pick(hero["title"])[0]), paper_link(page, hero),
        page.t("pause"), page.t("play"), page.t("pause"),
        page.t("areas_eyebrow"), page.t("areas_title"), "".join(cards),
        page.t("recent_title"), recent, page.link("publication/"), page.t("all_publications"),
        page.t("structures_eyebrow"), page.t("structures_title"), gallery, page.link("structures/"), page.t("all_structures"),
        page.img(site["banner"], d["ui"]["banner_alt"][page.lang]),
        page.t("contact_title"), contact(page))


def page_head(title, extra=""):
    return '<div class="page-head"><div class="wrap narrow"><h1>%s</h1>%s</div></div>' % (title, extra)


def research(page):
    sections = []
    for section in page.d["research"]:
        art = next((s for s in page.d["structures"] if s.get("research") == section["id"]), None)
        figure = ""
        if art:
            figure = '<figure class="plate">%s<figcaption>%s: <span%s>%s</span><br>%s</figcaption></figure>' % (
                structure_image(page, art), rcsb(art), page.pick(art["title"])[1],
                e(page.pick(art["title"])[0]), paper_link(page, art))
        sections.append('<section class="research-topic" id="%s">%s%s%s<p><a class="pill tint" href="%s">%s</a></p></section>' % (
            section["id"], page.tag("h2", section["title"]), figure, page.tag("p", section["body"], ' class="prose"'),
            page.link("publication/%s/" % section["id"]), page.t("research_papers")))
    return page_head(page.t("research_title")) + '<div class="wrap narrow">%s</div>' % "".join(sections)


def person_card(page, p):
    name = p.get("name_ko") if page.lang == "ko" and p.get("name_ko") else p["name"]
    photo = page.img(p["photo"], name) if "photo" in p else '<div class="no-photo"></div>'
    bio = page.tag("p", p["bio"]) if "bio" in p else ""
    return '<article class="person" id="%s">%s<div><h3>%s</h3>%s<p class="mail"><a href="mailto:%s">%s</a></p>%s</div></article>' % (
        e(p["id"]), photo, e(name), page.tag("p", p["title"], ' class="role"'), e(p["email"]), e(p["email"]), bio)


def people(page):
    out = []
    for key, roles in SECTIONS:
        group = sorted((p for p in page.d["people"] if p["role"] in roles), key=lambda p: roles.index(p["role"]))
        if group:
            out.append('<section><h2>%s</h2><div class="people">%s</div></section>' % (
                page.t("role_" + key), "".join(person_card(page, p) for p in group)))
    rows = "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % tuple(
        e(str(a.get(k, ""))) for k in ("name", "degree", "year", "now")) for a in page.d["alumni"])
    head = "".join('<th scope="col">%s</th>' % page.t("alumni_" + k) for k in ("name", "degree", "year", "now"))
    out.append('<section id="alumni"><h2>%s</h2><div class="table"><table lang="en"><thead lang="%s"><tr>%s</tr></thead><tbody>%s</tbody></table></div></section>'
               % (page.t("alumni_title"), page.lang, head, rows))
    return page_head(page.t("people_title")) + '<div class="wrap">%s</div>' % "".join(out)


def publications(page, topic=None):
    papers = [p for p in page.d["publications"] if topic is None or p.get("topic") == topic]
    tabs = "".join('<li><a class="pill tint" href="%s"%s>%s</a></li>' % (
        page.link("publication/" + (t + "/" if t else "")), ' aria-current="page"' if t == topic else "",
        page.t("topic_" + (t or "all"))) for t in (None,) + TOPICS)
    years = []
    for paper in papers:
        if not years or years[-1][0] != paper["year"]:
            years.append((paper["year"], []))
        years[-1][1].append(paper)

    def anchor(year):
        return "y" + re.sub(r"\D", "", year)

    jump = "".join('<li><a href="#%s">%s</a></li>' % (anchor(y), e(y)) for y, _ in years)
    body = "".join('<section class="year" id="%s"><h2>%s</h2><ul class="papers">%s</ul></section>' % (
        anchor(y), e(y), "".join(citation_item(page, p) for p in group)) for y, group in years)
    heading = page.t("publications_title")
    if topic:
        heading = page.t("heading_" + topic if "heading_" + topic in page.d["ui"] else "topic_" + topic)
    extra = '<nav aria-label="%s"><ul class="tabs">%s</ul></nav><nav aria-label="%s"><ul class="years">%s</ul></nav>' % (
        page.t("topics_label"), tabs, page.t("years_label"), jump)
    return page_head(heading, extra) + '<div class="wrap narrow">%s</div>' % body


def structure_gallery(page):
    """Every structure, newest first; entries of one paper stay together."""
    order = {p["id"]: i for i, p in enumerate(page.d["publications"])}
    entries = sorted(page.d["structures"], key=lambda s: (-s["year"], order[s["paper"]], s["pdb"]))
    cards = "".join(structure_card(page, s, "h2") for s in entries)
    return page_head(page.t("structures_page_title")) + '<div class="wrap"><ul class="gallery">%s</ul></div>' % cards


def photos(page):
    out = []
    for group in page.d["photos"]:
        caption = page.pick(group["caption"])[0]
        images = "".join('<a href="%sassets/%s">%s</a>' % (page.root, e(i["src"]), page.img(i, caption))
                         for i in group["images"])
        out.append('<figure class="shot"><div class="shot-row n%d">%s</div>%s</figure>'
                   % (len(group["images"]), images, page.tag("figcaption", group["caption"])))
    return page_head(page.t("photos_title")) + '<div class="wrap">%s</div>' % "".join(out)


# ---------------------------------------------------------------- output

def render(page, title, content, template, dark=False, viewer=False, absolute_root=None):
    site = page.d["site"]
    if absolute_root is not None:
        page.root = absolute_root
    full = "%s | %s" % (title, site["name"]) if title else "%s | %s, KAIST" % (site["name"], page.pick(site["tagline"])[0])
    description = "%s. %s, %s." % tuple(page.pick(site[k])[0] for k in ("tagline", "department", "institute"))
    if absolute_root is None:
        urls = {lang: "%s/%s%s" % (site["url"], "" if lang == "en" else lang + "/", page.path) for lang in LANGS}
        meta = '<link rel="canonical" href="%s">' % urls[page.lang]
        meta += "".join('<link rel="alternate" hreflang="%s" href="%s">' % (l, u) for l, u in urls.items())
        meta += '<meta property="og:title" content="%s"><meta property="og:image" content="%s/assets/%s">' % (
            e(full), site["url"], site["banner"]["src"])
    else:
        meta = ""
    # A copy served under a sub-address is a preview: keep it out of search engines.
    if absolute_root is not None or site["base_path"] != "/":
        meta += '<meta name="robots" content="noindex">'
    scripts = "".join('<script src="%sassets/js/%s" defer></script>' % (page.root, name)
                      for name in ("mol.js", "viewer.js")) if viewer else ""
    return template.substitute(
        lang=page.lang, title=e(full), description=e(description), meta=meta, root=page.root,
        body_class="dark" if dark else "light-page", skip=page.t("skip"), header=header(page),
        content=content, footer=footer(page), scripts=scripts)


def write(out, relative, text):
    target = out / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def build(out):
    d = load_all()
    template = Template((ROOT / "templates" / "base.html").read_text(encoding="utf-8"))
    shutil.copytree(ASSETS, out / "assets", ignore=shutil.ignore_patterns(".DS_Store"))
    site, urls = d["site"], []
    for lang in LANGS:
        ui = {k: v.get(lang) or v["en"] for k, v in d["ui"].items()}
        pages = [("", "", home), ("research/", ui["research_title"], research),
                 ("people/", ui["people_title"], people), ("publication/", ui["publications_title"], publications),
                 ("photos/", ui["photos_title"], photos),
                 ("structures/", ui["structures_page_title"], structure_gallery)]
        pages += [("publication/%s/" % t, ui["topic_" + t], lambda page, t=t: publications(page, t)) for t in TOPICS]
        for path, title, make in pages:
            page = Page(d, lang, path)
            write(out, page.dir + "index.html", render(page, title, make(page), template,
                                                    dark=path in ("", "structures/"), viewer=path == ""))
            urls.append("%s/%s" % (site["url"], page.dir))

    # GitHub Pages serves 404.html for any unknown address, so its links must be absolute.
    page = Page(d, "en", "")
    page.root = site["base_path"]
    content = page_head(page.t("notfound_title"), '<p><a class="button" href="%s">%s</a></p>'
                        % (site["base_path"], page.t("notfound_home")))
    write(out, "404.html", render(page, page.d["ui"]["notfound_title"]["en"], content, template,
                                  absolute_root=site["base_path"]))

    # Old Wix addresses.
    for old, topic in OLD_PAGES.items():
        target = "../publication/%s/" % topic
        write(out, old + "/index.html",
              '<!doctype html><html lang="en"><meta charset="utf-8"><title>Moved</title>'
              '<meta http-equiv="refresh" content="0; url=%s"><link rel="canonical" href="%s/publication/%s/">'
              '<p>%s <a href="%s">%s</a></p></html>\n'
              % (target, site["url"], topic, e(d["ui"]["moved"]["en"]), target, target))

    write(out, "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join("<url><loc>%s</loc></url>\n" % e(u) for u in urls) + "</urlset>\n")
    write(out, "robots.txt", "User-agent: *\nAllow: /\nSitemap: %s/sitemap.xml\n" % site["url"])
    write(out, ".nojekyll", "")
    check_links(out, site["base_path"])
    return len(urls)


def check_links(out, base_path):
    """Every internal link, image and anchor in the built pages must exist."""
    pages = {p: p.read_text(encoding="utf-8") for p in out.rglob("*.html")}
    ids = {p: set(re.findall(r'\sid="([^"]+)"', text)) for p, text in pages.items()}
    known = {p.resolve(): i for p, i in ids.items()}
    broken = []
    for path, text in pages.items():
        for url in re.findall(r'(?:href|src|data-structure)="([^"]*)"', text):
            if re.match(r"[a-z]+:", url):
                continue
            target, _, anchor = html.unescape(url).partition("#")
            if path.name == "404.html" and target.startswith(base_path):
                destination = out / target[len(base_path):]
            else:
                destination = path.parent / target if target else path
            destination = destination.resolve()
            if destination.is_dir():
                destination = destination / "index.html"
            if not destination.exists() or (anchor and anchor not in known.get(destination, set())):
                broken.append("%s -> %s" % (path.relative_to(out), url))
    if broken:
        raise BuildError("broken links:\n  " + "\n  ".join(sorted(set(broken))[:30]))


def main():
    checking = "--check" in sys.argv
    try:
        with tempfile.TemporaryDirectory() as temporary:
            staging = Path(temporary) / "site"
            staging.mkdir()
            count = build(staging)
            if not checking:
                shutil.rmtree(ROOT / "dist", ignore_errors=True)
                shutil.copytree(staging, ROOT / "dist")
    except BuildError as error:
        print("BUILD FAILED: %s" % error, file=sys.stderr)
        sys.exit(1)
    for warning in warnings:
        print("warning: " + warning)
    print("%s %d pages%s" % ("Checked" if checking else "Built", count, "" if checking else " into dist/"))


if __name__ == "__main__":
    main()
