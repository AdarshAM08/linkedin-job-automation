"""
Browser lifecycle management using Playwright.

Wraps Playwright's async API in a simple context-manager-friendly class so
other modules don't need to worry about setup/teardown boilerplate.
"""

import logging
from pathlib import Path
from typing import Optional

from playwright.async_api import async_playwright, Browser, BrowserContext, Page, Playwright

# Mimic a real Chrome 125 session on Windows 11.
# LinkedIn's CDN fingerprints the default Playwright UA and may serve a
# different page structure (or bot-detection page) that lacks #username.
_DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)


class BrowserManager:
    """Manages a single Playwright browser instance and context."""

    def __init__(self, headless: bool, screenshots_dir: Path, logger: logging.Logger):
        self.headless = headless
        self.screenshots_dir = screenshots_dir
        self.logger = logger

        self._playwright: Optional[Playwright] = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None

    async def start(self) -> BrowserContext:
        """Launch the browser and create a fresh context with a realistic profile."""
        try:
            self._playwright = await async_playwright().start()
            self.browser = await self._playwright.chromium.launch(
                headless=self.headless,
                args=["--start-maximized"],
            )
            self.context = await self.browser.new_context(
                user_agent=_DEFAULT_USER_AGENT,
                viewport={"width": 1280, "height": 800},
                locale="en-US",
                timezone_id="America/New_York",
            )
            self.logger.info(f"Browser launched (headless={self.headless})")
            return self.context
        except Exception as exc:
            self.logger.error(f"Failed to launch browser: {exc}")
            raise

    async def new_page(self) -> Page:
        """Open a new page/tab in the current context."""
        if not self.context:
            raise RuntimeError("Browser context not started. Call start() first.")
        return await self.context.new_page()

    async def screenshot(self, page: Page, name: str) -> Path:
        """Capture a screenshot for debugging/audit purposes."""
        self.screenshots_dir.mkdir(parents=True, exist_ok=True)
        path = self.screenshots_dir / f"{name}.png"
        try:
            await page.screenshot(path=str(path), full_page=False)
            self.logger.info(f"Screenshot saved: {path}")
        except Exception as exc:
            self.logger.warning(f"Could not capture screenshot '{name}': {exc}")
        return path

    async def close(self) -> None:
        """Cleanly shut down browser and Playwright resources."""
        try:
            if self.context:
                await self.context.close()
            if self.browser:
                await self.browser.close()
            if self._playwright:
                await self._playwright.stop()
            self.logger.info("Browser closed.")
        except Exception as exc:
            self.logger.warning(f"Error while closing browser: {exc}")

    async def __aenter__(self) -> "BrowserManager":
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()
