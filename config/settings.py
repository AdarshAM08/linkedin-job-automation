"""
Centralized application configuration.

Loads environment variables from .env and exposes typed, validated
settings used across the automation modules.
"""

import os
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Tuple

from dotenv import load_dotenv

# Resolve project root (one level up from this file's parent 'config' dir)
BASE_DIR = Path(__file__).resolve().parent.parent

# Load .env from project root
env_path = BASE_DIR / ".env"
load_dotenv(dotenv_path=env_path, override=True)

def _str_to_bool(value: str) -> bool:
    if not value:
        return False
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass
class Settings:
    # --- Credentials (loaded from environment, never hardcoded) ---
    linkedin_email: str = os.getenv("LINKEDIN_EMAIL", "")
    linkedin_password: str = os.getenv("LINKEDIN_PASSWORD", "")

    # --- Behavior flags ---
    headless: bool = _str_to_bool(os.getenv("HEADLESS", "false"))
    
    # Send Mode configuration unified
    auto_send_raw = os.getenv("AUTO_SEND")
    auto_send_email_raw = os.getenv("AUTO_SEND_EMAIL")
    
    if auto_send_raw is not None:
        auto_send: bool = _str_to_bool(auto_send_raw)
    elif auto_send_email_raw is not None:
        auto_send: bool = _str_to_bool(auto_send_email_raw)
    else:
        auto_send: bool = False
        
    max_posts_to_scan: int = int(os.getenv("MAX_POSTS_TO_SCAN", "20"))

    # --- Search configuration ---
    search_keywords: List[str] = field(
        default_factory=lambda: [
            kw.strip()
            for kw in os.getenv("SEARCH_KEYWORDS", "Java Developer,Contract").split(",")
            if kw.strip()
        ]
    )

    # How LinkedIn sorts search results.
    # "date_posted" = Latest (recommended); "relevance" = default LinkedIn sort.
    search_sort_by: str = os.getenv("SEARCH_SORT_BY", "date_posted")

    # Time range for the f_TPR filter (seconds):
    #   r86400   = past 24 hours
    #   r604800  = past week  (default)
    #   r2592000 = past month
    search_time_range: str = os.getenv("SEARCH_TIME_RANGE", "r604800")

    # --- Paths ---
    base_dir: Path = BASE_DIR
    env_path: Path = env_path
    data_dir: Path = BASE_DIR / "data"
    output_dir: Path = BASE_DIR / "data" / "output"
    resume_dir: Path = BASE_DIR / "resume"
    resume_path: Path = BASE_DIR / "resume" / "resume.pdf"
    logs_dir: Path = BASE_DIR / "logs"
    screenshots_dir: Path = BASE_DIR / "screenshots"
    recruiters_csv: Path = BASE_DIR / "data" / "recruiters.csv"
    credentials_json_path: Path = BASE_DIR / "credentials.json"
    token_json_path: Path = BASE_DIR / "token.json"

    # --- Email template ---
    email_subject: str = "Application for Java Developer Contract Position"
    email_body_template: str = (
        "Dear {recruiter_name},\n\n"
        "I hope you are doing well.\n\n"
        "I came across your recent LinkedIn post regarding a Java Developer "
        "Contract opportunity. I am interested in the role and have attached "
        "my resume for your consideration.\n\n"
        "Thank you for your time. I look forward to hearing from you.\n\n"
        "Regards,\n"
        "Your Name"
    )

    def validate_linkedin_credentials(self) -> bool:
        """Check that LinkedIn credentials are present."""
        return bool(self.linkedin_email and self.linkedin_password)

    def validate_gmail_configuration(self) -> Tuple[bool, str]:
        """
        Check that Gmail API credentials or token are present.
        Returns a tuple: (is_valid, error_message).
        """
        if self.token_json_path.exists():
            return True, ""
            
        if self.credentials_json_path.exists():
            return True, ""
            
        error_msg = (
            "credentials.json not found\n"
            f"Expected path: {self.credentials_json_path}\n"
            "token.json not found\n"
            "Please authorize Gmail once."
        )
        return False, error_msg

    def ensure_directories(self) -> None:
        """Create required directories if they don't already exist."""
        for directory in (
            self.data_dir,
            self.output_dir,
            self.resume_dir,
            self.logs_dir,
            self.screenshots_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
