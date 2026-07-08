"""
LinkedIn automation: login and recent-post search.

Uses only official, publicly visible LinkedIn web pages via Playwright
browser automation. Does not use any unofficial/private API, and does not
attempt to bypass CAPTCHAs, MFA, or other security checks. If LinkedIn
presents a manual verification challenge, this module pauses and waits for
the human user to complete it in the visible browser window.
"""

import asyncio
import logging
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError

from automation.browser import BrowserManager
from automation.parser import PostParser, RecruiterPost
from config.settings import settings
from utils.helpers import clean_text, extract_email

# ---------------------------------------------------------------------------
# URL constants
# ---------------------------------------------------------------------------

LOGIN_URL = "https://www.linkedin.com/login"

# Bakes in sorting by newest posts and a one-week recency window.
# f_TPR and sortBy are stable LinkedIn URL parameters.
_SEARCH_URL_TEMPLATE = (
    "https://www.linkedin.com/search/results/content/"
    "?keywords={query}"
    "&origin=GLOBAL_SEARCH_HEADER"
    "&sortBy={sort_by}"
    "&f_TPR={time_range}"
)

# ---------------------------------------------------------------------------
# Timing constants (milliseconds)
# ---------------------------------------------------------------------------

_FORM_TIMEOUT: int = 30_000   # wait for the login form to render
_NAV_TIMEOUT: int = 60_000    # wait for post-login navigation
_SEARCH_TIMEOUT: int = 20_000  # wait for search results container
_SCROLL_PAUSE_MS: int = 2_000  # pause between individual scrolls

# ---------------------------------------------------------------------------
# Login — URL indicator constants
# ---------------------------------------------------------------------------

_CHECKPOINT_INDICATORS = (
    "checkpoint",
    "challenge",
    "two-step-verification",
    "add-phone",
    "security-verification",
)

_AUTHENTICATED_NAV_SELECTOR = "#global-nav"
_BAD_CREDENTIALS_SELECTOR = (
    "#error-for-username, "
    "#error-for-password, "
    "div.alert--error, "
    ".login__form_error_container"
)

# ---------------------------------------------------------------------------
# Search — multi-selector fallback strategy
# ---------------------------------------------------------------------------

# Tried in order; first that returns ≥ 1 element wins.
# Using stable structural / data attributes rather than brittle class names.
_RESULTS_CONTAINER_SELECTORS = [
    "div[role='listitem']",                   # LinkedIn SDUI
    ".search-results-container",
    ".reusable-search__results-list",
    ".search-content",
    "div[role='main'] ul",
    "main ul",
]

_POST_CONTAINER_SELECTORS = [
    "div[role='listitem']",                   # LinkedIn SDUI (2025+)
    "li.reusable-search__result-container",   # LinkedIn 2022-2024
    "[data-chameleon-result-urn]",             # LinkedIn 2024+
    ".search-results-container li",           # broad structural fallback
    ".reusable-search__results-list > li",    # direct children only
]

# Author name — tried in order inside each post container
_AUTHOR_SELECTORS = [
    "a.app-aware-link[href*='/in/'] span[aria-hidden='true']",
    "span.feed-shared-actor__name",
    ".update-components-actor__name span",
    ".entity-result__title-text a span[aria-hidden='true']",
    "a[href*='/in/'] span:first-child",
]

# Post body text — tried in order inside each post container
_POST_TEXT_SELECTORS = [
    ".feed-shared-update-v2__description",
    ".update-components-text",
    ".feed-shared-text",
    ".feed-shared-update-v2__description-wrapper",
    ".search-entity-result__content",
    "span[dir='ltr']",
]

# Company / sub-description — tried in order
_COMPANY_SELECTORS = [
    ".feed-shared-actor__sub-description span:first-child",
    ".update-components-actor__meta span",
    "a[href*='/company/'] span",
    ".feed-shared-actor__description",
]


