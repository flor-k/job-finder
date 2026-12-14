"""Small helpers shared by the rest of the package."""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def strip_html(text: str | None) -> str:
    """Turn an HTML fragment into plain, single-spaced text."""
    if not text:
        return ""
    text = _TAG_RE.sub(" ", text)
    text = html.unescape(text)
    return _SPACE_RE.sub(" ", text).strip()


def fix_mojibake(text: str) -> str:
    """Repair UTF-8 text that was decoded as Latin-1 (common in some feeds)."""
    if "Ã" in text or "â€" in text or "â\x80" in text:
        try:
            return text.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return text
    return text


def to_utc(value) -> datetime | None:
    """Parse the date formats the sources use into an aware UTC datetime."""
    if value in (None, "", 0):
        return None
    try:
        if isinstance(value, (int, float)):
            # Some APIs give milliseconds.
            if value > 10_000_000_000:
                value = value / 1000
            return datetime.fromtimestamp(value, tz=timezone.utc)
        s = str(value).strip()
        if s.isdigit():
            return to_utc(int(s))
        # ISO 8601 ("2026-12-10T08:00:00Z", "2026-12-10T08:00:00+00:00")
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            dt = None
        if dt is None:
            # "2026-12-10 08:00:00"
            try:
                dt = datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                dt = None
        if dt is None:
            # RFC 822 ("Wed, 09 Dec 2026 15:54:32 +0000")
            dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def contains_term(text: str, term: str) -> bool:
    """Whole-word-ish match: 'uk' matches 'UK only' but not 'Ukraine'."""
    pattern = r"(?<![a-z])" + re.escape(term.strip().lower()) + r"(?![a-z])"
    return re.search(pattern, text.lower()) is not None
