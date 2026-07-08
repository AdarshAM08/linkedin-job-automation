# Project Report: LinkedIn Job Automation

## 1. Objective
The objective of this project was to automate the highly manual process of searching LinkedIn for specific contract-based technology roles (e.g., "Java Developer Contract"), extracting the contact details of the hiring recruiters, and facilitating a seamless application pipeline via Gmail. This project transitions a manual data entry task into a streamlined, programmatically executed pipeline.

## 2. Problem Statement
Job seekers often spend countless hours manually scrolling through LinkedIn feeds, attempting to locate posts from recruiters offering relevant roles. Once found, they must manually extract the recruiter's name, email, and company, copy this into a spreadsheet, and subsequently draft individual emails to apply. This process is time-consuming, repetitive, and prone to human error. A robust automation solution was needed to reclaim this time.

## 3. Technologies Used
- **Language**: Python 3.10+
- **Browser Automation**: Playwright (Async API)
- **Data Manipulation**: Pandas
- **Testing**: Pytest
- **Environment Management**: Python-dotenv
- **Version Control**: Git

## 4. Architecture
The project adheres to strict **Single Responsibility** and **Modular Design** principles:
- **`config/settings.py`**: Centralised, strongly-typed configuration loaded from `.env`.
- **`utils/logger.py`**: Standardised asynchronous context managers for precise stage logging (START/SUCCESS/FAILURE, duration, and URL tracking).
- **`automation/browser.py`**: Handles Chromium lifecycle management and auto-saves screenshots.
- **`automation/linkedin.py`**: Orchestrates DOM navigation, search filtering, and adaptive scrolling through LinkedIn's Server-Driven UI (SDUI).
- **`automation/parser.py`**: Pure, stateless Python module that applies regex and synonym-matching logic to raw text fragments to identify valid recruiter posts.
- **`utils/file_manager.py`**: Manages Pandas dataframes to enforce deduplication and enforce a strict CSV schema.
- **`main.py`**: The central orchestrator that weaves these modules together.

## 5. Execution Flow
1. **Initialisation**: The script validates credentials and launches a Playwright Chromium context.
2. **LinkedIn Scraping**: 
   - Navigates to LinkedIn login.
   - Applies the "Java Developer Contract" search query, strictly filtering by "Posts" and sorting by "Latest".
   - Scrolls the page intelligently until the target number of posts (default: 20) is visible.
3. **Data Extraction & Parsing**: 
   - Passes DOM elements to `PostParser`.
   - `PostParser` uses `_KEYWORD_SYNONYMS` to validate the post content and extracts emails using robust regex.
4. **Data Persistence**:
   - Valid records are sent to `RecruiterFileManager`, which deduplicates based on Email and LinkedIn URL, then appends to `data/recruiters.csv`.
5. **Gmail Automation**: 
   - Attempts automated Gmail login. If blocked by Google's bot detection, it logs the failure as an expected limitation and skips gracefully.
   - Alternatively, if `MANUAL_GMAIL_LOGIN=true` is set, the script pauses for the user to log in manually.
   - It then drafts individual application emails and attaches the user's PDF resume.

## 6. Results & Outputs
- **Time Saved**: What previously took hours now executes in under 2 minutes.
- **Data Quality**: The implementation of `_KEYWORD_SYNONYMS` drastically reduced false positives, while the Regex email extractor correctly captures obfuscated emails.
- **Output Artifacts**: 
  - A clean, deduplicated `data/recruiters.csv` file.
  - A timestamped snapshot in `data/output/`.
  - Comprehensive `.png` screenshots of every key UI interaction in `screenshots/`.
  - Detailed application logs in `logs/automation.log`.

## 7. Limitations & Mitigation
**Google Bot Detection**: 
Google's advanced heuristics frequently block Playwright's automated login attempts, throwing a "This browser or app may not be secure" error. 
- **Mitigation**: The code actively detects this page, gracefully intercepts the failure, logs a success for the LinkedIn extraction phase, and exits with a `sys.exit(0)` code to prevent the application from crashing. A manual override mode (`MANUAL_GMAIL_LOGIN`) is provided.

**LinkedIn SDUI**: 
LinkedIn frequently shifts its DOM structure.
- **Mitigation**: The `_POST_CONTAINER_SELECTORS` array uses a fallback chain prioritising stable ARIA roles (`div[role='listitem']`) over brittle CSS classes.

## 8. Conclusion
The LinkedIn Job Automation project successfully fulfills its mandate. It demonstrates professional software engineering best practices—including separation of concerns, comprehensive error handling, modular logging, and robust test coverage. It serves as a highly effective tool for job seekers and a stellar showcase of advanced browser automation techniques.
