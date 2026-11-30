#!/usr/bin/env python3
"""One-time move of the Wix content into data/*.json and assets/img/.

The files in data/ are the source of truth afterwards, so this refuses to
overwrite them unless --force is given. Needs the snapshots in _source/pages/
and macOS `sips`. Python 3.9 standard library only.
"""
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import source

ROOT = source.ROOT
DATA, IMG, ORIGINALS = ROOT / "data", ROOT / "assets" / "img", ROOT / "_source" / "img"
CORRECTIONS = json.loads((ROOT / "tools" / "corrections.json").read_text(encoding="utf-8"))
KO = json.loads((ROOT / "tools" / "ko_drafts.json").read_text(encoding="utf-8"))
MEDIA = "https://static.wixstatic.com/media/"


def corrected(page, text):
    for fix in CORRECTIONS:
        if fix["page"] == page:
            text = text.replace(fix["old"], fix["new"])
    return text


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("ph.d.", "")).strip("-")


def save(name, value):
    (DATA / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch(url, target):
    if not target.exists():
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 site-migration"})
        with urllib.request.urlopen(request, timeout=60) as response:
            target.write_bytes(response.read())
    return target


def dimensions(path):
    out = subprocess.run(["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return tuple(int(re.search(key + r": (\d+)", out).group(1)) for key in ("pixelWidth", "pixelHeight"))


def strip_jpeg_metadata(path):
    """Drop EXIF/XMP (APP1) and comment segments, which may hold GPS positions."""
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        return
    out, i = bytearray(data[:2]), 2
    while i + 4 <= len(data) and data[i] == 0xFF and data[i + 1] != 0xDA:
        end = i + 2 + int.from_bytes(data[i + 2:i + 4], "big")
        if data[i + 1] not in (0xE1, 0xED, 0xFE):
            out += data[i:end]
        i = end
    path.write_bytes(bytes(out) + data[i:])


def picture(image, relative, max_height=None, max_width=None):
    """Download one Wix image as shown on the site, without upscaling.

    Keeps the Wix crop and the displayed aspect ratio. Returns {src, width, height}.
    """
    original = fetch(MEDIA + image["media"], ORIGINALS / image["media"])
    if image["crop"]:
        crop = dict(part.split("_") for part in image["crop"].split(","))
        full_w, full_h = int(crop["w"]), int(crop["h"])
    else:
        full_w, full_h = dimensions(original)
    aspect = image["w"] / image["h"]
    width = min(full_w, int(full_h * aspect))
    if max_width:
        width = min(width, max_width)
    if max_height:
        width = min(width, int(max_height * aspect))
    height = round(width / aspect)
    transform = "/v1/" + ("crop/%s/" % image["crop"] if image["crop"] else "")
    transform += "fill/w_%d,h_%d,al_c,q_85/image.jpg" % (width, height)
    target = IMG / (relative + ".jpg")
    target.parent.mkdir(parents=True, exist_ok=True)
    fetch(MEDIA + image["media"] + transform, target)
    if target.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n":
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "85",
                        str(target), "--out", str(target)], check=True, capture_output=True)
    strip_jpeg_metadata(target)
    width, height = dimensions(target)
    return {"src": "img/%s.jpg" % relative, "width": width, "height": height}


def original_file(media, relative):
    """Copy an image byte for byte (logos and the animated cover)."""
    target = IMG / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(fetch(MEDIA + media, ORIGINALS / media).read_bytes())
    width, height = dimensions(target)
    return {"src": "img/" + relative, "width": width, "height": height}


def site():
    lines = dict(source.blocks("home"))
    contact = [corrected("home", line) for line in lines["comp-igqaaw3s2"]]

    def between(start, end):
        return contact[contact.index(start) + 1:contact.index(end) if end else None]

    lab = between("Lab", "Administrative Related")
    admin = between("Administrative Related", "Ji-Joon Song")
    pi = between("Ji-Joon Song", None)
    home_images = {i["alt"] or i["media"]: i for i in source.images("home")}
    return {
        "name": "Song Laboratory",
        "short_name": "SONG LAB",
        "url": "https://www.song-kaist.org",
        "base_path": "/",
        "tagline": {"en": lines["comp-j56e7x0y"][0], "ko": KO["tagline"]},
        "department": {"en": lines["comp-jlq1ajx0"][0], "ko": KO["department"]},
        "institute": {"en": lines["comp-jlq1ajx0"][1], "ko": KO["institute"]},
        "contact": {
            "address": {"en": between("Shipping Address", "Lab"), "ko": KO["contact"]["address"]},
            "lab_phone": lab[0],
            "people": [
                {"role": "admin", "name": admin[0], "email": admin[1], "phone": admin[2]},
                {"role": "pi", "name": "Ji-Joon Song", "email": pi[0], "phone": pi[1]},
            ],
        },
        "links": {
            "department": "http://bio.kaist.ac.kr",
            "kaist": "http://www.kaist.ac.kr",
            "gallery": "https://songj8.wixsite.com/photography",
        },
        # The sparkler photograph behind the old home page.
        "banner": picture({"media": next(i["media"] for i in source.images("home") if "390c7ab0" in i["media"]),
                           "crop": None, "w": 3688, "h": 2001}, "home-banner", max_width=1600),
        "logo": original_file(home_images["nuc1.png"]["media"], "logo.png"),
        "kaist_logo": original_file(home_images["KAIST_logo_tran.gif"]["media"], "kaist-logo.gif"),
    }


# Block ids pair each person's heading with the matching bio; the Wix HTML order is interleaved.
PEOPLE = [
    # (heading block, bio block, role, portrait alt text)
    ("comp-igbz89fo", "comp-igbz3mbl", "pi", "Ji-JoonSong_bench.JPG"),
    ("WRchTxt7", "WRchTxt0", "research-faculty", "조수민.jpg"),
    ("comp-mm6v4gx3", "comp-mm6v4gww", "postdoc", "박재희.jpg"),
    ("comp-k0d0mqjh", "comp-k0d0qdx6", "student", "1558267949264_edited.jpg"),
    ("comp-kqujxrvq", "comp-kquk1t8x", "student", "김나윤.jpg"),
    ("comp-jm0jl37c", "comp-jm0jl35e", "student", "iOS%20%EC%9D%B4%EB%AF%B8%EC%A7%80_edited"),
    ("comp-kquk3tbx", "comp-l9hord98", "student", "SMWoo.jpeg"),
    ("comp-l9hord9o", "comp-kqukmapn", "student", "김재성_edited_edited.jpg"),
    ("comp-lk8vxhfd", "comp-lk8vxhen", "student", "김득영_사진.jpg"),
    ("comp-mqkd65j05", "comp-mqkd65ix", "student", "심준혁.jpg"),
    ("comp-mqkd5xj84", "comp-mqkd5xj6", "student", "강지우.jpg"),
    ("comp-jm0scr8h", "comp-jm0scr5y", "technician", "신유미.jpg"),
    ("comp-mm6va15w", "comp-mm6va15y1", "technician", "이미경.jpg"),
    ("comp-mm6va4tm1", "comp-mm6va4tn3", "technician", "이주현.jpg"),
    ("comp-igbz89fk", "WRchTxt2", "admin", "다빈.jpg"),
]


def people():
    blocks = dict(source.blocks("people"))
    portraits = {i["alt"]: i for i in source.images("people")}
    out = []
    for heading, bio, role, alt in PEOPLE:
        name, title, email = blocks[heading]
        ident = slug(name)
        text = corrected("people", " ".join(blocks[bio]))
        if not text.startswith(name.split()[0]):
            raise SystemExit("bio does not match %s: %s" % (name, text[:40]))
        out.append({
            "id": ident, "role": role, "name": name,
            "title": {"en": title, "ko": KO["titles"][title]},
            "email": email,
            "photo": picture(portraits[alt], "people/" + ident, max_height=480),
            "bio": {"en": text, "ko": KO["bios"][ident]},
        })
    return out


def alumni():
    out = []
    for line in dict(source.blocks("people"))["comp-jmij1a8l"]:
        line = corrected("people", line)
        year = re.search(r"\((\d{4})\)", line)
        if year:
            line = (line[:year.start()] + line[year.end():]).replace(",  ", ", ")
        degree = re.search(r"\b(Ph\.D\.|M\.S\.)", line)
        entry = {"name": line[:degree.start()].strip(" ,")}
        entry["degree"] = degree.group(1)
        if year:
            entry["year"] = int(year.group(1))
        now = source.clean(line[degree.end():]).strip(" ,")
        if now:
            entry["now"] = now.rstrip(".") if now.endswith("USA.") else now
        out.append(entry)
    return out


# Journal covers on the publication page, matched by position on that page.
COVERS = {
    "JMB.png": ("jmb-2013", "Brucella Immunogenic BP26"),
    "jbc.png": ("jbc-2011", "Ash1L catalytic domain"),
    "GnD.png": ("genes-dev-2008", "Structural basis of Histone recognition by p55"),
    "CurrentOpinion.gif": ("curr-opin-2006", "Argonaute and RNA"),
    "science.png": ("science-2004", "Crystal structure of Argonaute and its implications"),
}


def publications():
    topics = {}
    for page, topic in source.TOPIC_PAGES.items():
        for _, citation in source.citations(page):
            topics[source.key(citation)] = topic
    out, seen = [], {}
    for year, citation in source.citations("publication"):
        first = re.match(r"[A-Za-z]+", citation).group(0).lower()
        own_year = re.findall(r"(?:19|20)\d\d(?=\))", citation)
        stem = "%s-%s" % (first, own_year[-1] if own_year else year.rstrip("-"))
        seen[stem] = seen.get(stem, 0) + 1
        entry = {"id": stem if seen[stem] == 1 else "%s-%d" % (stem, seen[stem]),
                 "year": year, "citation": citation}
        topic = topics.get(source.key(citation))
        if topic:
            entry["topic"] = topic
        out.append(entry)
    for image in source.images("publication"):
        if image["alt"] not in COVERS:
            continue
        name, phrase = COVERS[image["alt"]]
        match = [e for e in out if phrase in e["citation"]]
        if len(match) != 1:
            raise SystemExit("cover %s matches %d papers" % (name, len(match)))
        if image["alt"].endswith(".gif"):
            match[0]["cover"] = original_file(image["media"], "covers/%s.gif" % name)
        else:
            match[0]["cover"] = picture(image, "covers/" + name, max_height=480)
    return out


def research():
    blocks = dict(source.blocks("research"))
    pairs = [("chromatin", "comp-j56edoym", "comp-j56ehix1"),
             ("neurodegeneration", "comp-kcna1mms", "comp-j56eh59x")]
    return [{
        "id": ident,
        "title": {"en": " ".join(blocks[head]), "ko": KO["research"][ident]["title"]},
        "body": {"en": corrected("research", " ".join(blocks[body])), "ko": KO["research"][ident]["body"]},
    } for ident, head, body in pairs]


# (caption block, number of images) in page order.
PHOTOS = [("comp-mmqai13u", 1), ("comp-lyu059in", 1), ("comp-l9hp19rb", 1), ("comp-krh0s4ep", 1),
          ("comp-kn3t4yeo", 1), ("comp-jw4h37hq", 2), ("comp-jmijv4xp", 2), ("comp-jmijv9c3", 1),
          ("comp-jmiiraiv", 1), ("comp-jmirbxf9", 1)]


def photos():
    captions = dict(source.blocks("photos"))
    queue = [i for i in source.images("photos") if i["alt"] != "nuc1.png"]
    if len(queue) != sum(count for _, count in PHOTOS):
        raise SystemExit("unexpected number of photos: %d" % len(queue))
    out = []
    for number, (block, count) in enumerate(PHOTOS):
        caption = corrected("photos", " ".join(captions[block]))
        group = []
        for _ in range(count):
            image = queue.pop(0)
            name = "lab-%02d%s" % (number + 1, "" if count == 1 else "-" + "ab"[len(group)])
            group.append(picture(image, "photos/" + name, max_width=1600))
        out.append({"caption": {"en": caption, "ko": KO["photos"][number]}, "images": group})
    return out


def main():
    if (DATA / "publications.json").exists() and "--force" not in sys.argv:
        raise SystemExit("data/ already filled. Use --force to overwrite your edits.")
    DATA.mkdir(exist_ok=True)
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    save("site.json", site())
    save("people.json", people())
    save("alumni.json", alumni())
    save("publications.json", publications())
    save("research.json", research())
    save("photos.json", photos())
    print("data/ and assets/img/ written")


if __name__ == "__main__":
    main()
