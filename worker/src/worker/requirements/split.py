"""Turn a posting's HTML into requirement bullets marked must or nice.

Pure functions. Sections are found from headings (h1-h6, or a block whose whole
text is bold, or a short line ending in ':'); list items under requirement-like
headings are must, under nice-to-have headings nice. When a posting has no such
section, the fallback keeps list items (or else sentences) that aren't under
boilerplate headings, all as must.
"""

import re
from dataclasses import dataclass
from typing import Literal

from bs4 import BeautifulSoup, Tag

Kind = Literal["must", "nice"]
Section = Literal["must", "nice", "boilerplate", "other"]

WEIGHTS: dict[Kind, float] = {"must": 1.0, "nice": 0.5}
MAX_CHUNKS = 30
MAX_CHARS = 500
MIN_WORDS = 3
HEADING_MAX_CHARS = 80

# Checked in this order: "preferred qualifications" is nice, not must.
_NICE_HEADING = re.compile(
    r"nice[- ]to[- ]have|bonus|preferred|desired|pluses|\bplus\b|extra credit|even better|"
    r"stand ?out|would be great|ideally"
)
_MUST_HEADING = re.compile(
    r"requirement|required|qualification|look(?:ing)? for|who you are|"
    r"what you(?:'ll| will)? bring|about you|you have|you(?:'ll| will)? need|what you need|"
    r"must[- ]have|you might be|you may be|you should|ideal candidate|candidate profile|"
    r"\bskills\b|^experience|your expertise|is this you|^are you|what it takes|what makes you"
)
_BOILERPLATE_HEADING = re.compile(
    r"about (?:us|the company|the team)|\babout [a-z]+$|benefit|compensation|salary|\bpay\b|"
    r"perks|^why |who we are|equal|eeo|accommodat|privacy|total rewards|"
    r"divers|inclusi|belonging|commitment|culture|life at|what we offer|offer you|"
    r"where you(?:'ll| will)? work|location|fraud|hiring range|application|how to apply|"
    r"our values|mission|flexib|remote-first|hybrid|working at|interview|"
    r"what you(?:'ll| will)? get|take care of you|^#"
)
_NICE_ITEM = re.compile(
    r"\b(?:bonus|nice[- ]to[- ]have|preferred|(?:is|are|would be) a (?:big )?plus|a plus)\b"
)
_BULLET_PREFIX = re.compile(r"^[\s•·\-–—*▪◦]+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
_BOILERPLATE_SENTENCE = re.compile(
    r"equal opportunity|regardless of|race|gender identity|accommodation|disabilit|"
    r"privacy|benefits|salary|compensation|pay range|pay grade|base pay|equity grade|"
    r"apply|applicants|we are an?|we're an?|our mission|^#"
)


@dataclass(frozen=True)
class Requirement:
    text: str
    kind: Kind
    weight: float


def normalize_heading(text: str) -> str:
    text = text.replace("’", "'").replace("‘", "'").lower()
    return " ".join(text.split()).strip(" :.*-–—")


def classify_heading(text: str) -> Section:
    heading = normalize_heading(text)
    if _NICE_HEADING.search(heading):
        return "nice"
    if _MUST_HEADING.search(heading):
        return "must"
    if _BOILERPLATE_HEADING.search(heading):
        return "boilerplate"
    return "other"


def clean_item(text: str) -> str:
    text = " ".join(text.replace(" ", " ").split())
    text = _BULLET_PREFIX.sub("", text).strip()
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rsplit(" ", 1)[0]
    return text


def _text(tag: Tag) -> str:
    return " ".join(tag.get_text(" ").split())


def _inside(tag: Tag, names: tuple[str, ...]) -> bool:
    return any(parent.name in names for parent in tag.parents)


_BLOCKS = ("p", "div", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table")


@dataclass(frozen=True)
class _Item:
    section: Section | None
    text: str
    is_list: bool


def _heading_text(tag: Tag) -> str | None:
    """The heading text if this element is a section heading, else None."""
    if _inside(tag, ("li",)):
        return None
    text = _text(tag)
    if not text or len(text) > HEADING_MAX_CHARS:
        return None
    if tag.name in ("h1", "h2", "h3", "h4", "h5", "h6"):
        return text
    if tag.name in ("strong", "b"):
        # A bold run sitting directly in a container, next to blocks, not inside a paragraph.
        if tag.parent is not None and tag.parent.name in ("div", "section", "body", "[document]"):
            return text
        return None
    if tag.name in ("p", "div"):
        if tag.find(_BLOCKS):
            return None
        bold = " ".join(_text(b) for b in tag.find_all(["strong", "b"]))
        if bold and bold == text:
            return text
        if text.endswith(":") and len(text.split()) <= 8:
            return text
    return None


def _leading_bold(tag: Tag) -> str | None:
    """Text of a short bold run that opens a longer paragraph, if any."""
    first = next((c for c in tag.children if not (isinstance(c, str) and not c.strip())), None)
    if not isinstance(first, Tag) or first.name not in ("strong", "b"):
        return None
    lead = _text(first)
    if not lead or len(lead) > HEADING_MAX_CHARS or not _text(tag).startswith(lead):
        return None
    return lead if len(_text(tag)) > len(lead) else None


def _walk(soup: BeautifulSoup) -> list[_Item]:
    """Every leaf list item and leaf paragraph, in order, with the section it falls under."""
    items: list[_Item] = []
    section: Section | None = None
    for tag in soup.find_all(True):
        heading = _heading_text(tag)
        if heading is not None:
            if not (tag.name in ("strong", "b") and _inside(tag, ("p",))):
                section = classify_heading(heading)
            continue
        if tag.name == "li" and tag.find("li") is None:
            items.append(_Item(section, _text(tag), is_list=True))
        elif tag.name in ("p", "div") and not tag.find(_BLOCKS) and not _inside(tag, ("li",)):
            text = _text(tag)
            lead = _leading_bold(tag)
            if lead:
                # "<p><strong>Benefits</strong><br>We offer...</p>": a heading plus its body.
                section = classify_heading(lead)
                text = text[len(lead) :].strip()
            items.append(_Item(section, text, is_list=False))
    if not items:
        text = " ".join(soup.get_text(" ").split())
        if text:
            items.append(_Item(None, text, is_list=False))
    return items


def _sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_END.split(text) if not _BOILERPLATE_SENTENCE.search(s.lower())]


def _keep(text: str) -> bool:
    return len(text.split()) >= MIN_WORDS


def extract_requirements(content_html: str, max_chunks: int = MAX_CHUNKS) -> list[Requirement]:
    """Requirement bullets of a posting in document order, at most max_chunks."""
    items = _walk(BeautifulSoup(content_html or "", "html.parser"))
    wanted = [i for i in items if i.section in ("must", "nice")]

    found: list[tuple[Kind, str]] = []
    # Requirement sections: their list items, or their paragraphs when they have none.
    lists = [i for i in wanted if i.is_list]
    for item in lists or wanted:
        pieces = [item.text] if item.is_list else _sentences(item.text)
        for piece in pieces:
            text = clean_item(piece)
            nice = item.section == "nice" or _NICE_ITEM.search(text.lower())
            found.append(("nice" if nice else "must", text))

    if not any(_keep(t) for _, t in found):
        # No requirement section: list items outside boilerplate, else sentences.
        kept = [i for i in items if i.section != "boilerplate"]
        candidates = [clean_item(i.text) for i in kept if i.is_list]
        if not any(_keep(c) for c in candidates):
            candidates = [clean_item(s) for i in kept for s in _sentences(i.text)]
        found = [("must", c) for c in candidates]

    seen: set[str] = set()
    unique: list[tuple[Kind, str]] = []
    for kind, text in found:
        key = text.lower()
        if _keep(text) and key not in seen:
            seen.add(key)
            unique.append((kind, text))

    return _cap(unique, max_chunks)


def _cap(unique: list[tuple[Kind, str]], max_chunks: int) -> list[Requirement]:
    """Keep document order; when over the cap, drop nice items (then trailing musts) first."""
    if len(unique) > max_chunks:
        musts = sum(1 for kind, _ in unique if kind == "must")
        nice_budget = max(0, max_chunks - musts)
        kept: list[tuple[Kind, str]] = []
        for kind, text in unique:
            if kind == "nice":
                if nice_budget == 0:
                    continue
                nice_budget -= 1
            kept.append((kind, text))
        unique = kept[:max_chunks]
    return [Requirement(text, kind, WEIGHTS[kind]) for kind, text in unique]
