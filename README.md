# LinkedIn Job Automation

A professional Python automation project that searches LinkedIn for recent **Java Developer Contract** posts, extracts recruiter contact details, saves them to a structured CSV file, and helps draft a personalised application email in Gmail with your resume attached.

> **Important — Ethical use notice**
> This project uses **browser automation only** (Playwright), driving the official LinkedIn and Gmail websites exactly as a human would. It does **not** use any unofficial/private APIs, and it does **not** attempt to bypass CAPTCHAs, MFA, or any other security checks. If LinkedIn or Google requires manual verification, the script gracefully pauses and waits for you to complete it in the visible browser window. Use responsibly and in accordance with [LinkedIn's User Agreement](https://www.linkedin.com/legal/user-agreement).

---

## Features

| Feature | Detail |
|---------|--------|
| **Secure credential loading** | Credentials read securely from `.env` |
| **LinkedIn login** | Full login with CAPTCHA/MFA pause-and-wait support |
| **Search filtering** | URL bakes in `sortBy=date_posted` + time-range filter |
| **Posts filter tab** | Automatically clicks the "Posts" tab for clean results |
| **Adaptive scrolling** | Scrolls intelligently until target post count is reached |
| **Rich extraction** | Name, Email, Company, Job Title, LinkedIn URL, Date, Keyword |
| **Email detection** | Robust regex covers modern domains (`.com`, `.co.in`, `.io`, `.ai`, etc.) |
| **CSV Generation** | Deduplicated, sorted newest-first, with timestamps |
| **Gmail integration** | Login, Compose, Attach resume, Manual review or Auto-send |
| **Failure diagnostics** | HTML dumps, structured logging, and robust state recovery |
| **Logging Architecture**| Standardised logs with START, SUCCESS, FAILURE, duration, and URL tracking |
| **Comprehensive Tests** | 28 unit tests covering parsing, CSV schemas, and helpers |

---

## Architecture & Folder Structure

The project follows a **modular, single-responsibility architecture**.

```
linkedin-job-automation/
├── main.py                    ← Entry point; orchestrates the full workflow
├── requirements.txt
├── .env / .env.example
├── .gitignore
│
├── config/
│   └── settings.py            ← Centralized typed config (loaded from .env)
│
├── automation/
│   ├── browser.py             ← Playwright browser lifecycle (context-manager)
│   ├── linkedin.py            ← Login + search + extraction
│   ├── gmail.py               ← Login + compose + attach + send
│   └── parser.py              ← Keyword matching + email extraction (pure Python)
│
├── utils/
│   ├── logger.py              ← Standardized stage logger + rotating file output
│   ├── helpers.py             ← Regex, text utilities, date helpers
│   └── file_manager.py        ← CSV read/write/dedup/sort (pandas)
│
├── data/
│   ├── recruiters.csv         ← Master CSV (deduplicated, sorted newest-first)
│   └── output/                ← Timestamped per-run snapshots
│
├── resume/
│   └── resume.pdf             ← Your resume (replace with the real file)
│
├── logs/
│   └── automation.log         ← Rotating log file (DEBUG level)
│
├── screenshots/               ← Auto-saved at every key step
│
└── tests/
    ├── test_helpers.py        
    ├── test_parser.py         
    └── test_file_manager.py   
```

---

## Execution Flow

1. `main.py` initializes the `BrowserManager`.
2. **LinkedIn Stage**:
   - `LinkedInAutomation` logs into LinkedIn.
   - Executes search using parameters from `config/settings.py`.
   - Scrolls to load required posts and delegates DOM fragments to `PostParser`.
   - `PostParser` uses `_KEYWORD_SYNONYMS` to validate posts and extract emails.
3. **Data Pipeline**:
   - Matches are passed to `RecruiterFileManager`.
   - Data is merged into `data/recruiters.csv`, deduplicated by Email + LinkedIn URL, and sorted.
4. **Gmail Stage**:
   - If emails were found, `GmailAutomation` opens Gmail.
   - (Optional) If `MANUAL_GMAIL_LOGIN=true`, pauses for manual user login.
   - Composes an email, attaches `resume/resume.pdf`.
   - Pauses for review (or auto-sends if configured).

---

## Installation & Requirements

**Requirements**:
- Windows 11 / macOS / Linux
- Python 3.10+
- Playwright 1.45+
- Chromium (installed via playwright)

**Setup**:
```bash
# 1. Create a virtual environment
python -m venv venv
source venv/bin/activate  # (or venv\Scripts\activate on Windows)

# 2. Install dependencies
pip install -r requirements.txt

# 3. Install Playwright browsers
playwright install chromium

# 4. Configure environment variables
cp .env.example .env
```

Open `.env` and fill in your LinkedIn credentials and desired keywords.

---

## Running the Project

```bash
python main.py
```

### Configuration Options (`.env`)

| Variable | Description |
|----------|-------------|
| `HEADLESS` | Set to `true` to run without a visible browser. |
| `AUTO_SEND_EMAIL` | **Crucial Setting**: Set to `false` to safely create Gmail Drafts for manual review. Set to `true` to instantly and automatically send emails directly to recruiters via the Gmail API. |
| `SEARCH_KEYWORDS` | Comma-separated list (e.g., `Java Developer,Contract`). |

---

## Outputs & Artifacts

- **Master CSV**: `data/recruiters.csv`
- **Snapshots**: Timestamped CSV files in `data/output/`
- **Logs**: Detailed execution state in `logs/automation.log`
- **Screenshots**: Visual proof of execution stored in `screenshots/` (LinkedIn only)

### CSV Example

| Recruiter Name | Email | Company | Job Title | LinkedIn URL | Date | Keyword | Collected Timestamp |
|----------------|-------|---------|-----------|--------------|------|---------|---------------------|
| John Doe | j.doe@techcorp.com | TechCorp | Java Developer | https://linkedin.com/... | 2026-07-08 | Java Developer Contract | 2026-07-08 14:00:00 |

---

## Gmail API Setup (OAuth 2.0)

To securely construct drafts and send emails, this project uses the official Google Gmail API. 

### Step 1: Obtain `credentials.json`
1. Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (or select an existing one).
3. In the search bar, type **Gmail API** and click **Enable**.
4. Go to **APIs & Services > OAuth consent screen**. 
   - Choose **External** and click Create.
   - Fill in the required fields (App Name, User Support Email, Developer Contact).
   - Under **Scopes**, click Add or Remove Scopes and add `https://www.googleapis.com/auth/gmail.modify`.
   - Add your own email address as a **Test User** and save.
5. Go to **Credentials**, click **Create Credentials**, and select **OAuth client ID**.
6. Set the Application Type to **Desktop app** and click Create.
7. Click **Download JSON** on the confirmation screen.
8. Rename the downloaded file exactly to `credentials.json` and move it into the root directory of this project (`linkedin-job-automation/credentials.json`).

### Step 2: Authorize the Application
Run the included helper script to generate your OAuth token:
```bash
python setup_gmail.py
```
- This will check for your `credentials.json`.
- It will open your web browser automatically.
- Log in to the Google account you wish to send emails from and grant permissions.
- The script will save a `token.json` file in your root folder.

You are now fully authorized! You can run `python main.py` and it will use this token seamlessly in the background.

*Note on OAuth: `credentials.json` acts as the public identification for your script to Google. The `token.json` file is the actual private session key generated after you approve the login in your browser. Never share `token.json` with anyone.*

### LinkedIn SDUI Changes
LinkedIn frequently deploys Server-Driven UI (SDUI) updates, which can break CSS selectors. The `_POST_CONTAINER_SELECTORS` uses robust ARIA roles (`div[role='listitem']`) and fallback chains to mitigate this, but sudden 0-post results may require an update to `automation/linkedin.py`.

---

## Future Improvements

1. **Database Backend**: Migrate from Pandas/CSV to SQLite or PostgreSQL for robust concurrent processing.
2. **Cron Scheduling**: Deploy the script to a cloud instance (e.g., AWS EC2) via `APScheduler`.

---

## License

Provided as-is for educational and demonstration purposes.
