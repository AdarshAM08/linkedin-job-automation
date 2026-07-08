"""
File management utilities: reading and writing the recruiter CSV file,
and saving timestamped run outputs.
"""

import logging
from pathlib import Path
from typing import List, Dict

import pandas as pd

# ---------------------------------------------------------------------------
# CSV schema — must match RecruiterPost.to_dict() keys exactly
# ---------------------------------------------------------------------------

CSV_COLUMNS = [
    "Recruiter Name",
    "Recruiter Email",
    "Company",
    "Job Title",
    "Location",
    "LinkedIn URL",
    "Keyword Matched",
    "Date Collected",
    "Timestamp",
]

_DEDUP_SUBSET = ["Recruiter Email", "LinkedIn URL"]
_SORT_COLUMN = "Date Collected"


class RecruiterFileManager:
    """Handles persistence of recruiter records to CSV.

    Responsibilities
    ----------------
    - Load existing records from disk (handling missing / empty files).
    - Merge new records, deduplicate, sort newest-first, and save.
    - Write a timestamped per-run snapshot to ``data/output/``.
    """

    def __init__(self, csv_path: Path, output_dir: Path, logger: logging.Logger):
        self.csv_path = csv_path
        self.output_dir = output_dir
        self.logger = logger

    def load_existing_records(self) -> pd.DataFrame:
        """
        Load existing recruiter records from disk.

        Returns an empty :class:`~pandas.DataFrame` with the correct schema
        if the file does not yet exist or is empty.
        Also handles graceful schema migration: columns present in
        ``CSV_COLUMNS`` but absent in the file are filled with
        ``"Not Available"``.
        """
        if self.csv_path.exists():
            try:
                df = pd.read_csv(self.csv_path)
                # Graceful schema migration: fill any new columns
                for col in CSV_COLUMNS:
                    if col not in df.columns:
                        df[col] = "Not Available"
                return df[CSV_COLUMNS]
            except pd.errors.EmptyDataError:
                self.logger.warning("Existing recruiters.csv is empty; starting fresh.")
        return pd.DataFrame(columns=CSV_COLUMNS)

    def save_records(self, records: List[Dict[str, str]], append: bool = True) -> Path:
        """
        Save recruiter records to the main CSV file.

        Args:
            records: List of recruiter dictionaries whose keys match
                     ``CSV_COLUMNS``.
            append:  If ``True``, merge with existing records and drop
                     duplicates keyed on (Email, Post URL). If ``False``,
                     overwrite entirely.

        Returns:
            Path to the saved CSV file.
        """
        new_df = pd.DataFrame(records, columns=CSV_COLUMNS)

        if append:
            existing_df = self.load_existing_records()
            combined = pd.concat([existing_df, new_df], ignore_index=True)
            combined.drop_duplicates(subset=_DEDUP_SUBSET, keep="first", inplace=True)
        else:
            combined = new_df

        # Sort newest-first so the CSV is easy to review at a glance
        if _SORT_COLUMN in combined.columns:
            combined.sort_values(
                by=_SORT_COLUMN,
                ascending=False,
                inplace=True,
                ignore_index=True,
                na_position="last",
            )

        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        combined.to_csv(self.csv_path, index=False)
        self.logger.info(
            f"CSV saved: {len(new_df)} new record(s) → {self.csv_path} "
            f"({len(combined)} total)"
        )
        return self.csv_path

    def save_run_snapshot(self, records: List[Dict[str, str]], run_label: str) -> Path:
        """
        Write a timestamped snapshot of this run's results to ``data/output/``.

        Args:
            records:   List of recruiter record dictionaries.
            run_label: A short label used in the filename (e.g. ``"2026-07-07_23-10-55"``).

        Returns:
            Path to the saved snapshot CSV.
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = self.output_dir / f"recruiters_{run_label}.csv"
        df = pd.DataFrame(records, columns=CSV_COLUMNS)
        df.to_csv(snapshot_path, index=False)
        self.logger.info(f"Run snapshot saved: {snapshot_path}")
        return snapshot_path
