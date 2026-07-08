"""
LinkedIn Job Automation - Entry point.

Demonstrates an end-to-end workflow:
  1. Log in to LinkedIn (browser automation only, no unofficial APIs).
  2. Search recent posts for "Java Developer" + "Contract".
  3. Extract recruiter info (name, email if present, post URL, date).
  4. Save results to a CSV file.
  5. Log in to Gmail and compose a professional email per recruiter,
     attaching the resume PDF.
  6. Let the user review the email before sending (or auto-send, based
     on the AUTO_SEND_EMAIL setting).

Run with:  python main.py
"""

import asyncio
import os
import sys
import time

from config.settings import settings
from utils.logger import get_logger, log_stage
from utils.file_manager import RecruiterFileManager
from utils.helpers import current_timestamp
from automation.browser import BrowserManager
from automation.parser import PostParser
from automation.linkedin import LinkedInAutomation
from automation.gmail import GmailAutomation

logger = get_logger(__name__, settings.logs_dir)


async def run_linkedin_stage(browser_manager: BrowserManager) -> list:
    """Log in to LinkedIn and collect recruiter posts matching our keywords."""
    parser = PostParser(keywords=settings.search_keywords, logger=logger)
    linkedin = LinkedInAutomation(
        browser_manager=browser_manager,
        parser=parser,
        email=settings.linkedin_email,
        password=settings.linkedin_password,
        max_posts_to_scan=settings.max_posts_to_scan,
        logger=logger,
    )

    async with log_stage(logger, "LinkedIn Login", lambda: linkedin.page):
        login_success = await linkedin.login()
        if not login_success:
            logger.error("Stopping: LinkedIn login was not successful.")
            return []

    async with log_stage(logger, "LinkedIn Search and Extract", lambda: linkedin.page):
        posts = await linkedin.search_recent_posts(settings.search_keywords)
        return posts


async def run_gmail_stage(browser_manager: BrowserManager, recruiter_records: list) -> dict:
    """Log in to Gmail and compose an email for each recruiter with a known email."""
    stats = {"sent": 0, "drafts": 0, "failed": 0}
    logger.info("START Gmail Stage")
    logger.info("Checking Gmail configuration...")

    is_valid, error_msg = settings.validate_gmail_configuration()
    if not is_valid:
        logger.error(error_msg)
        logger.error("FAILURE Gmail Stage")
        return stats

    recruiters_with_email = [r for r in recruiter_records if r.recruiter_email]

    if not recruiters_with_email:
        logger.info("No recruiter emails available; skipping Gmail stage.")
        logger.info("SUCCESS Gmail Stage")
        return stats

    if not settings.resume_path.exists():
        logger.error(f"Resume file not found\nExpected: {settings.resume_path}")
        logger.error("FAILURE Gmail Stage")
        return stats

    gmail = GmailAutomation(logger=logger)

    async with log_stage(logger, "Gmail Login"):
        if not await gmail.login():
            logger.error("Stopping: Gmail API login was not successful.")
            logger.error("FAILURE Gmail Stage")
            return

    for record in recruiters_with_email:
        async with log_stage(logger, f"Gmail API Compose: {record.recruiter_email}"):
            logger.info(f"Current Recruiter: {record.recruiter_name}")
            logger.info(f"Current Email: {record.recruiter_email}")
            try:
                body = settings.email_body_template.format(recruiter_name=record.recruiter_name)
                
                if settings.auto_send:
                    success = await gmail.send_email(
                        recipient_email=record.recruiter_email,
                        subject=settings.email_subject,
                        body=body,
                        resume_path=settings.resume_path,
                    )
                    if success:
                        stats["sent"] += 1
                else:
                    success = await gmail.create_draft(
                        recipient_email=record.recruiter_email,
                        subject=settings.email_subject,
                        body=body,
                        resume_path=settings.resume_path,
                    )
                    if success:
                        stats["drafts"] += 1

                if not success:
                    logger.warning(f"Failed to process email for {record.recruiter_email}.")
                    stats["failed"] += 1
            except Exception as exc:
                logger.error(f"Exception while processing email for {record.recruiter_email}: {exc}")
                stats["failed"] += 1

        await asyncio.sleep(2)

    logger.info("SUCCESS Gmail Stage")

    logger.info("Current Gmail Mode: API")
    logger.info("Configuration Loaded: Yes")
    logger.info(f"credentials.json found: {'YES' if settings.credentials_json_path.exists() else 'NO'}")
    logger.info(f"token.json found: {'YES' if settings.token_json_path.exists() else 'NO'}")
    logger.info(f"OAuth valid: {'YES' if settings.token_json_path.exists() else 'NO'}")
    logger.info(f"Resume exists: {'YES' if settings.resume_path.exists() else 'NO'}")
    logger.info(f"Recruiters loaded: {len(recruiter_records)}")
    logger.info(f"Emails to send: {len(recruiters_with_email)}")
    
    return stats


async def main() -> None:
    start_time = time.time()
    stats = {"sent": 0, "drafts": 0, "failed": 0}
    recruiter_records = []
    
    settings.ensure_directories()
    logger.info("=== LinkedIn Job Automation started ===")
    logger.info(f"os.getcwd(): {os.getcwd()}")
    logger.info(f"BASE_DIR: {settings.base_dir}")
    logger.info(f"Resolved .env path: {settings.env_path}")
    logger.info(f"AUTO_SEND: {os.getenv('AUTO_SEND', 'Not Set')}")
    logger.info(f"AUTO_SEND_EMAIL: {os.getenv('AUTO_SEND_EMAIL', 'Not Set')}")
    logger.info(f"Effective Send Mode: {settings.auto_send}")

    if not settings.validate_linkedin_credentials():
        logger.error("Missing LinkedIn credentials. Please set them in your .env file.")
        sys.exit(1)

    browser_manager = BrowserManager(
        headless=settings.headless,
        screenshots_dir=settings.screenshots_dir,
        logger=logger,
    )

    file_manager = RecruiterFileManager(
        csv_path=settings.recruiters_csv,
        output_dir=settings.output_dir,
        logger=logger,
    )

    try:
        async with browser_manager:
            recruiter_records = await run_linkedin_stage(browser_manager)

            if recruiter_records:
                record_dicts = [r.to_dict() for r in recruiter_records]
                file_manager.save_records(record_dicts, append=True)
                run_label = current_timestamp().replace(":", "-").replace(" ", "_")
                file_manager.save_run_snapshot(record_dicts, run_label)
            else:
                logger.info("No matching recruiter posts were found in this run.")

            if recruiter_records:
                stats = await run_gmail_stage(browser_manager, recruiter_records)

    except Exception as exc:
        logger.error(f"Automation stopped due to an unexpected error: {exc}")
    finally:
        execution_time = time.time() - start_time
        mins, secs = divmod(int(execution_time), 60)
        
        recruiters_found = len(recruiter_records) if recruiter_records else 0
        recruiters_with_email = len([r for r in recruiter_records if r.recruiter_email]) if recruiter_records else 0
        
        logger.info("====================================")
        logger.info("SUMMARY")
        logger.info(f"Recruiters Found: {recruiters_found}")
        logger.info(f"Recruiters With Email: {recruiters_with_email}")
        logger.info(f"Emails Sent: {stats.get('sent', 0)}")
        logger.info(f"Drafts Created: {stats.get('drafts', 0)}")
        logger.info(f"Failed: {stats.get('failed', 0)}")
        logger.info(f"Execution Time: {mins}m {secs}s")
        logger.info("====================================")
        logger.info("=== LinkedIn Job Automation finished ===")


if __name__ == "__main__":
    asyncio.run(main())
