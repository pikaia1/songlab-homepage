"""Read the text blocks and images of the saved Wix pages in _source/pages/.

Shared by migrate.py and verify_migration.py. Python 3.9 standard library only.
"""
import html
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "_source" / "pages"
TOPIC_PAGES = {"general-5": "chromatin", "general-5-1": "neurodegeneration", "general-5-2": "other"}
# Header and footer text blocks repeated on every page.
CHROME_IDS = {"SITE_STRUCTURE_WRichText_0", "SITE_STRUCTURE_WRichText_1"}
# Unused Wix template text on the Chromatin page.
PLACEHOLDER_START = "This is a Paragraph. Click on"

_VOID = {"br", "img", "meta", "link", "input", "hr", "source", "wbr", "area", "base", "col", "embed", "track", "param"}
_BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6"}


def clean(text):
    """Remove zero-width characters and collapse all whitespace."""
    return re.sub(r"\s+", " ", text.replace("​", "").replace("\xa0", " ")).strip()


class _Blocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.blocks, self.current, self.depth = [], [], None, 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in _VOID:
            if tag == "br" and self.current is not None:
                self.current["text"] += "\n"
            return
        if attrs.get("data-testid") == "richTextElement" and self.current is None:
            self.current = {"id": attrs.get("id"), "text": ""}
            self.depth = len(self.stack)
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in _VOID or tag not in self.stack:
            return
        while self.stack and self.stack.pop() != tag:
            pass
        if self.current is not None:
            if tag in _BLOCK:
                self.current["text"] += "\n"
            if len(self.stack) <= self.depth:
                self.blocks.append(self.current)
                self.current = None

    def handle_data(self, data):
        if self.current is not None and self.stack and self.stack[-1] not in ("script", "style"):
            self.current["text"] += data


def blocks(page):
    """Return [(block_id, [clean lines])] for one page, without header/footer."""
    parser = _Blocks()
    parser.feed((PAGES / (page + ".html")).read_text(encoding="utf-8"))
    out = []
    for block in parser.blocks:
        if block["id"] in CHROME_IDS:
            continue
        lines = [clean(line) for line in block["text"].split("\n")]
        lines = [line for line in lines if line]
        if lines:
            out.append((block["id"], lines))
    return out


def images(page):
    """Return [{alt, media, crop, w, h}] for the <img> tags of a page, in order."""
    source = (PAGES / (page + ".html")).read_text(encoding="utf-8")
    out = []
    for tag in re.findall(r"<img[^>]*>", source[source.find("<body"):]):
        src = re.search(r'src="([^"]+)"', tag)
        alt = re.search(r'alt="([^"]*)"', tag)
        if not src:
            continue
        url = src.group(1)
        media = re.search(r"/media/([^/]+)", url)
        crop = re.search(r"/crop/([^/]+)", url)
        size = re.search(r"/fill/w_(\d+),h_(\d+)", url)
        out.append({
            "alt": html.unescape(alt.group(1)) if alt else "",
            "media": media.group(1) if media else "",
            "crop": crop.group(1) if crop else None,
            "w": int(size.group(1)) if size else None,
            "h": int(size.group(2)) if size else None,
        })
    return out


YEAR = re.compile(r"^(?:19|20)\d\d-?$")
# Lines that start the second half of a citation wrapped onto two lines on the Wix page.
CONTINUATIONS = ("forms a Channel-like Structure.", "Ash1L catalytic domain", "its implications for RISC Slicer")


def citations(page):
    """Return [(year_header_or_None, citation)] in page order."""
    joined, year = [], None
    for _, lines in blocks(page):
        for line in lines:
            if YEAR.match(line):
                year = line
            elif line.startswith(CONTINUATIONS):
                joined[-1] = (joined[-1][0], joined[-1][1] + " " + line)
            else:
                joined.append((year, line))
    # Headings and the template placeholder are the only lines without a year.
    return [(y, line) for y, line in joined
            if not line.startswith(PLACEHOLDER_START) and re.search(r"(?:19|20)\d\d|Mol\. Cells 31", line)]


def key(citation):
    """Comparison key that ignores spacing and punctuation differences between pages."""
    return re.sub(r"[^a-z0-9]", "", citation.lower())
