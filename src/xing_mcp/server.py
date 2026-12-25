"""FastMCP server exposing XING profile, messaging, posting, and search tools."""

from __future__ import annotations

import asyncio
from typing import Any, Optional

from mcp.server.mcpserver import MCPServer

from .browser import XingBrowserManager, human_delay
from .selectors import (
    CONTACTS_URL,
    FEED_URL,
    LOGIN_URL,
    MESSENGER_URL,
    NOTIFICATIONS_URL,
    PROFILE_ME_URL,
    first_visible,
    safe_text,
    search_jobs_url,
    search_people_url,
)

mcp = MCPServer("xing-mcp")
browser = XingBrowserManager()


@mcp.tool()
async def xing_check_session() -> dict[str, Any]:
    """Check whether the persistent browser profile is currently logged into XING."""
    page = await browser.new_page(headless=True)
    await page.goto(FEED_URL, wait_until="domcontentloaded", timeout=25000)
    await human_delay(500, 900)
    logged_in = await browser.is_logged_in(page)

    profile_name = ""
    if logged_in:
        name_loc = await first_visible(
            page,
            [
                "[data-qa='navigation-me']",
                "[data-testid='user-name']",
                "a[href*='/profile/me']",
            ],
            timeout_ms=1500,
        )
        if name_loc:
            profile_name = await safe_text(name_loc)

    return {
        "logged_in": logged_in,
        "current_url": page.url,
        "profile_name": profile_name or None,
        "profile_dir": str(browser.profile_dir),
    }


@mcp.tool()
async def xing_login(timeout_seconds: int = 180) -> dict[str, Any]:
    """Open a visible Chromium window to XING login so you can sign in (including 2FA).

    Args:
        timeout_seconds: Maximum seconds to wait for manual login completion.
    """
    page = await browser.new_page(headless=False)
    await page.goto(LOGIN_URL, wait_until="domcontentloaded", timeout=30000)

    deadline = asyncio.get_event_loop().time() + max(30, timeout_seconds)
    while asyncio.get_event_loop().time() < deadline:
        if await browser.is_logged_in(page):
            await human_delay(800, 1200)
            current_url = page.url
            # Close visible window only when switching back to headless mode.
            if not browser.force_headed:
                await browser.close()
            return {
                "status": "logged_in",
                "current_url": current_url,
                "message": "XING session saved to persistent browser profile.",
            }
        await asyncio.sleep(1.5)

    return {
        "status": "timeout",
        "current_url": page.url,
        "message": f"Login was not completed within {timeout_seconds} seconds.",
    }


@mcp.tool()
async def xing_get_profile(profile_url: Optional[str] = None) -> dict[str, Any]:
    """Read your own XING profile or a specified XING profile URL.

    Args:
        profile_url: Optional full XING profile URL. Defaults to your own profile.
    """
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    target = profile_url or PROFILE_ME_URL
    await page.goto(target, wait_until="domcontentloaded", timeout=25000)
    try:
        await page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    await human_delay(800, 1300)

    name_loc = await first_visible(
        page,
        [
            "[data-testid='profile-name']",
            "[data-qa='profile-name']",
            "main h1",
            "h1",
        ],
        timeout_ms=5000,
    )
    headline_loc = await first_visible(
        page,
        [
            "[data-testid='profile-headline']",
            "[data-qa='profile-headline']",
            "main h1 + p",
            "main h1 ~ div p",
            "h1 + p",
            "h1 ~ div p",
        ],
        timeout_ms=2500,
    )
    location_loc = await first_visible(
        page,
        [
            "[data-testid='profile-location']",
            "[data-qa='profile-location']",
            "[class*='location']",
            "[class*='Location']",
        ],
        timeout_ms=2000,
    )
    about_loc = await first_visible(
        page,
        [
            "section[id*='about']",
            "[data-testid='about-section']",
            "section:has-text('About')",
            "section:has-text('Über mich')",
            "section:has-text('Kurzprofil')",
        ],
        timeout_ms=2000,
    )

    exp_items: list[str] = []
    try:
        exp_section = await first_visible(
            page,
            [
                "section[id*='experience']",
                "[data-testid='experience-section']",
                "section:has-text('Experience')",
                "section:has-text('Berufserfahrung')",
                "section:has-text('Werdegang')",
            ],
            timeout_ms=2000,
        )
        if exp_section:
            items = exp_section.locator("li, article")
            count = min(await items.count(), 5)
            for i in range(count):
                txt = await safe_text(items.nth(i))
                if txt:
                    exp_items.append(txt)
    except Exception:
        pass

    name = await safe_text(name_loc) if name_loc else None
    headline = await safe_text(headline_loc) if headline_loc else None
    location = await safe_text(location_loc) if location_loc else None
    about = await safe_text(about_loc) if about_loc else None

    result: dict[str, Any] = {
        "url": page.url,
        "name": name or None,
        "headline": headline or None,
        "location": location or None,
        "about": about or None,
        "experience": exp_items,
    }
    if not any([result["name"], result["headline"], result["location"], result["about"], exp_items]):
        try:
            main_loc = await first_visible(page, ["main", "body"], timeout_ms=1500)
            if main_loc:
                snippet = await safe_text(main_loc)
                result["raw_preview"] = snippet[:600] if snippet else None
        except Exception:
            pass

    return result


