"""Turn a raw Greenhouse job (list endpoint, content=true) into the fields we store.

Pure functions only, so they are easy to test against real-world strings.
"""

import hashlib
import html
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup

# --- HTML -> text -----------------------------------------------------------------

_BLANK_LINES = re.compile(r"\n\s*\n+")
_SPACES = re.compile(r"[ \t ]+")


def html_to_text(content: str | None) -> str:
    """Greenhouse escapes the description HTML once (`&lt;p&gt;`); undo that, then strip tags."""
    if not content:
        return ""
    soup = BeautifulSoup(html.unescape(content), "html.parser")
    text = soup.get_text("\n")
    lines = (_SPACES.sub(" ", line).strip() for line in text.splitlines())
    return _BLANK_LINES.sub("\n\n", "\n".join(lines)).strip()


# --- Canada -----------------------------------------------------------------------

_PROVINCES = (
    r"ontario|british columbia|qu[eé]bec|alberta|manitoba|saskatchewan|nova scotia|"
    r"new brunswick|newfoundland|prince edward island"
)
_CANADA_WORD = re.compile(rf"\bcanad(a|ian)\b|\b({_PROVINCES})\b", re.I)
# Province codes only after a comma and in capitals, so "San Francisco, CA" or the word
# "on" never count. "CA" itself is excluded: it usually means California.
_PROVINCE_CODE = re.compile(r",\s*(ON|BC|QC|AB|MB|SK|NS|NB|NL|PE|PEI)\b")
# Canadian cities that are safe on their own ("Toronto", "Toronto, CA").
_CITIES = re.compile(
    r"\b(toronto|montr[eé]al|ottawa|calgary|edmonton|winnipeg|mississauga|kitchener|"
    r"markham|burnaby|oakville|kanata|gatineau|saskatoon)\b",
    re.I,
)
# Canadian cities that share a name with a common non-Canadian place: they count unless
# the same place mentions another country/state (Vancouver, WA / Waterloo, IA).
# London, Hamilton and Victoria aren't listed at all: they only count with a province
# hint such as "London, ON".
_GUARDED_CITIES = re.compile(r"\b(vancouver|waterloo|halifax)\b", re.I)
_NOT_CANADA = re.compile(
    r"\b(united states|usa|u\.s\.|us|uk|united kingdom|england|belgium|"
    r"washington|wa|iowa|ia)\b",
    re.I,
)


def _part_is_canadian(part: str) -> bool:
    if _CANADA_WORD.search(part) or _PROVINCE_CODE.search(part) or _CITIES.search(part):
        return True
    return bool(_GUARDED_CITIES.search(part)) and not _NOT_CANADA.search(part)


def location_is_canadian(location: str | None) -> bool:
    """True if any of the ';'-separated places in a free-text location is in Canada."""
    if not location:
        return False
    return any(_part_is_canadian(p) for p in re.split(r"[;|]", location) if p.strip())


def is_canada(location_name: str | None, offices: list[dict[str, Any]] | None) -> bool:
    """Canadian (or remote-in-Canada) job, judged from the location text and the offices.

    Offices often carry a cleaner location ("Toronto, Ontario, Canada") than the job's
    free-text location ("Toronto, ON" or just "USA; Toronto").
    """
    if location_is_canadian(location_name):
        return True
    for office in offices or []:
        if location_is_canadian(office.get("location")) or location_is_canadian(office.get("name")):
            return True
    return False


# --- whole job --------------------------------------------------------------------


@dataclass(frozen=True)
class NormalizedJob:
    external_id: str
    title: str
    url: str
    location_raw: str | None
    is_canada: bool
    language: str | None
    description_text: str
    posted_at: datetime | None
    source_updated_at: datetime | None
    content_hash: str


def _parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def content_hash(raw: dict[str, Any]) -> str:
    """Changes when anything we derive fields from changes."""
    parts = [
        raw.get("title") or "",
        (raw.get("location") or {}).get("name") or "",
        raw.get("content") or "",
        raw.get("absolute_url") or "",
        raw.get("first_published") or "",
        raw.get("language") or "",
        repr(
            sorted((o.get("name") or "", o.get("location") or "") for o in raw.get("offices") or [])
        ),
    ]
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def normalize_job(raw: dict[str, Any]) -> NormalizedJob:
    location = (raw.get("location") or {}).get("name") or None
    return NormalizedJob(
        external_id=str(raw["id"]),
        title=(raw.get("title") or "").strip(),
        url=raw.get("absolute_url") or "",
        location_raw=location.strip() if location else None,
        is_canada=is_canada(location, raw.get("offices")),
        language=raw.get("language"),
        description_text=html_to_text(raw.get("content")),
        posted_at=_parse_time(raw.get("first_published")),
        source_updated_at=_parse_time(raw.get("updated_at")),
        content_hash=content_hash(raw),
    )
