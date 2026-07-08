"""
Gmail automation: login, construct MIME emails, attach resume,
and either create a draft or send automatically via the official Gmail API.
"""

import asyncio
import base64
import logging
import mimetypes
from email.message import EmailMessage
from pathlib import Path
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config.settings import settings

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


class GmailAutomation:
    """Encapsulates Gmail API OAuth authentication and email creation."""

    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.service = None

    async def login(self) -> bool:
        """Authenticate via OAuth 2.0 and build the Gmail API service."""
        creds = None

        self.logger.info("Checking token.json...")
        if settings.token_json_path.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(settings.token_json_path), SCOPES)
            except Exception as e:
                self.logger.warning(f"Failed to load existing token: {e}")

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                self.logger.info("Refreshing expired token...")
                try:
                    creds.refresh(Request())
                except Exception as e:
                    self.logger.error(f"Failed to refresh token: {e}")
                    creds = None
            
            if not creds:
                self.logger.info("Checking credentials.json...")
                if not settings.credentials_json_path.exists():
                    self.logger.error(f"Missing {settings.credentials_json_path.name}. Please download it from Google Cloud Console.")
                    return False
                
                self.logger.info("Opening authorization browser...")
                try:
                    flow = InstalledAppFlow.from_client_secrets_file(
                        str(settings.credentials_json_path), SCOPES
                    )
                    creds = flow.run_local_server(port=0)
                except Exception as e:
                    self.logger.error(f"OAuth flow failed: {e}")
                    return False

            with open(settings.token_json_path, "w") as token_file:
                token_file.write(creds.to_json())
                self.logger.info("Saved new token.json.")

        self.logger.info("OAuth Authorized")
        self.logger.info("Creating Gmail service...")
        try:
            self.service = build("gmail", "v1", credentials=creds)
            return True
        except Exception as e:
            self.logger.error(f"Failed to build Gmail service: {e}")
            return False

    def _create_message(
        self, recipient_email: str, subject: str, body: str, resume_path: Path
    ) -> dict:
        """Constructs a base64-encoded MIME message with attachment."""
        self.logger.info("Creating MIME Message...")
        message = EmailMessage()
        message["To"] = recipient_email
        message["Subject"] = subject
        message.set_content(body)

        if resume_path.is_file():
            self.logger.info("Attaching Resume...")
            content_type, encoding = mimetypes.guess_type(str(resume_path))
            if content_type is None or encoding is not None:
                content_type = "application/octet-stream"
            main_type, sub_type = content_type.split("/", 1)
            
            with open(resume_path, "rb") as fp:
                attachment_data = fp.read()
                
            message.add_attachment(
                attachment_data,
                maintype=main_type,
                subtype=sub_type,
                filename=resume_path.name
            )
        else:
            self.logger.warning(f"Attachment not found: {resume_path}")

        encoded_message = base64.urlsafe_b64encode(message.as_bytes()).decode()
        return {"raw": encoded_message}

    async def create_draft(
        self, recipient_email: str, subject: str, body: str, resume_path: Path
    ) -> bool:
        """Creates a Draft email in the user's Gmail account."""
        if not self.service:
            self.logger.error("Gmail service not initialized.")
            return False

        for attempt in range(1, 4):
            try:
                self.logger.info("Preparing draft...")
                raw_message = self._create_message(recipient_email, subject, body, resume_path)
                draft = {"message": raw_message}
                draft_result = self.service.users().drafts().create(userId="me", body=draft).execute()
                self.logger.info(f"Draft created (ID: {draft_result.get('id')})")
                return True
            except HttpError as error:
                self.logger.error(f"Attempt {attempt}: An error occurred creating draft: {error}")
                if attempt < 3:
                    await asyncio.sleep(2)
            except Exception as e:
                self.logger.error(f"Failure Reason: Unexpected error creating draft: {e}")
                return False
        
        self.logger.error("Failed to create draft after 3 attempts.")
        return False

    async def send_email(
        self, recipient_email: str, subject: str, body: str, resume_path: Path
    ) -> bool:
        """Sends the email directly via Gmail API."""
        if not self.service:
            self.logger.error("Gmail service not initialized.")
            return False

        self.logger.info("Running in SEND MODE")
        for attempt in range(1, 4):
            try:
                self.logger.info("Preparing MIME message")
                raw_message = self._create_message(recipient_email, subject, body, resume_path)
                self.logger.info("Sending email...")
                send_result = self.service.users().messages().send(userId="me", body=raw_message).execute()
                self.logger.info("Email Sent Successfully")
                self.logger.info(f"Recipient: {recipient_email}")
                self.logger.info(f"Message ID: {send_result.get('id')}")
                return True
            except HttpError as error:
                self.logger.error(f"Attempt {attempt}: Failure Reason: {error}")
                if attempt < 3:
                    await asyncio.sleep(2)
            except Exception as e:
                self.logger.error(f"Failure Reason: Unexpected error sending email: {e}")
                return False
                
        self.logger.error("Failed to send email after 3 attempts.")
        return False