@mcp.tool()
async def xing_list_connections(limit: int = 20) -> dict[str, Any]:
    """List your XING connections/contacts.

    Args:
        limit: Maximum number of connections to return (1-50).
    """
    limit = max(1, min(limit, 50))
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    await page.goto(CONTACTS_URL, wait_until="domcontentloaded", timeout=25000)
    await human_delay(900, 1400)

    cards = page.locator("li:has(a[href*='/profile/']), article:has(a[href*='/profile/'])")
    total = await cards.count()
    connections: list[dict[str, Any]] = []

    for i in range(min(total, limit)):
        card = cards.nth(i)
        link = card.locator("a[href*='/profile/']").first
        href = await link.get_attribute("href") or ""
        if href.startswith("/"):
            href = f"https://www.xing.com{href}"
        text = await safe_text(card)
        connections.append({"index": i, "summary": text, "profile_url": href})

    return {
        "count": len(connections),
        "total_detected": total,
        "connections": connections,
    }


async def _find_thread_list(page):
    """Locate the XING Messenger conversation list inside the main content area."""
    try:
        await page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    await human_delay(800, 1300)

    thread_selectors = [
        "[data-testid='conversation-list-item']",
        "[data-testid*='conversation']",
        "main a[href*='/chats/']",
        "main [role='listitem']",
        "aside [role='listitem']",
        "main li",
    ]
    for sel in thread_selectors:
        loc = page.locator(sel)
        if await loc.count() > 0:
            return loc
    return None


@mcp.tool()
async def xing_list_messages(limit: int = 15) -> dict[str, Any]:
    """List recent conversation threads in XING Messenger.

    Args:
        limit: Maximum number of threads to return (1-30).
    """
    limit = max(1, min(limit, 30))
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    await page.goto(MESSENGER_URL, wait_until="domcontentloaded", timeout=25000)
    threads_loc = await _find_thread_list(page)

    threads: list[dict[str, Any]] = []
    if threads_loc is not None:
        count = min(await threads_loc.count(), limit)
        for i in range(count):
            txt = await safe_text(threads_loc.nth(i))
            if txt:
                threads.append({"thread_index": i, "preview": txt})

    return {
        "url": page.url,
        "count": len(threads),
        "threads": threads,
    }


