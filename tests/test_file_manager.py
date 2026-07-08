"""
Unit tests for utils/file_manager.py.

Run with:  python -m pytest tests/ -v
"""

import logging
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from utils.file_manager import RecruiterFileManager, CSV_COLUMNS

TEST_LOGGER = logging.getLogger("test")


def _sample_record(
    name="Jane Doe",
    email="jane@example.com",
    company="TechCorp",
    job_title="Java Developer Contract",
    location="Remote",
    url="https://www.linkedin.com/feed/update/urn:li:activity:111/",
    date="2026-07-07",
    keyword="Java Developer Contract",
    timestamp="2026-07-07 23:00:00",
) -> dict:
    return {
        "Recruiter Name": name,
        "Recruiter Email": email,
        "Company": company,
        "Job Title": job_title,
        "Location": location,
        "LinkedIn URL": url,
        "Keyword Matched": keyword,
        "Date Collected": date,
        "Timestamp": timestamp,
    }


@pytest.fixture
def tmp_manager(tmp_path):
    """Provide a RecruiterFileManager backed by a temporary directory."""
    csv_path = tmp_path / "recruiters.csv"
    output_dir = tmp_path / "output"
    return RecruiterFileManager(csv_path=csv_path, output_dir=output_dir, logger=TEST_LOGGER)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

def test_save_records_creates_csv(tmp_manager, tmp_path):
    """save_records() must create the CSV with the correct columns."""
    records = [_sample_record()]
    tmp_manager.save_records(records, append=False)

    assert tmp_manager.csv_path.exists()
    df = pd.read_csv(tmp_manager.csv_path)
    assert list(df.columns) == CSV_COLUMNS
    assert len(df) == 1
    assert df.iloc[0]["Recruiter Name"] == "Jane Doe"


def test_save_records_appends_and_deduplicates(tmp_manager):
    """Second save with same Email+URL must not create a duplicate row."""
    rec = _sample_record()
    tmp_manager.save_records([rec], append=False)
    tmp_manager.save_records([rec], append=True)  # same record again

    df = pd.read_csv(tmp_manager.csv_path)
    assert len(df) == 1, "Duplicate record should have been removed"


def test_save_records_sorted_newest_first(tmp_manager):
    """Records should be sorted by Date descending (newest first)."""
    older = _sample_record(name="Old Guy", date="2026-06-01",
                           url="https://linkedin.com/feed/update/urn:li:activity:001/")
    newer = _sample_record(name="New Guy", date="2026-07-07",
                           url="https://linkedin.com/feed/update/urn:li:activity:002/")
    tmp_manager.save_records([older, newer], append=False)

    df = pd.read_csv(tmp_manager.csv_path)
    assert df.iloc[0]["Recruiter Name"] == "New Guy", "Newest record should be first"


def test_save_run_snapshot(tmp_manager):
    """save_run_snapshot() must write a correctly-named file with expected content."""
    records = [_sample_record()]
    snapshot = tmp_manager.save_run_snapshot(records, run_label="2026-07-07_23-00-00")

    assert snapshot.exists()
    assert "2026-07-07_23-00-00" in snapshot.name
    df = pd.read_csv(snapshot)
    assert len(df) == 1


def test_load_empty_csv_returns_empty_dataframe(tmp_manager):
    """load_existing_records() on a missing file must return an empty DataFrame."""
    df = tmp_manager.load_existing_records()
    assert isinstance(df, pd.DataFrame)
    assert len(df) == 0
    assert list(df.columns) == CSV_COLUMNS