class LinkedInAutomation:
    """Encapsulates LinkedIn login and post-search workflows."""

    def __init__(
        self,
        browser_manager: BrowserManager,
        parser: PostParser,
        email: str,
        password: str,
        max_posts_to_scan: int,
        logger: logging.Logger,
    ):
        self.browser_manager = browser_manager
        self.parser = parser
        self.email = email
        self.password = password
        self.max_posts_to_scan = max_posts_to_scan
        self.logger = logger
        self.page: Optional[Page] = None

    # =========================================================================
    # Public API
    # =========================================================================

    async def login(self) -> bool:
        """
        Log in to LinkedIn using credentials from the environment.

        Returns:
            ``True`` if login succeeded, ``False`` otherwise.
        """
        self.logger.info("Login started")
        self.page = await self.browser_manager.new_page()

        try:
            # ── 1. Navigate ───────────────────────────────────────────
            self.logger.info(f"Opening LinkedIn login page: {LOGIN_URL}")
            await self.page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=60_000)
            self.logger.info(f"Current URL : {self.page.url}")
            self.logger.info(f"Page title  : {await self.page.title()}")
            await self.browser_manager.screenshot(self.page, "01_login_page_opened")

            # ── 2. Wait for React-rendered login form ─────────────────
            self.logger.info("Waiting for login form to render...")
            username_locator = self.page.locator(
                "input#username, input#session_key, input[name='session_key'], input[type='email']"
            ).locator("visible=true").first
            password_locator = self.page.locator(
                "input#password, input#session_password, input[name='session_password'], input[type='password']"
            ).locator("visible=true").first
            # submit_locator is no longer needed; we will press Enter

            try:
                await username_locator.wait_for(state="visible", timeout=_FORM_TIMEOUT)
            except PlaywrightTimeoutError:
                await self._log_page_diagnostics("login_form_not_found")
                self.logger.error(
                    "Login form did not appear. Check the diagnostic screenshot."
                )
                return False

            self.logger.info("Login form detected.")
            await self.browser_manager.screenshot(self.page, "02_login_before_fill")

            # ── 3. Fill credentials ───────────────────────────────────
            self.logger.info("Typing username...")
            await username_locator.click()
            await username_locator.fill(self.email)

            self.logger.info("Typing password...")
            await password_locator.wait_for(state="visible", timeout=_FORM_TIMEOUT)
            await password_locator.click()
            await password_locator.fill(self.password)

            # ── 4. Submit ─────────────────────────────────────────────
            self.logger.info("Submitting login form (pressing Enter)...")
            await password_locator.press("Enter")
            await self.page.wait_for_timeout(3_000)
            await self.browser_manager.screenshot(self.page, "03_login_after_submit")
            self.logger.info(f"URL after submit: {self.page.url}")

            # ── 5. Bad credentials check ──────────────────────────────
            if await self._has_bad_credentials_error():
                self.logger.error(
                    "LinkedIn reported a credentials error. "
                    "Please verify LINKEDIN_EMAIL and LINKEDIN_PASSWORD in .env"
                )
                await self.browser_manager.screenshot(self.page, "04_login_bad_credentials")
                return False

            # ── 6. Manual verification check ──────────────────────────
            if self._requires_manual_verification():
                self.logger.warning(
                    f"Manual verification required — URL: {self.page.url}"
                )
                await self.browser_manager.screenshot(self.page, "05_login_checkpoint")
                await self._pause_for_manual_verification()

            # ── 7. Wait for authenticated redirect ────────────────────
            self.logger.info("Waiting for post-login redirect...")
            try:
                await self.page.wait_for_function(
                    """() => {
                        const url = window.location.href;
                        return (
                            url.includes('linkedin.com/feed') ||
                            url.includes('linkedin.com/in/') ||
                            url.includes('linkedin.com/jobs') ||
                            url.includes('linkedin.com/mynetwork') ||
                            url.includes('linkedin.com/messaging')
                        );
                    }""",
                    timeout=_NAV_TIMEOUT,
                )
            except PlaywrightTimeoutError:
                await self._log_page_diagnostics("login_redirect_timeout")
                self.logger.error(
                    "Post-login redirect did not complete. "
                    "LinkedIn may require manual verification or credentials are wrong."
                )
                return False

            self.logger.info(f"Login successful. Landed on: {self.page.url}")
            await self.browser_manager.screenshot(self.page, "06_login_success")
            return True

        except PlaywrightTimeoutError as exc:
            await self._log_page_diagnostics("login_timeout_error")
            self.logger.error(f"Timeout during login: {exc}")
            return False

        except Exception as exc:
            self.logger.error(f"Unexpected error during login: {exc}", exc_info=True)
            if self.page:
                await self.browser_manager.screenshot(self.page, "login_unexpected_error")
            return False

    async def search_recent_posts(self, keywords: List[str]) -> List[RecruiterPost]:
        """
        Search LinkedIn for recent posts matching *keywords* and extract
        recruiter information from each matching post.

        Strategy
        --------
        1. Navigate to a pre-filtered search URL (sortBy + time-range baked in).
        2. Attempt to click the **Posts** filter tab for extra reliability.
        3. Scroll incrementally until enough posts are loaded.
        4. Use a multi-selector fallback chain to locate post containers.
        5. Extract rich metadata from each post.
        6. On zero results, save the full HTML and a screenshot for diagnosis.

        Args:
            keywords: List of keywords/phrases the post text must contain.

        Returns:
            List of :class:`~automation.parser.RecruiterPost` objects.
        """
        if not self.page:
            raise RuntimeError("Must log in before searching. Call login() first.")

        query = " ".join(keywords)
        keyword_str = " ".join(keywords)

        search_url = _SEARCH_URL_TEMPLATE.format(
            query=quote(query),
            sort_by=settings.search_sort_by,
            time_range=settings.search_time_range,
        )

        self.logger.info(f"Search started  | keywords: {keywords}")
        self.logger.info(f"Search URL      | {search_url}")

        await self.page.goto(search_url, wait_until="domcontentloaded", timeout=60_000)
        self.logger.info(f"Search page URL   : {self.page.url}")
        self.logger.info(f"Search page title : {await self.page.title()}")
        await self.browser_manager.screenshot(self.page, "07_search_page_loaded")

        # Wait for the results list to appear
        await self._wait_for_search_results()

        # Click the "Posts" filter tab (best-effort)
        await self._apply_posts_filter()
        await self.browser_manager.screenshot(self.page, "08_search_posts_filter")

        # Scroll to load posts
        target = max(self.max_posts_to_scan, 20)
        await self._scroll_to_load_posts(target_count=target)

        # Locate post containers
        post_elements = await self._find_post_containers()
        self.logger.info(
            f"Posts found: {len(post_elements)} "
            f"(scanning up to {self.max_posts_to_scan})"
        )

        if not post_elements:
            await self._handle_no_posts_found()
            return []

        # Extract records — track rejection reasons for the summary
        results: List[RecruiterPost] = []
        reject_reasons: Dict[str, int] = {}
        scanned = min(len(post_elements), self.max_posts_to_scan)

        for i, element in enumerate(post_elements[:scanned], 1):
            try:
                record = await self._extract_post_record(element, keyword_str, post_num=i)
                if record:
                    results.append(record)
                else:
                    reject_reasons["keyword_mismatch"] = (
                        reject_reasons.get("keyword_mismatch", 0) + 1
                    )
            except Exception as exc:
                label = f"exception:{type(exc).__name__}"
                reject_reasons[label] = reject_reasons.get(label, 0) + 1
                self.logger.warning(f"Post #{i} raised an exception: {exc}")

        email_count = sum(1 for r in results if r.recruiter_email)

        # ── Final summary ─────────────────────────────────────────────
        sep = "=" * 58
        self.logger.info(sep)
        self.logger.info("  SEARCH SUMMARY")
        self.logger.info(f"  Posts scanned   : {scanned}")
        self.logger.info(f"  Posts matched   : {len(results)}")
        self.logger.info(f"  Posts rejected  : {scanned - len(results)}")
        for reason, count in reject_reasons.items():
            self.logger.info(f"    └─ {reason}: {count}")
        self.logger.info(f"  Emails found    : {email_count}")
        self.logger.info(sep)

        return results

    # =========================================================================
    # Private — login helpers
    # =========================================================================

    def _requires_manual_verification(self) -> bool:
        """Return True if the current URL contains a checkpoint indicator."""
        url = self.page.url.lower()
        return any(indicator in url for indicator in _CHECKPOINT_INDICATORS)

    async def _has_bad_credentials_error(self) -> bool:
        """Return True if LinkedIn's credential-error element is visible."""
        try:
            return await self.page.locator(_BAD_CREDENTIALS_SELECTOR).is_visible()
        except Exception:
            return False

    async def _pause_for_manual_verification(self) -> None:
        """
        Pause and wait for the human user to resolve a LinkedIn checkpoint
        (CAPTCHA, MFA, email confirmation, etc.).
        Never attempts to solve or bypass such checks programmatically.
        """
        self.logger.warning(
            "LinkedIn requires manual verification. "
            "Please complete it in the browser window."
        )
        print(
            "\n[ACTION REQUIRED] LinkedIn is asking for manual verification "
            "(e.g., CAPTCHA, MFA code, or email confirmation).\n"
            "Complete it in the opened browser window, "
            "then press Enter here to continue..."
        )
        await asyncio.to_thread(input, "")
        self.logger.info("Resuming after manual verification.")

    async def _log_page_diagnostics(self, screenshot_name: str) -> None:
        """Log URL, title, screenshot, and all visible ``<input>`` elements."""
        if not self.page:
            return
        try:
            url = self.page.url
            title = await self.page.title()
            path = await self.browser_manager.screenshot(self.page, screenshot_name)
            inputs = await self.page.evaluate(
                """() => Array.from(document.querySelectorAll('input')).map(el => ({
                    id: el.id || '(no id)',
                    name: el.name || '(no name)',
                    type: el.type,
                    visible: el.offsetParent !== null
                }))"""
            )
            self.logger.error("──── Page Diagnostics ────────────────────────────────")
            self.logger.error(f"  URL        : {url}")
            self.logger.error(f"  Title      : {title}")
            self.logger.error(f"  Screenshot : {path}")
            self.logger.error(f"  Inputs     : {inputs}")
            self.logger.error("──────────────────────────────────────────────────────")
        except Exception as exc:
            self.logger.warning(f"Could not collect page diagnostics: {exc}")

    # =========================================================================
    # Private — search helpers
    # =========================================================================

    async def _wait_for_search_results(self) -> None:
        """Wait until any known results container becomes attached to the DOM."""
        self.logger.info("Waiting for search results to load...")
        for selector in _RESULTS_CONTAINER_SELECTORS:
            try:
                await (
                    self.page.locator(selector)
                    .first.wait_for(state="attached", timeout=_SEARCH_TIMEOUT)
                )
                self.logger.debug(f"Results container found via: '{selector}'")
                return
            except PlaywrightTimeoutError:
                continue
        self.logger.warning(
            "Could not confirm search results container — proceeding anyway."
        )

    async def _apply_posts_filter(self) -> None:
        """
        Click the **Posts** filter tab on the search results page.

        LinkedIn may show a horizontal bar of filter tabs ("Posts", "People",
        "Jobs", etc.). Clicking "Posts" ensures only post-type results are
        shown. This is a best-effort step; if the button is not found, we
        proceed with whatever is already displayed.
        """
        filter_candidates = [
            self.page.get_by_role("button", name="Posts"),
            self.page.locator("button:has-text('Posts')"),
            self.page.locator("a:has-text('Posts')"),
            self.page.locator("[aria-label='Posts']"),
            self.page.locator("li:has-text('Posts') button"),
        ]
        for locator in filter_candidates:
            try:
                if await locator.is_visible(timeout=3_000):
                    await locator.click()
                    self.logger.info("Posts filter tab clicked.")
                    await self.page.wait_for_timeout(2_500)
                    return
            except Exception:
                continue
        self.logger.debug("Posts filter tab not found; using current view.")

    async def _scroll_to_load_posts(
        self, target_count: int = 20, max_scrolls: int = 18
    ) -> None:
        """
        Scroll the page incrementally, checking the post count between each
        scroll and stopping early once *target_count* posts are visible.

        Also clicks **"Show more results"** buttons when present.

        Args:
            target_count: Stop scrolling once this many post containers exist.
            max_scrolls:  Hard cap on scroll attempts to prevent infinite loops.
        """
        self.logger.info(f"Scrolling to load ≥{target_count} posts...")

        for i in range(max_scrolls):
            # Check current post count across all known selectors
            current = await self._count_visible_posts()
            if current >= target_count:
                self.logger.info(f"Target reached: {current} posts visible.")
                break

            # Scroll down one viewport height
            await self.page.mouse.wheel(0, 3_000)
            await self.page.wait_for_timeout(_SCROLL_PAUSE_MS)

            # Click "Show more results" if it appears
            try:
                show_more = self.page.locator(
                    "button:has-text('Show more results')"
                    ", button:has-text('Load more results')"
                )
                if await show_more.is_visible(timeout=1_000):
                    await show_more.click()
                    self.logger.debug("'Show more results' clicked.")
                    await self.page.wait_for_timeout(2_000)
            except Exception:
                pass

            self.logger.debug(f"Scroll {i + 1}/{max_scrolls}: ~{current} posts")

        final = await self._count_visible_posts()
        self.logger.info(f"Scrolling complete: {final} post containers visible.")

    async def _count_visible_posts(self) -> int:
        """Return the highest post count found across all known container selectors."""
        best = 0
        for selector in _POST_CONTAINER_SELECTORS:
            try:
                count = await self.page.locator(selector).count()
                if count > best:
                    best = count
            except Exception:
                continue
        return best

    async def _find_post_containers(self) -> list:
        """
        Return all post container elements using a multi-selector fallback chain.

        Tries each selector in :data:`_POST_CONTAINER_SELECTORS` and returns
        the result from the first one that yields at least one element.
        """
        for selector in _POST_CONTAINER_SELECTORS:
            try:
                locator = self.page.locator(selector)
                count = await locator.count()
                if count > 0:
                    self.logger.info(
                        f"Post containers located via '{selector}' ({count} items)"
                    )
                    return await locator.all()
            except Exception as exc:
                self.logger.debug(f"Selector '{selector}' failed: {exc}")
        return []

    async def _handle_no_posts_found(self) -> None:
        """
        Save rich diagnostics when zero post containers are found.

        Writes ``logs/search_page.html`` and ``screenshots/search_failed.png``,
        then logs the current URL, page title, and results of testing every
        known selector so the failure is easy to investigate.
        """
        self.logger.warning("Zero posts found — saving search diagnostics...")

        await self.browser_manager.screenshot(self.page, "search_failed")

        # Save full page HTML for offline inspection
        try:
            html = await self.page.content()
            html_path = settings.logs_dir / "search_page.html"
            html_path.write_text(html, encoding="utf-8")
            self.logger.info(f"Full page HTML saved: {html_path}")
        except Exception as exc:
            self.logger.warning(f"Could not save search HTML: {exc}")

        # Selector audit
        selector_results: dict = {}
        all_selectors = _POST_CONTAINER_SELECTORS + _RESULTS_CONTAINER_SELECTORS
        for sel in all_selectors:
            try:
                selector_results[sel] = await self.page.locator(sel).count()
            except Exception:
                selector_results[sel] = "error"

        self.logger.error("──── Search Diagnostics ─────────────────────────────────")
        self.logger.error(f"  URL              : {self.page.url}")
        self.logger.error(f"  Title            : {await self.page.title()}")
        self.logger.error(f"  Selector results : {selector_results}")
        self.logger.error("──────────────────────────────────────────────────────────")

    # =========================================================================
    # Private — per-post extraction
    # =========================================================================

    async def _extract_post_record(
        self, element, keyword_str: str, post_num: int = 0
    ) -> Optional[RecruiterPost]:
        """
        Extract all available data from a single search-result ``<li>`` element,
        emit a per-post diagnostic log block, and delegate to
        :class:`~automation.parser.PostParser`.

        Args:
            element:     A Playwright element handle for one post container.
            keyword_str: The search keyword string (for the CSV record).
            post_num:    1-based index of this post (for readable log labels).

        Returns:
            A :class:`RecruiterPost` if the post matches keywords, else ``None``.
        """
        _sep = "-" * 66

        # ── Get full element text ─────────────────────────────────────
        try:
            full_text = clean_text(await element.inner_text())
        except Exception as exc:
            self.logger.info(f"{_sep}")
            self.logger.info(f"  Post #{post_num:>2} | SKIP — inner_text() failed: {exc}")
            self.logger.info(_sep)
            return None

        if not full_text:
            self.logger.info(_sep)
            self.logger.info(f"  Post #{post_num:>2} | SKIP — element text is empty")
            self.logger.info(_sep)
            return None

        # ── Try to expand truncated text ──────────────────────────────
        await self._try_expand_see_more(element)

        # ── Extract individual fields ─────────────────────────────────
        author_name = await self._extract_author_name(element)
        post_url    = await self._extract_post_url(element)
        company     = await self._extract_company(element)
        location    = await self._extract_location(element)
        post_date   = await self._extract_post_date(element)

        # Use targeted text selectors for body text; fall back to full_text.
        # IMPORTANT: full_text (entire <li> inner_text) is always the keyword
        # match source — it contains more text than the targeted selectors.
        post_text = await self._extract_post_text(element) or full_text

        # ── Build per-keyword match report ────────────────────────────
        report = self.parser.get_match_report(full_text)   # match on full text
        all_matched = all(v["matched"] for v in report.values())
        
        # Check hiring validation for log block
        cleaned_text = __import__("automation.parser").parser.clean_for_matching(full_text)
        is_valid_hiring, hiring_reason = self.parser.check_hiring_and_exclusions(cleaned_text)

        detected_email = extract_email(full_text)

        # ── Diagnostic log block ──────────────────────────────────────
        self.logger.info(_sep)
        self.logger.info(f"  Post #{post_num:>2} | Author : {author_name}")
        self.logger.info(f"          | URL    : {post_url or '(not extracted)'}")
        # Show first 500 chars of the raw text so the user can see what's there
        preview = repr(full_text[:500])
        self.logger.info(f"          | Text   : {preview}")
        for kw, info in report.items():
            if info["matched"]:
                via = info["via"]
                suffix = f" (via '{via}'" if via and via != kw.lower() else ""
                suffix += ")" if suffix else ""
                self.logger.info(f"          | KW [Y] : '{kw}'{suffix}")
            else:
                self.logger.info(f"          | KW [N] : '{kw}' — no match")
                
        if not is_valid_hiring:
            self.logger.info(f"          | Hiring : [N] {hiring_reason}")
            
        self.logger.info(f"          | Email  : {detected_email or 'Not found'}")
        
        decision = "MATCH" if (all_matched and is_valid_hiring) else "REJECT"
        self.logger.info(f"          | Result : {decision}")
        if not all_matched:
            missing = [kw for kw, v in report.items() if not v["matched"]]
            self.logger.info(f"          | Reason : Missing keywords: {missing}")
        elif not is_valid_hiring:
            self.logger.info(f"          | Reason : {hiring_reason}")
            
        self.logger.info(_sep)

        # ── Reject if keywords not satisfied ─────────────────────────
        if not all_matched or not is_valid_hiring:
            return None

        # ── Delegate to parser (which also handles email extraction) ──
        return self.parser.parse_post(
            author_name=author_name,
            post_text=post_text,
            post_url=post_url or self.page.url,
            job_title=" ".join(self.parser.keywords),
            company=company,
            location=location,
            post_date=post_date,
            search_keyword=keyword_str,
        )

    async def _try_expand_see_more(self, element) -> None:
        """Best-effort click on 'see more' / 'See more' to expand truncated posts."""
        try:
            btn = element.locator(
                "button:has-text('see more'), button:has-text('See more')"
            )
            if await btn.count() > 0:
                await btn.first.click()
                await self.page.wait_for_timeout(500)
        except Exception:
            pass

    async def _extract_author_name(self, element) -> str:
        """Best-effort extraction of the post author's display name."""
        for selector in _AUTHOR_SELECTORS:
            try:
                el = await element.query_selector(selector)
                if el:
                    text = clean_text(await el.inner_text())
                    if text and text not in ("•", "·", ""):
                        return text
            except Exception:
                continue
        return "Unknown"

    async def _extract_post_url(self, element) -> str:
        """Best-effort extraction of a direct link to the post."""
        # Try stable data attributes first
        for attr in ("data-urn", "data-chameleon-result-urn"):
            try:
                urn = await element.get_attribute(attr)
                if urn:
                    return f"https://www.linkedin.com/feed/update/{urn}/"
            except Exception:
                continue

        # Fall back to finding a link element
        for selector in (
            "a[href*='/feed/update/']",
            "a[href*='/posts/']",
            "a[href*='activity']",
        ):
            try:
                el = await element.query_selector(selector)
                if el:
                    href = await el.get_attribute("href")
                    if href:
                        return (
                            href if href.startswith("http")
                            else f"https://www.linkedin.com{href}"
                        )
            except Exception:
                continue
        return ""

    async def _extract_post_text(self, element) -> str:
        """Best-effort extraction of the post body text."""
        for selector in _POST_TEXT_SELECTORS:
            try:
                el = await element.query_selector(selector)
                if el:
                    text = clean_text(await el.inner_text())
                    if text and len(text) > 20:
                        return text
            except Exception:
                continue
        return ""

    async def _extract_company(self, element) -> str:
        """Best-effort extraction of the author's company/organisation name."""
        for selector in _COMPANY_SELECTORS:
            try:
                el = await element.query_selector(selector)
                if el:
                    text = clean_text(await el.inner_text())
                    if text:
                        return text
            except Exception:
                continue
        return ""

    async def _extract_location(self, element) -> str:
        """Best-effort extraction of the author's location from the post."""
        for selector in (
            ".feed-shared-actor__sub-description",
            ".update-components-actor__meta",
        ):
            try:
                els = await element.query_selector_all(selector)
                # LinkedIn often puts location in the second sub-description span
                if len(els) >= 2:
                    text = clean_text(await els[1].inner_text())
                    if text:
                        return text
            except Exception:
                continue
        return ""

    async def _extract_post_date(self, element) -> str:
        """Best-effort extraction of the post's publication date."""
        for selector in (
            "time",
            "span.feed-shared-actor__creation-time",
            ".update-components-actor__sub-description time",
        ):
            try:
                el = await element.query_selector(selector)
                if el:
                    # Prefer the datetime attribute (ISO format)
                    dt_attr = await el.get_attribute("datetime")
                    if dt_attr:
                        return dt_attr[:10]  # YYYY-MM-DD
                    text = clean_text(await el.inner_text())
                    if text:
                        return text
            except Exception:
                continue
        return ""