async def _open_thread(page, thread_index: int = 0, contact_name: Optional[str] = None) -> str:
    """Navigate to XING Messenger and open the requested thread; return thread header/preview."""
    await page.goto(MESSENGER_URL, wait_until="domcontentloaded", timeout=25000)
    threads_loc = await _find_thread_list(page)

    if threads_loc is None or await threads_loc.count() == 0:
        raise RuntimeError("No message threads found in XING Messenger.")

    target_loc = None
    if contact_name:
        total = await threads_loc.count()
        needle = contact_name.lower()
        for i in range(total):
            candidate = threads_loc.nth(i)
            txt = (await safe_text(candidate)).lower()
            if needle in txt:
                target_loc = candidate
                break
        if target_loc is None:
            raise RuntimeError(f"No conversation thread matching '{contact_name}' was found.")
    else:
        if thread_index < 0 or thread_index >= await threads_loc.count():
            raise RuntimeError(f"thread_index {thread_index} is out of range.")
        target_loc = threads_loc.nth(thread_index)

    preview = await safe_text(target_loc)
    await target_loc.click()
    await human_delay(700, 1200)
    return preview


@mcp.tool()
async def xing_read_thread(
    thread_index: int = 0,
    contact_name: Optional[str] = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Read messages inside a specific XING Messenger conversation.

    Args:
        thread_index: 0-based index from `xing_list_messages` (ignored if `contact_name` is set).
        contact_name: Optional contact name substring to match a thread.
        limit: Maximum number of recent messages to return.
    """
    limit = max(1, min(limit, 50))
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    thread_preview = await _open_thread(page, thread_index=thread_index, contact_name=contact_name)
    try:
        await page.wait_for_load_state("networkidle", timeout=5000)
    except Exception:
        pass
    await human_delay(400, 800)

    msg_loc = None
    msg_selectors = [
        "[data-testid='message-item']",
        "[data-testid*='message-']",
        "[data-qa='message']",
        "[role='log'] [role='listitem']",
        "[role='log'] p",
        "main [role='article']",
        "[class*='messageList'] p",
        "[class*='MessageList'] p",
        "main section p",
    ]
    for sel in msg_selectors:
        loc = page.locator(sel)
        if await loc.count() > 0:
            msg_loc = loc
            break

    messages: list[str] = []
    if msg_loc is not None:
        total = await msg_loc.count()
        start = max(0, total - limit)
        for i in range(start, total):
            txt = await safe_text(msg_loc.nth(i))
            if txt:
                messages.append(txt)

    result: dict[str, Any] = {
        "url": page.url,
        "thread_preview": thread_preview,
        "message_count": len(messages),
        "messages": messages,
    }
    if not messages:
        try:
            pane = await first_visible(page, ["[role='log']", "main section", "main"], timeout_ms=1500)
            if pane:
                snippet = await safe_text(pane)
                result["raw_preview"] = snippet[:1000] if snippet else None
        except Exception:
            pass

    return result


@mcp.tool()
async def xing_reply_message(
    message: str,
    thread_index: int = 0,
    contact_name: Optional[str] = None,
    confirm: bool = False,
) -> dict[str, Any]:
    """Reply to a XING Messenger conversation (preview first unless `confirm=True`).

    Args:
        message: The reply text to send.
        thread_index: 0-based index from `xing_list_messages` (ignored if `contact_name` is set).
        contact_name: Optional contact name substring to match a thread.
        confirm: Must be True to actually send the message; False returns a preview.
    """
    if not message.strip():
        raise ValueError("Message text cannot be empty.")

    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)
    thread_preview = await _open_thread(page, thread_index=thread_index, contact_name=contact_name)

    if not confirm:
        return {
            "status": "preview",
            "thread_preview": thread_preview,
            "message_to_send": message,
            "next_step": "Ask the user to confirm, then call `xing_reply_message` again with confirm=True.",
        }

    composer = await first_visible(
        page,
        [
            "textarea[placeholder*='message' i]",
            "textarea[placeholder*='nachricht' i]",
            "[contenteditable='true'][role='textbox']",
            "textarea",
        ],
        timeout_ms=3000,
    )
    if composer is None:
        raise RuntimeError("Could not locate the message reply input box in XING Messenger.")

    await composer.click()
    await composer.fill(message)
    await human_delay(400, 700)

    send_btn = await first_visible(
        page,
        [
            "button[type='submit']",
            "button[aria-label*='Send' i]",
            "button[aria-label*='Senden' i]",
            "button:has-text('Send')",
            "button:has-text('Senden')",
        ],
        timeout_ms=2500,
    )
    if send_btn is not None:
        await send_btn.click()
    else:
        await composer.press("Enter")

    await human_delay(700, 1200)
    return {
        "status": "sent",
        "thread_preview": thread_preview,
        "message_sent": message,
    }


@mcp.tool()
async def xing_create_post(content: str, confirm: bool = False) -> dict[str, Any]:
    """Create a post on your XING feed (preview first unless `confirm=True`).

    Args:
        content: The post text to publish.
        confirm: Must be True to actually publish; False returns a preview.
    """
    text = content.strip()
    if not text:
        raise ValueError("Post content cannot be empty.")

    if not confirm:
        return {
            "status": "preview",
            "character_count": len(text),
            "post_content": text,
            "next_step": "Ask the user to confirm, then call `xing_create_post` again with confirm=True.",
        }

    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)
    await page.goto(FEED_URL, wait_until="domcontentloaded", timeout=25000)
    try:
        await page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    await human_delay(900, 1400)

    open_composer_btn = await first_visible(
        page,
        [
            "button:has-text('Create a post')",
            "button:has-text('Start a post')",
            "button:has-text('Write a post')",
            "button:has-text('Share a post')",
            "button:has-text('Beitrag erstellen')",
            "button:has-text('Beitrag schreiben')",
            "button:has-text('Beitrag verfassen')",
            "button:has-text('Was möchten Sie teilen')",
            "button[aria-label*='post' i]",
            "button[aria-label*='Beitrag' i]",
            "[data-testid='create-post-button']",
            "[data-testid*='create-post']",
            "[data-testid*='composer']",
        ],
        timeout_ms=4500,
    )
    if open_composer_btn is None:
        raise RuntimeError("Could not find the 'Create a post' button on XING feed.")

    await open_composer_btn.click()
    await human_delay(600, 1000)

    editor = await first_visible(
        page,
        [
            "[role='dialog'] [contenteditable='true']",
            "[role='dialog'] textarea",
            "[contenteditable='true'][role='textbox']",
            "textarea",
        ],
        timeout_ms=3500,
    )
    if editor is None:
        raise RuntimeError("Could not find the post editor input.")

    await editor.click()
    await editor.fill(text)
    await human_delay(500, 900)

    publish_btn = await first_visible(
        page,
        [
            "[role='dialog'] button:has-text('Post')",
            "[role='dialog'] button:has-text('Publish')",
            "[role='dialog'] button:has-text('Veröffentlichen')",
            "[role='dialog'] button:has-text('Beitrag posten')",
            "[role='dialog'] button:has-text('Posten')",
            "[role='dialog'] button:has-text('Senden')",
            "[role='dialog'] button[type='submit']",
        ],
        timeout_ms=3000,
    )
    if publish_btn is None:
        raise RuntimeError("Could not find the Publish/Post button in the post dialog.")

    await publish_btn.click()
    await human_delay(1000, 1600)

    return {
        "status": "published",
        "post_content": text,
    }


@mcp.tool()
async def xing_search_people(query: str, limit: int = 15) -> dict[str, Any]:
    """Search for people/members on XING.

    Args:
        query: Name, role, skill, or company to search for.
        limit: Maximum number of results to return (1-30).
    """
    limit = max(1, min(limit, 30))
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    await page.goto(search_people_url(query), wait_until="domcontentloaded", timeout=25000)
    await human_delay(900, 1500)

    cards = page.locator("article:has(a[href*='/profile/']), li:has(a[href*='/profile/'])")
    total = await cards.count()
    results: list[dict[str, Any]] = []

    for i in range(min(total, limit)):
        card = cards.nth(i)
        link = card.locator("a[href*='/profile/']").first
        href = await link.get_attribute("href") or ""
        if href.startswith("/"):
            href = f"https://www.xing.com{href}"
        results.append({"index": i, "summary": await safe_text(card), "profile_url": href})

    return {
        "query": query,
        "count": len(results),
        "results": results,
    }


@mcp.tool()
async def xing_search_jobs(
    query: str,
    location: Optional[str] = None,
    limit: int = 15,
) -> dict[str, Any]:
    """Search for jobs on XING.

    Args:
        query: Job title, keyword, or skill.
        location: Optional city or region.
        limit: Maximum number of job results to return (1-30).
    """
    limit = max(1, min(limit, 30))
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    await page.goto(search_jobs_url(query, location), wait_until="domcontentloaded", timeout=25000)
    try:
        await page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    await human_delay(900, 1500)

    cards = page.locator("main article:has(a[href*='/jobs/']), main li:has(a[href*='/jobs/'])")
    total = await cards.count()
    jobs: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for i in range(total):
        if len(jobs) >= limit:
            break
        card = cards.nth(i)
        link = card.locator("a[href*='/jobs/']").first
        href = await link.get_attribute("href") or ""
        if href.startswith("/"):
            href = f"https://www.xing.com{href}"
        if not href or href.endswith(("/jobs/find", "/jobs/my-jobs")) or href in seen_urls:
            continue
        seen_urls.add(href)
        jobs.append({"index": len(jobs), "summary": await safe_text(card), "job_url": href})

    return {
        "query": query,
        "location": location,
        "count": len(jobs),
        "jobs": jobs,
    }


async def _fetch_notifications(page, limit: int = 20) -> list[dict[str, Any]]:
    """Navigate to XING notifications and return extracted notification items."""
    await page.goto(NOTIFICATIONS_URL, wait_until="domcontentloaded", timeout=25000)
    try:
        await page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    await human_delay(700, 1200)

    items = page.locator("main li, main article, [data-testid*='notification']")
    total = await items.count()
    notifications: list[dict[str, Any]] = []

    for i in range(min(total, limit)):
        item = items.nth(i)
        txt = await safe_text(item)
        if not txt:
            continue
        link = item.locator("a[href*='/profile/'], a[href*='/chats/']").first
        href = ""
        try:
            if await link.count() > 0:
                href = await link.get_attribute("href") or ""
                if href.startswith("/"):
                    href = f"https://www.xing.com{href}"
        except Exception:
            pass
        notifications.append({"index": i, "summary": txt, "url": href or None})

    return notifications


@mcp.tool()
async def xing_list_notifications(limit: int = 20) -> dict[str, Any]:
    """List recent XING notifications (role changes, work anniversaries, birthdays, job alerts).

    Args:
        limit: Maximum number of notification items to return (1-50).
    """
    limit = max(1, min(limit, 50))
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    notifications = await _fetch_notifications(page, limit=limit)
    return {
        "url": page.url,
        "count": len(notifications),
        "notifications": notifications,
    }


@mcp.tool()
async def xing_list_birthdays(limit: int = 20) -> dict[str, Any]:
    """List recent or upcoming birthday notifications on XING.

    Args:
        limit: Maximum number of notification items to inspect (1-50).
    """
    limit = max(1, min(limit, 50))
    page = await browser.new_page(headless=True)
    await browser.ensure_logged_in(page)

    notifications = await _fetch_notifications(page, limit=limit)
    birthdays = [
        n for n in notifications if any(kw in n["summary"].lower() for kw in ("birthday", "geburtstag"))
    ]

    result: dict[str, Any] = {
        "url": page.url,
        "birthday_count": len(birthdays),
        "birthdays": birthdays,
    }
    if not birthdays and notifications:
        result["recent_notifications"] = [n["summary"] for n in notifications[:10]]
    return result


def main() -> None:
    """Entry point for the `xing-mcp` stdio MCP server."""
    mcp.run()


if __name__ == "__main__":
    main()
