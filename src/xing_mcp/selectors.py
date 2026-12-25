"""Centralized XING URLs and resilient Playwright locator helpers."""

from __future__ import annotations

from typing import Iterable, Optional
from urllib.parse import quote_plus

from playwright.async_api import Locator, Page

BASE_URL = "https://www.xing.com"
LOGIN_URL = "https://login.xing.com/"
FEED_URL = "https://www.xing.com/discover/updates"
PROFILE_ME_URL = "https://www.xing.com/profile/me"
CONTACTS_URL = "https://www.xing.com/contacts"
MESSENGER_URL = "https://www.xing.com/messenger"
NOTIFICATIONS_URL = "https://www.xing.com/notifications"


def search_people_url(query: str) -> str:
    return f"https://www.xing.com/search/members?keywords={quote_plus(query)}"


def search_jobs_url(query: str, location: Optional[str] = None) -> str:
    url = f"https://www.xing.com/jobs/search?keywords={quote_plus(query)}"
    if location:
        url += f"&location={quote_plus(location)}"
    return url


async def first_visible(
    page: Page,
    selectors: Iterable[str],
    timeout_ms: int = 2500,
) -> Optional[Locator]:
    """Return the first locator matching any selector in `selectors` that is visible."""
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if await loc.is_visible(timeout=timeout_ms):
                return loc
        except Exception:
            continue
    return None


async def safe_text(locator: Locator, timeout_ms: int = 2000) -> str:
    """Safely extract trimmed inner text from a locator."""
    try:
        text = await locator.inner_text(timeout=timeout_ms)
        return " ".join(text.split())
    except Exception:
        return ""
