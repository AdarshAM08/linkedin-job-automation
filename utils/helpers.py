"""
Small, reusable helper functions shared across the automation modules.
"""

import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

# ---------------------------------------------------------------------------
# Email extraction
# ---------------------------------------------------------------------------

# Handles:
#   • Standard TLDs:            .com  .org  .net  .edu
#   • Country / sub-TLDs:       .co.in  .co.uk  .com.au
#   • New TLDs:                 .io  .ai  .tech  .dev  .app  .jobs
#   • Emails in brackets:       [user@domain.com]  (user@domain.com)
#   • Emails after prefixes:    "email:", "contact:", "reach me at"
#   • Emails across line-breaks (re.DOTALL not needed — @ anchors the match)
_EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}"
)

# Characters that may surround an email but are not part of it
_EMAIL_STRIP_CHARS = " \t\n\r[](){}|<>'\","


def extract_email(text: str) -> Optional[str]:
    """
    Extract the first email address found in a block of text.

    Handles standard TLDs, country sub-TLDs (.co.in), new TLDs (.io, .ai,
    .tech), and emails wrapped in brackets or parentheses.

    Args:
        text: Raw text (e.g., a LinkedIn post body).

    Returns:
        The first matched email address (lower-cased), or None if absent.
    """
    if not text:
        return None
    match = _EMAIL_RE.search(text)
    if not match:
        return None
    return match.group(0).strip(_EMAIL_STRIP_CHARS).lower()


def extract_all_emails(text: str) -> List[str]:
    """
    Extract all unique email addresses from a block of text, preserving order.

    Args:
        text: Raw text to search within.

    Returns:
        A deduplicated list of lower-cased email addresses (insertion order).
    """
    if not text:
        return []
    seen: set = set()
    result: List[str] = []
    for match in _EMAIL_RE.finditer(text):
        email = match.group(0).strip(_EMAIL_STRIP_CHARS).lower()
        if email not in seen:
            seen.add(email)
            result.append(email)
    return result


# ---------------------------------------------------------------------------
# Text utilities
# ---------------------------------------------------------------------------

def clean_text(text: str) -> str:
    """
    Normalise whitespace in a block of text.

    Collapses multiple consecutive whitespace characters (spaces, tabs,
    newlines) into a single space and strips leading/trailing whitespace.

    Args:
        text: Raw text, typically from Playwright's ``inner_text()``.

    Returns:
        A single-line, whitespace-normalised string.
    """
    if not text:
        return ""
    return re.sub(r"[ \t\r\n]+", " ", text).strip()


def contains_all_keywords(text: str, keywords: List[str]) -> bool:
    """
    Check whether all given keywords appear (case-insensitively) in the text.

    Args:
        text:     Text to search within.
        keywords: List of keywords/phrases that must ALL be present.

    Returns:
        True if every keyword is found in the text, False otherwise.
    """
    if not text:
        return False
    lowered = text.lower()
    return all(keyword.lower() in lowered for keyword in keywords)


# ---------------------------------------------------------------------------
# Timestamp / date helpers
# ---------------------------------------------------------------------------

def current_timestamp() -> str:
    """Return the current date/time formatted as ``YYYY-MM-DD HH:MM:SS``."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def current_date() -> str:
    """Return the current date formatted as ``YYYY-MM-DD``."""
    return datetime.now().strftime("%Y-%m-%d")


# ---------------------------------------------------------------------------
# File / filesystem helpers
# ---------------------------------------------------------------------------

def safe_filename(text: str, max_length: int = 50) -> str:
    """
    Convert arbitrary text into a filesystem-safe filename fragment.

    Args:
        text:       Source text.
        max_length: Maximum length of the returned string.

    Returns:
        A sanitized string safe for use in file names.
    """
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", text.strip())
    return cleaned[:max_length].strip("_") or "unnamed"


def resume_exists(resume_path: Path) -> bool:
    """Check whether the resume PDF exists at the expected path."""
    return resume_path.is_file() and resume_path.suffix.lower() == ".pdf"
