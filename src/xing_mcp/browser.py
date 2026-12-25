"""Persistent Playwright browser manager for XING MCP."""

from __future__ import annotations

import asyncio
import os
import random
from pathlib import Path
from typing import Optional

from playwright.async_api import BrowserContext, Page, Playwright, async_playwright


DEFAULT_PROFILE_DIR = Path.home() / ".xing-mcp" / "browser-profile"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


async def human_delay(min_ms: int = 300, max_ms: int = 850) -> None:
    """Sleep for a short randomized interval to mimic natural interaction."""
    await asyncio.sleep(random.uniform(min_ms / 1000.0, max_ms / 1000.0))


class XingBrowserManager:
    """Manages a persistent Chromium context so XING login cookies persist across runs."""

    def __init__(self, profile_dir: Optional[Path] = None) -> None:
        env_dir = os.environ.get("XING_MCP_PROFILE_DIR")
        self.profile_dir = Path(env_dir) if env_dir else (profile_dir or DEFAULT_PROFILE_DIR)
        self.locale = os.environ.get("XING_MCP_LOCALE", "en-US")
        self.force_headed = os.environ.get("XING_MCP_HEADLESS", "true").lower() in ("0", "false", "no")
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self._headless: Optional[bool] = None
        self._lock = asyncio.Lock()

    async def get_context(self, headless: bool = True) -> BrowserContext:
        """Return an active persistent BrowserContext, restarting if headless mode changed."""
        effective_headless = False if self.force_headed else headless
        async with self._lock:
            if self._context is not None and self._headless == effective_headless:
                return self._context

            if self._context is not None:
                await self._close_unlocked()

            self.profile_dir.mkdir(parents=True, exist_ok=True)
            self._playwright = await async_playwright().start()
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                headless=effective_headless,
                locale=self.locale,
                user_agent=DEFAULT_USER_AGENT,
                viewport={"width": 1280, "height": 840},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                ],
            )
            self._headless = effective_headless
            return self._context

    async def new_page(self, headless: bool = True) -> Page:
        """Reuse the first open page or create a new one in the persistent context."""
        ctx = await self.get_context(headless=headless)
        if ctx.pages:
            return ctx.pages[0]
        return await ctx.new_page()

    async def is_logged_in(self, page: Page) -> bool:
        """Check whether the current browser session is authenticated on XING."""
        url = page.url.lower()
        if "login.xing.com" in url or "/login" in url:
            return False

        # Check for common authenticated navigation landmarks or profile links.
        auth_indicators = [
            "a[href*='/messenger']",
            "a[href*='/profile/me']",
            "a[data-qa='navigation-me']",
            "[data-testid='navigation-profile']",
            "button[aria-label*='Post']",
            "button[aria-label*='Beitrag']",
        ]
        for selector in auth_indicators:
            try:
                loc = page.locator(selector).first
                if await loc.is_visible(timeout=1200):
                    return True
            except Exception:
                continue

        # Fallback: check that no login password input is visible.
        try:
            pwd = page.locator("input[type='password']").first
            if await pwd.is_visible(timeout=800):
                return False
        except Exception:
            pass

        return "xing.com" in url and "login" not in url

    async def ensure_logged_in(self, page: Page) -> None:
        """Navigate to XING if needed and raise a clear error if not logged in."""
        if "xing.com" not in page.url.lower():
            await page.goto("https://www.xing.com/discover/updates", wait_until="domcontentloaded", timeout=25000)
            await human_delay(600, 1200)

        if not await self.is_logged_in(page):
            raise RuntimeError(
                "Not logged into XING. Please call the `xing_login` tool first to sign in "
                "using the visible browser window."
            )

    async def close(self) -> None:
        """Close the browser context and Playwright instance."""
        async with self._lock:
            await self._close_unlocked()

    async def _close_unlocked(self) -> None:
        if self._context is not None:
            try:
                await self._context.close()
            except Exception:
                pass
            self._context = None
        if self._playwright is not None:
            try:
                await self._playwright.stop()
            except Exception:
                pass
            self._playwright = None
        self._headless = None
