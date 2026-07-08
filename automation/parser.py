"""
Parsing logic for extracting recruiter information from LinkedIn post content.

This module works on plain text/HTML already retrieved by the browser
automation layer - it performs no network or browser actions itself, which
keeps it easily unit-testable.
"""

import logging
import re
import string
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from utils.helpers import extract_email, contains_all_keywords, current_date, current_timestamp

# ---------------------------------------------------------------------------
# Keyword lists for advanced matching and hiring detection
# ---------------------------------------------------------------------------

_HIRING_KEYWORDS = {
    "hiring", "we re hiring", "immediate joiners", "opportunity",
    "vacancy", "apply", "send resume", "share resume", "recruiter",
    "position", "opening", "contract", "c2h", "w2", "1099", "freelance",
    "job opening"
}

_EXCLUSION_KEYWORDS = {
    "blogs", "articles", "tutorials", "product announcements", "marketing posts"
}

_KEYWORD_SYNONYMS: Dict[str, List[str]] = {
    # ── Java role synonyms ────────────────────────────────────────────────
    "java developer": [
        "java developer",
        "java dev",
        "java engineer",
        "java programmer",
        "java architect",
        "java consultant",
        "java contractor",
        "java specialist",
        "java full stack",
        "java fullstack",
        "full stack developer java",
        "java backend",
        "backend java",
        "java technologist",
        "java developer contract",
        "sr java",
        "senior java",
        "java se",
        "java ee",
        "spring boot developer",
        "java microservices",
        "java api developer",
        "java rest developer",
        "java software engineer",
    ],
    # ── Contract / engagement-type synonyms ──────────────────────────────
    "contract": [
        "contract",
        "c2c",
        "w2",
        "1099",
        "freelance",
        "consultant",
        "consulting",
        "contract role",
        "contract position",
        "contract basis",
        "contract opportunity",
        "corp to corp",
        "corporation to corporation",
        "independent contractor",
        "right to represent",
        "r2r",
        "contract to hire",
        "c2h",
        "6 month",
        "12 month",
        "3 month",
        "hourly rate",
        "per hour",
        "short term",
    ],
}


def clean_for_matching(text: str) -> str:
    """
    Lowercases, removes punctuation (replacing with spaces), and collapses 
    multiple spaces into a single space.
    """
    text = text.lower()
    text = text.translate(str.maketrans(string.punctuation, ' ' * len(string.punctuation)))
    return re.sub(r'\s+', ' ', text).strip()


def _match_keyword(keyword: str, cleaned_text: str) -> Tuple[bool, str]:
    """
    Check if *keyword* or any of its synonyms appears in *cleaned_text*.
    """
    kw_cleaned = clean_for_matching(keyword)

    if kw_cleaned in cleaned_text:
        return True, kw_cleaned

    for synonym in _KEYWORD_SYNONYMS.get(keyword.lower(), []):
        syn_cleaned = clean_for_matching(synonym)
        if syn_cleaned in cleaned_text:
            return True, syn_cleaned

    return False, ""


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------

@dataclass
class RecruiterPost:
    """Represents a single matching LinkedIn post with extracted recruiter details."""

    recruiter_name: str
    recruiter_email: Optional[str]
    company: str
    job_title: str
    location: str
    post_url: str
    date: str
    search_keyword: str
    collection_timestamp: str

    def to_dict(self) -> dict:
        """Serialise this record to a flat dictionary matching ``CSV_COLUMNS``."""
        return {
            "Recruiter Name": self.recruiter_name,
            "Recruiter Email": self.recruiter_email or "Not Available",
            "Company": self.company or "Not Available",
            "Job Title": self.job_title,
            "Location": self.location or "Not Available",
            "LinkedIn URL": self.post_url,
            "Keyword Matched": self.search_keyword,
            "Date Collected": self.date,
            "Timestamp": self.collection_timestamp,
        }


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


class PostParser:
    """Parses raw post data into structured :class:`RecruiterPost` records."""

    def __init__(self, keywords: List[str], logger: logging.Logger):
        self.keywords = keywords
        self.logger = logger

    # ------------------------------------------------------------------
    # Keyword matching
    # ------------------------------------------------------------------

    def get_match_report(self, post_text: str) -> Dict[str, Dict]:
        """
        Return a per-keyword match report (for diagnostic logging).
        """
        if not post_text:
            return {kw: {"matched": False, "via": None} for kw in self.keywords}

        cleaned_text = clean_for_matching(post_text)
        report: Dict[str, Dict] = {}
        for kw in self.keywords:
            matched, via = _match_keyword(kw, cleaned_text)
            report[kw] = {"matched": matched, "via": via if matched else None}
        return report

    def check_hiring_and_exclusions(self, cleaned_text: str) -> Tuple[bool, str]:
        """
        Returns (is_valid, reason).
        Checks if it contains a hiring keyword and does NOT contain an exclusion keyword.
        """
        has_hiring = False
        for hk in _HIRING_KEYWORDS:
            if clean_for_matching(hk) in cleaned_text:
                has_hiring = True
                break
                
        if not has_hiring:
            return False, "No hiring keywords detected (e.g. 'hiring', 'vacancy', 'contract')."

        for ex in _EXCLUSION_KEYWORDS:
            if clean_for_matching(ex) in cleaned_text:
                return False, f"Exclusion keyword detected: '{ex}'."

        return True, ""

    # ------------------------------------------------------------------
    # Main parsing entry-point
    # ------------------------------------------------------------------

    def parse_post(
        self,
        author_name: str,
        post_text: str,
        post_url: str,
        job_title: str,
        company: str = "",
        location: str = "",
        post_date: str = "",
        search_keyword: str = "",
    ) -> Optional[RecruiterPost]:
        """
        Convert raw post data into a :class:`RecruiterPost` if it matches.
        """
        cleaned_text = clean_for_matching(post_text)
        
        # Check hiring logic
        is_valid_hiring, reason = self.check_hiring_and_exclusions(cleaned_text)
        if not is_valid_hiring:
            self.logger.info(f"  [PARSER] REJECT — {reason} | url={post_url}")
            return None

        # Check keyword logic
        report = self.get_match_report(post_text)
        all_matched = all(v["matched"] for v in report.values())
        if not all_matched:
            missing = [kw for kw, v in report.items() if not v["matched"]]
            self.logger.info(
                f"  [PARSER] REJECT — missing keywords {missing} | url={post_url}"
            )
            return None

        email = extract_email(post_text)
        if email:
            self.logger.info(f"  [PARSER] Email extracted: {email}")
        else:
            self.logger.debug(f"  [PARSER] No email in post — keeping record: {post_url}")

        return RecruiterPost(
            recruiter_name=author_name or "Unknown",
            recruiter_email=email,               # None when not present
            company=company,
            job_title=job_title,
            location=location,
            post_url=post_url,
            date=post_date or current_date(),
            search_keyword=search_keyword or " ".join(self.keywords),
            collection_timestamp=current_timestamp(),
        )
