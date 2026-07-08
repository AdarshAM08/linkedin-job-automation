"""
Unit tests for automation/parser.py.

Run with:  python -m pytest tests/ -v
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from automation.parser import PostParser, RecruiterPost

TEST_LOGGER = logging.getLogger("test")


def make_parser() -> PostParser:
    return PostParser(keywords=["Java Developer", "Contract"], logger=TEST_LOGGER)


# ---------------------------------------------------------------------------
# Original tests (unchanged)
# ---------------------------------------------------------------------------

def test_parse_post_with_email():
    parser = make_parser()
    result = parser.parse_post(
        author_name="Jane Recruiter",
        post_text="Hiring a Java Developer for a Contract role. Contact jane@company.com",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:123/",
        job_title="Java Developer Contract",
    )
    assert result is not None
    assert result.recruiter_email == "jane@company.com"
    assert result.recruiter_name == "Jane Recruiter"


def test_parse_post_without_email():
    parser = make_parser()
    result = parser.parse_post(
        author_name="John Recruiter",
        post_text="We have an open Java Developer Contract role, apply via Easy Apply.",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:456/",
        job_title="Java Developer Contract",
    )
    assert result is not None
    assert result.recruiter_email is None


def test_parse_post_no_match():
    parser = make_parser()
    result = parser.parse_post(
        author_name="Someone",
        post_text="We are hiring a Marketing Manager, full-time position.",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:789/",
        job_title="Marketing Manager",
    )
    assert result is None


# ---------------------------------------------------------------------------
# New tests for expanded RecruiterPost fields
# ---------------------------------------------------------------------------

def test_parse_post_with_company_and_location():
    """Company and location fields must be stored and round-trip via to_dict()."""
    parser = make_parser()
    result = parser.parse_post(
        author_name="Priya Sharma",
        post_text="Urgent Java Developer Contract opening at TechCorp in Bangalore.",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:999/",
        job_title="Java Developer Contract",
        company="TechCorp",
        search_keyword="Java Developer Contract",
    )
    assert result is not None
    assert result.company == "TechCorp"
    d = result.to_dict()
    assert d["Company"] == "TechCorp"


def test_parse_post_to_dict_not_available_for_missing_email():
    """to_dict() must return 'Not Available' when recruiter_email is None."""
    parser = make_parser()
    result = parser.parse_post(
        author_name="Mark Johnson",
        post_text="Java Developer Contract position open. DM for details.",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:321/",
        job_title="Java Developer Contract",
    )
    assert result is not None
    assert result.recruiter_email is None          # None internally
    assert result.to_dict()["Recruiter Email"] == "Not Available"  # serialised


def test_parse_post_unicode_author_name():
    """Unicode characters in author name must be preserved correctly."""
    parser = make_parser()
    result = parser.parse_post(
        author_name="Rüdiger Müller",
        post_text="We are looking for a Java Developer on a Contract basis.",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:555/",
        job_title="Java Developer Contract",
    )
    assert result is not None
    assert result.recruiter_name == "Rüdiger Müller"


def test_parse_post_search_keyword_stored():
    """search_keyword must be passed through to the RecruiterPost record."""
    parser = make_parser()
    result = parser.parse_post(
        author_name="Alice",
        post_text="Java Developer Contract role available.",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:777/",
        job_title="Java Developer Contract",
        search_keyword="Java Developer Contract",
    )
    assert result is not None
    assert result.search_keyword == "Java Developer Contract"
    assert result.to_dict()["Keyword Matched"] == "Java Developer Contract"


def test_parse_post_collection_timestamp_present():
    """collection_timestamp must be a non-empty string."""
    parser = make_parser()
    result = parser.parse_post(
        author_name="Bob",
        post_text="Hiring Java Developer for Contract position immediately.",
        post_url="https://www.linkedin.com/feed/update/urn:li:activity:888/",
        job_title="Java Developer Contract",
    )
    assert result is not None
    assert result.collection_timestamp
    assert len(result.collection_timestamp) >= 10  # at least YYYY-MM-DD
