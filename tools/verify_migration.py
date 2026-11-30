#!/usr/bin/env python3
"""Check that data/*.json holds exactly the text of the saved Wix pages.

Run after migrate.py, before anyone edits data/. Checks both directions:
every source line is in the data, and every English string in the data is in
the source (after the typo fixes listed in corrections.json).
"""
import json
import re
import sys

import source

ROOT = source.ROOT
CORRECTIONS = json.loads((ROOT / "tools" / "corrections.json").read_text(encoding="utf-8"))
errors = []


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def corrected(page, text):
    for fix in CORRECTIONS:
        if fix["page"] == page:
            text = text.replace(fix["old"], fix["new"])
    return text


def check(condition, message):
    if not condition:
        errors.append(message)


def words(text):
    return re.findall(r"\w+", text.lower())


def flat(value):
    if isinstance(value, dict):
        return [s for key, item in value.items() if key != "ko" for s in flat(item)]
    if isinstance(value, list):
        return [s for item in value for s in flat(item)]
    return [str(value)]


def main():
    site, people, alumni = load("site.json"), load("people.json"), load("alumni.json")
    papers, research, photos = load("publications.json"), load("research.json"), load("photos.json")

    # Every correction must still match something in its page.
    for fix in CORRECTIONS:
        text = " ".join(line for _, lines in source.blocks(fix["page"]) for line in lines)
        check(fix["old"] in text, "correction not found on %s: %r" % (fix["page"], fix["old"]))

    # Publications: same citations, same order, same year headers.
    expected = source.citations("publication")
    check([(p["year"], p["citation"]) for p in papers] == expected, "publications differ from the source page")
    for page, topic in source.TOPIC_PAGES.items():
        on_page = {source.key(c) for _, c in source.citations(page)}
        in_data = {source.key(p["citation"]) for p in papers if p.get("topic") == topic}
        check(on_page == in_data, "%s: %d papers on page, %d in data" % (topic, len(on_page), len(in_data)))

    # Plain text pages, source to data.
    names = {"research": flat(research), "people": flat(people) + flat(alumni),
             "photos": flat([p["caption"] for p in photos]), "home": flat(site)}
    headings = {"research": {"Research"}, "people": {"People", "Alumni"}, "photos": set(),
                "home": {"SONG LAB", "CONTACT US", "Shipping Address", "Lab", "Administrative Related"}}
    for page, strings in names.items():
        have = set(words(" ".join(strings)))
        joined = source.clean(" ".join(strings))
        for _, lines in source.blocks(page):
            for line in lines:
                line = corrected(page, line)
                if line in headings[page]:
                    continue
                if page == "people" and re.search(r"Ph\.D\.|M\.S\.", line):
                    # Alumni and names with degrees are split into fields; compare words.
                    missing = [w for w in words(line) if w not in have and not re.fullmatch(r"ph|d|m|s", w)]
                    check(not missing, "people: missing %s from %r" % (missing, line))
                else:
                    check(line in joined, "%s: missing %r" % (page, line[:90]))

    # Data to source.
    sources = {page: corrected(page, " ".join(l for _, ls in source.blocks(page) for l in ls))
               for page in names}
    for person in people:
        for value in (person["name"], person["title"]["en"], person["email"], person["bio"]["en"]):
            check(value in sources["people"], "people: not in source: %r" % value[:90])
    for person in alumni:
        for value in person.values():
            check(str(value) in sources["people"], "alumni: not in source: %r" % value)
    for section in research:
        for value in (section["title"]["en"], section["body"]["en"]):
            check(value in sources["research"], "research: not in source: %r" % value[:90])
    for photo in photos:
        check(photo["caption"]["en"] in sources["photos"], "photo caption not in source: %r" % photo["caption"]["en"])
    for value in [site["tagline"]["en"], site["department"]["en"], site["institute"]["en"],
                  *site["contact"]["address"]["en"], site["contact"]["lab_phone"],
                  *[v for p in site["contact"]["people"] for k, v in p.items() if k != "role"]]:
        check(value in sources["home"], "home: not in source: %r" % value)

    counts = {
        "publications": (len(papers), 91),
        "chromatin": (sum(p.get("topic") == "chromatin" for p in papers), 45),
        "neurodegeneration": (sum(p.get("topic") == "neurodegeneration" for p in papers), 11),
        "other": (sum(p.get("topic") == "other" for p in papers), 34),
        "current people": (len(people), 15),
        "alumni": (len(alumni), 24),
        "photos": (sum(len(p["images"]) for p in photos), 12),
        "captions": (len(photos), 10),
        "covers": (sum("cover" in p for p in papers), 5),
        "research texts": (len(research), 2),
    }
    for name, (got, want) in counts.items():
        print("%-18s %3d (expected %d)" % (name, got, want))
        check(got == want, "%s: %d, expected %d" % (name, got, want))
    ids = [p["id"] for p in papers]
    check(len(ids) == len(set(ids)), "duplicate publication ids")

    print("\n".join("FAIL " + e for e in errors) or "All content checks passed.")
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
