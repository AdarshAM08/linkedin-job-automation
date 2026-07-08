"""
Unit tests for utils/helpers.py.

Run with:  python -m pytest tests/ -v
"""

import sys
from pathlib import Path

# Ensure project root is importable when running tests directly
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.helpers import (
    extract_email,
    extract_all_emails,
    clean_text,
    contains_all_keywords,
    safe_filename,
)


# ---------------------------------------------------------------------------
# extract_email — original tests (unchanged)
# ---------------------------------------------------------------------------

def test_extract_email_found():
    text = "Interested candidates can reach out to jane.doe@example.com directly."
    assert extract_email(text) == "jane.doe@example.com"


def test_extract_email_not_found():
    text = "Please apply through the Easy Apply button on this post."
    assert extract_email(text) is None


def test_contains_all_keywords_true():
    text = "We are hiring a Java Developer for a 6-month Contract position."
    assert contains_all_keywords(text, ["Java Developer", "Contract"]) is True


def test_contains_all_keywords_false():
    text = "We are hiring a Python Developer for a full-time position."
    assert contains_all_keywords(text, ["Java Developer", "Contract"]) is False


def test_safe_filename():
    assert safe_filename("John Doe / Recruiter!") == "John_Doe_Recruiter"


# ---------------------------------------------------------------------------
# extract_email — new tests for improved regex
# ---------------------------------------------------------------------------

def test_extract_email_co_in_tld():
    """Email with .co.in country+sub TLD must be matched in full."""
    text = "Reach me at hr@techcorp.co.in for details."
    result = extract_email(text)
    assert result == "hr@techcorp.co.in"


def test_extract_email_new_tld_io():
    """New generic TLD .io must be supported."""
    text = "Contact us at jobs@startup.io"
    assert extract_email(text) == "jobs@startup.io"


def test_extract_email_new_tld_ai():
    """New generic TLD .ai must be supported."""
    text = "Send CV to talent@company.ai"
    assert extract_email(text) == "talent@company.ai"


def test_extract_email_in_square_brackets():
    """Emails wrapped in square brackets must be stripped of the brackets."""
    text = "Email us at [recruiter@firm.com] or call directly."
    result = extract_email(text)
    assert result == "recruiter@firm.com"


def test_extract_email_after_contact_prefix():
    """Emails after common prefixes like 'contact:' must be found."""
    text = "For applications: contact: apply@bigcorp.com"
    assert extract_email(text) == "apply@bigcorp.com"


# ---------------------------------------------------------------------------
# extract_all_emails
# ---------------------------------------------------------------------------

def test_extract_all_emails_multiple():
    """Multiple emails in the same text should all be returned."""
    text = "Primary: alice@company.com | Backup: bob@agency.co.in"
    results = extract_all_emails(text)
    assert "alice@company.com" in results
    assert "bob@agency.co.in" in results
    assert len(results) == 2


def test_extract_all_emails_deduplication():
    """Duplicate occurrences of the same email must be collapsed to one entry."""
    text = "Email alice@example.com or alice@example.com again."
    results = extract_all_emails(text)
    assert results.count("alice@example.com") == 1


def test_extract_all_emails_empty():
    assert extract_all_emails("") == []
    assert extract_all_emails("No emails here.") == []


# ---------------------------------------------------------------------------
# clean_text
# ---------------------------------------------------------------------------

def test_clean_text_collapses_whitespace():
    raw = "  Hello   \n\n  World  \t"
    assert clean_text(raw) == "Hello World"


def test_clean_text_empty_string():
    assert clean_text("") == ""
    assert clean_text("   ") == ""
